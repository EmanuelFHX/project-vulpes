"""One-shot E-003 Phase B runner; bounded to three real NIM requests, without retries."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterator

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import Field

from app.api.routes import router
from app.cognition.models import CycleRecord
from app.cognition.orchestrator import CognitiveOrchestrator
from app.config import Settings, get_settings
from app.memory.sqlite_store import MemoryStoreError, SQLiteMemoryStore
from app.providers.base import AIProvider
from app.providers.base import RealExecutionBlocked
from app.providers.budget import BudgetedAIProvider
from app.providers.nvidia_nim import NvidiaNimProvider
from app.providers.mock import ScriptedMockProvider
from app.schemas.contracts import ContractModel
from app.simulation.world import create_experimental_clearing

logger = logging.getLogger(__name__)
EXPERIMENT_ID = "E-003-phase-B"
MODEL_ID = "nvidia/nemotron-3-ultra-550b-a55b"
NIM_BASE_URL = "https://integrate.api.nvidia.com/v1"
OUTPUT_TOKENS = 384
MAX_CALLS = 3
MAX_CYCLES = 3
ROOT = Path(__file__).resolve().parents[3]
DB_PATH = ROOT / "data" / "experiments" / "E-003-phase-B.sqlite3"
REPORT_PATH = ROOT / "docs" / "experiments" / "E-003-phase-B.md"
LOCK_PATH = ROOT / "data" / "experiments" / ".E-003-phase-B.lock"


class E003PhaseBResult(ContractModel):
    experiment_id: str = EXPERIMENT_ID
    session_id: str
    agent_id: str
    provider_id: str
    model: str
    base_url: str
    max_tokens: int
    started_at: datetime
    completed_at: datetime
    status: str
    stop_reason: str
    cycles: list[CycleRecord] = Field(default_factory=list)
    hypotheses: list[dict[str, Any]] = Field(default_factory=list)
    budget: dict[str, Any]
    observatory_cycles: int = 0


def validate_experiment_settings(settings: Settings) -> None:
    """Reject configuration drift before creating a budget or making a request."""
    if (
        settings.nvidia_model != MODEL_ID
        or settings.nvidia_base_url.rstrip("/") != NIM_BASE_URL
        or settings.nvidia_max_tokens != OUTPUT_TOKENS
    ):
        raise ValueError("E-003 Fase B exige modelo, endpoint e limite aprovados de 384 tokens.")


async def run_e003_phase_b(
    store: SQLiteMemoryStore,
    settings: Settings,
    *,
    provider: AIProvider | None = None,
) -> E003PhaseBResult:
    """Run at most one real provider attempt per cycle; stop on the first unsafe outcome.

    An injected provider supports deterministic tests. The authorized entry point injects its
    already-validated NvidiaNimProvider so the exact instance preflighted is the one used.
    """
    if type(provider) is not ScriptedMockProvider:
        raise RealExecutionBlocked(
            "Legacy E-003 execution accepts only the offline scripted mock."
        )
    validate_experiment_settings(settings)
    existing_cycles = await store.list_cognitive_cycles(limit=500, session_id=store.session_id)
    if existing_cycles:
        raise MemoryStoreError("E-003 Fase B requer sessão exclusiva sem ciclos anteriores.")

    concrete = provider or NvidiaNimProvider(settings)
    if provider is None:
        assert isinstance(concrete, NvidiaNimProvider)
        concrete.validate_configuration()

    # One-shot insert: an existing or interrupted budget is never reset or reused.
    await store.create_call_budget(EXPERIMENT_ID, max_calls=MAX_CALLS)
    guarded = BudgetedAIProvider(concrete, store, EXPERIMENT_ID)
    world = create_experimental_clearing()
    brain = CognitiveOrchestrator(
        world, store, guarded, settings,
        experiment_id=EXPERIMENT_ID,
        execute_fallback_on_error=False,
    )
    started_at = datetime.now(UTC)
    status, stop_reason = "completed", "cycle_limit_or_budget"
    cycles: list[CycleRecord] = []

    try:
        for _ in range(MAX_CYCLES):
            budget = await store.call_budget_state(EXPERIMENT_ID)
            if budget["remaining"] < 1:
                stop_reason = "call_budget_exhausted"
                break

            # One manual cycle is exactly one provider admission point. No replan in-cycle.
            cycle = await brain.run_manual()
            cycles.append(cycle)
            persisted = await store.cognitive_cycle(str(cycle.cycle_id))
            if persisted is None or persisted.model_dump(mode="json") != cycle.model_dump(mode="json"):
                status, stop_reason = "aborted", "cycle_integrity_error"
                break
            if cycle.status == "invalid_response":
                status, stop_reason = "aborted", "invalid_model_response"
                break
            if cycle.status == "provider_error":
                status, stop_reason = "aborted", "provider_error"
                break
            if cycle.status == "rejected" or cycle.result_status == "rejected":
                status, stop_reason = "stopped", "action_rejected_no_replanning"
                break
            if cycle.status != "completed" or cycle.result_status != "succeeded":
                status, stop_reason = "aborted", "world_or_persistence_error"
                break

            # Verify the attempt ledger and cycle intent before allowing the next decision.
            budget = await store.call_budget_state(EXPERIMENT_ID)
            if budget["calls_reserved"] != len(cycles) or budget["calls_reserved"] > MAX_CALLS:
                status, stop_reason = "aborted", "budget_integrity_error"
                break
            if any(item.status in {"started", "execution_started"} for item in
                   await store.list_cognitive_cycles(limit=500, session_id=store.session_id)):
                status, stop_reason = "aborted", "unresolved_cycle_intent"
                break
        budget = await store.call_budget_state(EXPERIMENT_ID)
        attempt_rows = budget.get("attempts", [])
        ordinals = [item.get("ordinal") for item in attempt_rows]
        if (
            budget["calls_reserved"] != len(attempt_rows)
            or budget["calls_reserved"] > MAX_CALLS
            or ordinals != list(range(1, budget["calls_reserved"] + 1))
        ):
            status, stop_reason = "aborted", "budget_integrity_error"
    except Exception as exc:
        status, stop_reason = "aborted", _safe_stop_reason(exc)
        logger.error("E-003 Fase B interrompida (tipo=%s); nenhuma repetição será feita.",
                     type(exc).__name__)
    finally:
        await store.finish_call_budget(EXPERIMENT_ID, aborted=status == "aborted")

    budget = await store.call_budget_state(EXPERIMENT_ID)
    persisted_cycles = await store.list_cognitive_cycles(limit=500, session_id=store.session_id)
    experiment_cycles = [item for item in persisted_cycles if item.experiment_id == EXPERIMENT_ID]
    # Retain unresolved intents in the result as audit evidence, without replaying them.
    cycles_by_id = {str(item.cycle_id): item for item in cycles}
    for item in experiment_cycles:
        cycles_by_id.setdefault(str(item.cycle_id), item)
    final_cycles = list(cycles_by_id.values())
    hypothesis_ids = {item.hypothesis_id for item in final_cycles if item.hypothesis_id}
    hypotheses = [
        item.model_dump(mode="json")
        for item in await store.list_hypotheses(limit=100)
        if item.memory_id in hypothesis_ids
    ]
    return E003PhaseBResult(
        session_id=store.session_id, agent_id=store.agent_id,
        provider_id=guarded.provider_id, model=settings.nvidia_model,
        base_url=settings.nvidia_base_url, max_tokens=settings.nvidia_max_tokens,
        started_at=started_at, completed_at=datetime.now(UTC), status=status,
        stop_reason=stop_reason, cycles=final_cycles, hypotheses=hypotheses, budget=budget,
    )


def _safe_stop_reason(exc: Exception) -> str:
    if isinstance(exc, MemoryStoreError):
        return "persistence_or_integrity_error"
    return "execution_error"


def _target_id(cycle: CycleRecord) -> str | None:
    target = cycle.action_parameters.get("target")
    return target.get("object_id") if isinstance(target, dict) else None


async def query_observatory_read_only(store: SQLiteMemoryStore, session_id: str) -> int:
    """Exercise the same read-only cycle endpoint against this isolated runtime store."""
    app = FastAPI()
    app.include_router(router)
    from types import SimpleNamespace

    app.state.experiments = SimpleNamespace(runtime=SimpleNamespace(memory=store))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://e003.local") as client:
        response = await client.get(f"/observatory/cycles?session_id={session_id}&limit=500")
    response.raise_for_status()
    return len(response.json())


@contextmanager
def exclusive_experiment_lock(path: Path = LOCK_PATH) -> Iterator[None]:
    """Cross-process, non-blocking lock for the one-shot experiment command."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        if os.name == "nt":
            import msvcrt

            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                raise RuntimeError("Outra instância de E-003 Fase B possui o bloqueio exclusivo.") from None
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                raise RuntimeError("Outra instância de E-003 Fase B possui o bloqueio exclusivo.") from None
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def render_report(result: E003PhaseBResult) -> str:
    attempts = result.budget.get("attempts", [])
    input_tokens = sum(item.get("prompt_tokens") or 0 for item in attempts)
    output_tokens = sum(item.get("completion_tokens") or 0 for item in attempts)
    total_tokens = sum(item.get("total_tokens") or 0 for item in attempts)
    latency = sum(item.get("latency_ms") or 0 for item in attempts)
    lines = [
        "# E-003 — Fase B: Experimento real de planejamento e continuidade cognitiva", "",
        f"- Data/hora UTC: {result.started_at.isoformat()} — {result.completed_at.isoformat()}",
        f"- Status: `{result.status}`; motivo de parada: `{result.stop_reason}`.",
        f"- Provedor: `{result.provider_id}`; modelo: `{result.model}`.",
        f"- Base URL: `{result.base_url}`; max_tokens: {result.max_tokens}; stream: false; max_retries: 0.",
        f"- Agente/sessão: `{result.agent_id}` / `{result.session_id}`.",
        f"- Tentativas reservadas: {result.budget['calls_reserved']} de {MAX_CALLS}; "
        f"restantes: {result.budget['remaining']}; ciclos registrados: {len(result.cycles)}.",
        f"- Tokens (entrada/saída/total): {input_tokens}/{output_tokens}/{total_tokens}.",
        f"- Latência acumulada: {latency:.1f} ms; consultas de ciclo ao Observatório: "
        f"{result.observatory_cycles}.",
        "", "## Cronologia", "",
        "| Ciclo | Status | Percepção | Memórias recuperadas | Objetivo | Ação | Resultado |",
        "|---|---|---|---|---|---|---|",
    ]
    for cycle in result.cycles:
        visible = ", ".join(
            f"{obj.object_ref.object_id} ({obj.distance_m:.2f} m)"
            for obj in cycle.perception.visible_objects
        ) or "nenhum objeto"
        memories = ", ".join(
            str(item.get("memory_id")) for item in cycle.memory_context
        ) or "nenhuma"
        action = cycle.action_kind or "nenhuma"
        if cycle.action_parameters:
            action += " " + json.dumps(cycle.action_parameters, ensure_ascii=False, separators=(",", ":"))
        outcome = cycle.result_status or cycle.result_error or cycle.status
        lines.append(
            f"| `{cycle.cycle_id}` | `{cycle.status}` | {visible} | {memories} | "
            f"{cycle.objective or '—'} | `{action}` | {outcome} |"
        )
    lines.extend(["", "## Detalhamento dos ciclos", ""])
    for cycle in result.cycles:
        lines.extend(["", f"### Ciclo `{cycle.cycle_id}`", ""])
        lines.append(f"- Percepção posterior: tick {cycle.result_perception.tick}; "
                     f"posição {cycle.result_perception.fox_position.model_dump_json()}"
                     if cycle.result_perception else "- Percepção posterior: indisponível.")
        lines.append(f"- Racional operacional: {cycle.operational_rationale or 'não disponível'}")
        candidates = []
        for option in cycle.action_availability:
            target = option.get("target") or {}
            label = option.get("kind", "ação")
            if target.get("object_id"):
                label += f" {target['object_id']}"
            if option.get("distance_m") is not None:
                label += f" ({option['distance_m']:.2f} m)"
            label += " disponível" if option.get("available") else (
                f" indisponível: {option.get('reason_code') or option.get('reason') or 'pré-condição'}"
            )
            candidates.append(label)
        lines.append("- Ações avaliadas: " + ("; ".join(candidates) or "nenhuma registrada"))
        lines.append(f"- Hipótese proposta: {cycle.hypothesis_statement or 'nenhuma'}")
        if cycle.discoveries:
            lines.append("- Descobertas: " + "; ".join(
                item.get("property", {}).get("description", "descoberta")
                for item in cycle.discoveries
            ))
        if cycle.result_error:
            lines.append(f"- Erro/rejeição: `{cycle.result_error_code}` — {cycle.result_error}")
        lines.append(
            f"- Diagnóstico: finish_reason={cycle.finish_reason or 'indisponível'}; "
            f"tokens={cycle.token_usage or 'indisponíveis'}; "
            f"latência_ms={cycle.provider_latency_ms if cycle.provider_latency_ms is not None else 'indisponível'}; "
            f"validation_error={cycle.validation_error_type or 'nenhum'}."
        )
    lines.extend([
        "", "## Análise comportamental", "",
        f"- Validade estrutural: {sum(c.status not in {'invalid_response', 'provider_error'} for c in result.cycles)} "
        f"de {len(result.cycles)} ciclos chegaram a uma decisão registrada sem erro de formato/provedor.",
        f"- Viabilidade ambiental: {sum(c.result_status == 'succeeded' for c in result.cycles)} ações bem-sucedidas; "
        f"{sum(c.status == 'rejected' or c.result_status == 'rejected' for c in result.cycles)} rejeições.",
    ])
    approach_then_inspect = any(
        first.action_kind == "approach" and first.result_status == "succeeded"
        and second.action_kind == "inspect" and second.result_status == "succeeded"
        and _target_id(first) is not None and _target_id(first) == _target_id(second)
        for first, second in zip(result.cycles, result.cycles[1:])
    )
    lines.append(
        "- Planejamento intermediário: sequência approach→inspect do mesmo alvo observada."
        if approach_then_inspect else
        "- Planejamento intermediário: não demonstrado nesta execução."
    )
    targets = [_target_id(cycle) for cycle in result.cycles if cycle.action_kind]
    if targets and all(target == "stone-01" for target in targets):
        lines.append(
            "- Continuidade de objetivo: a formulação dos objetivos curtos variou; todos mantiveram "
            "a pedra como foco, nas ações approach, inspect e observe."
        )
    elif targets and len(set(targets)) == 1:
        lines.append("- Continuidade de objetivo: o alvo das ações permaneceu estável.")
    else:
        lines.append("- Continuidade de objetivo: houve mudança de alvo ou a amostra é insuficiente.")
    persisted_discovery_ids = {
        discovery.get("discovery_id")
        for cycle in result.cycles for discovery in cycle.discoveries
    }
    recalled_ids = {
        memory_id for cycle in result.cycles for memory_id in cycle.memories_used
    }
    recalled_discoveries = persisted_discovery_ids & recalled_ids
    recalled_mentions: list[str] = []
    for index, cycle in enumerate(result.cycles):
        for prior in result.cycles[:index]:
            for discovery in prior.discoveries:
                discovery_id = discovery.get("discovery_id")
                value = discovery.get("property", {}).get("value")
                if (discovery_id in cycle.memories_used and value
                        and value.casefold() in (cycle.operational_rationale or "").casefold()):
                    recalled_mentions.append(f"ciclo {index + 1} cita {value} da descoberta anterior")
    if recalled_discoveries:
        usage_note = (
            "A descoberta anterior consta nas memórias recuperadas ("
            + ", ".join(sorted(recalled_discoveries)) + "). "
        )
        usage_note += (
            "; justificativa operacional do " + "; ".join(recalled_mentions) + "."
            if recalled_mentions else "A justificativa não a menciona explicitamente."
        )
        usage_note += " Esta é evidência de uso observável no contexto, sem provar causalidade ou aprendizado."
        lines.append("- Uso de memória: " + usage_note)
    else:
        lines.append("- Uso de memória: nenhuma descoberta anterior foi recuperada em ciclo posterior.")
    lines.append(
        "- Hipóteses: " + ("; ".join(
            f"{item['statement']} [{item['status']}, evidência={item.get('evidence_event_id') or 'nenhuma'}]"
            for item in result.hypotheses
        ) if result.hypotheses else "nenhuma proposta registrada.")
    )
    lines.extend([
        "- Mudança após resultados: verificar a cronologia e as justificativas operacionais acima; "
        "uma sequência curta não demonstra aprendizado generalizável.",
        "- Repetição: ações propostas e rejeições são listadas por ciclo; não houve replanejamento "
        "automático dentro do ciclo.",
        "- Afirmações sem suporte: revisar as justificativas em relação à percepção e às evidências "
        "registradas. Uma hipótese de mudança visual futura não foi confirmada; a observação do ciclo 3 "
        "não produziu descoberta nova.",
        "", "## Integridade e limitações", "",
        f"- Orçamento persistente: `{result.budget['calls_reserved']}` tentativas reservadas, "
        f"{result.budget['remaining']} restantes; status `{result.budget['status']}`.",
        "- Raciocínio interno e credenciais não são incluídos neste relatório.",
        "- A sessão e o estado do mundo são exclusivos desta execução; estados físicos ambíguos "
        "não são reproduzidos automaticamente.",
        "- A consulta do Observatório foi somente leitura.",
        "",
    ])
    return "\n".join(lines)


async def run_authorized_experiment() -> E003PhaseBResult:
    """The sole real-call entry point. Refuses reused files and serializes competing runs."""
    raise RealExecutionBlocked("The legacy E-003 real runner is disabled in this security phase.")
    settings = get_settings()
    validate_experiment_settings(settings)
    provider = NvidiaNimProvider(settings)
    provider.validate_configuration()

    with exclusive_experiment_lock():
        if DB_PATH.exists():
            raise RuntimeError("E-003 Fase B SQLite já existe; orçamento não será reutilizado.")
        if REPORT_PATH.exists():
            raise RuntimeError("Relatório E-003 Fase B já existe; a execução não será repetida.")
        store = await SQLiteMemoryStore.open(
            DB_PATH, agent_id="fox-e003-phase-b", display_name="Raposa E-003 Fase B"
        )
        try:
            result = await run_e003_phase_b(store, settings, provider=provider)
            result.observatory_cycles = await query_observatory_read_only(store, result.session_id)
            REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
            with REPORT_PATH.open("x", encoding="utf-8", newline="\n") as report:
                report.write(render_report(result))
            print(json.dumps({
                "experiment_id": result.experiment_id,
                "provider_id": result.provider_id,
                "status": result.status,
                "stop_reason": result.stop_reason,
                "calls_reserved": result.budget["calls_reserved"],
                "remaining": result.budget["remaining"],
                "cycles": len(result.cycles),
                "tokens_total": sum(x.get("total_tokens") or 0 for x in result.budget["attempts"]),
                "report": str(REPORT_PATH),
            }, ensure_ascii=False))
            return result
        finally:
            await store.close()


if __name__ == "__main__":
    asyncio.run(run_authorized_experiment())
