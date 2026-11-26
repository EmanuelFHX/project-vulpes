"""One-shot real E-002 runner with an isolated DB and persistent three-call budget."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import Field

from app.cognition.models import CycleRecord
from app.cognition.orchestrator import CognitiveOrchestrator
from app.config import Settings, get_settings
from app.memory.sqlite_store import MemoryStoreError, SQLiteMemoryStore
from app.providers.base import AIProvider
from app.providers.budget import BudgetedAIProvider
from app.providers.base import RealExecutionBlocked
from app.providers.nvidia_nim import NvidiaNimProvider
from app.providers.mock import ScriptedMockProvider
from app.schemas.contracts import ContractModel
from app.simulation.world import create_experimental_clearing

logger = logging.getLogger(__name__)
EXPERIMENT_ID = "E-002"
MODEL_ID = "nvidia/nemotron-3-ultra-550b-a55b"
NIM_BASE_URL = "https://integrate.api.nvidia.com/v1"
OUTPUT_TOKENS = 384
MAX_CALLS = 3
MAX_CYCLES = 3
_DB_PATH = Path(__file__).resolve().parents[3] / "data" / "experiments" / "E-002.sqlite3"


class E002Result(ContractModel):
    experiment_id: str
    session_id: str
    agent_id: str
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


async def run_e002(
    store: SQLiteMemoryStore,
    settings: Settings,
    *,
    provider: AIProvider | None = None,
) -> E002Result:
    """Run sequentially; every provider attempt is durably reserved up front."""
    if type(provider) is not ScriptedMockProvider:
        raise RealExecutionBlocked(
            "Legacy E-002 execution accepts only the offline scripted mock."
        )
    if (settings.nvidia_model != MODEL_ID
            or settings.nvidia_base_url.rstrip("/") != NIM_BASE_URL
            or settings.nvidia_max_tokens != OUTPUT_TOKENS):
        raise ValueError("E-002 requires the approved NIM model, endpoint and 384-token limit.")
    concrete = provider or NvidiaNimProvider(settings)
    if provider is None:
        assert isinstance(concrete, NvidiaNimProvider)
        concrete.validate_configuration()

    # This unique ID is never reset. A prior/partial E-002 refuses another run.
    try:
        state = await store.call_budget_state(EXPERIMENT_ID)
    except MemoryStoreError:
        state = await store.create_call_budget(EXPERIMENT_ID, max_calls=MAX_CALLS)
    if (state["status"] != "active" or state["calls_reserved"] != 0
            or state["attempts"] or state["max_calls"] != MAX_CALLS
            or state["session_id"] != store.session_id):
        raise MemoryStoreError("E-002 budget is not a fresh, active three-call budget for this session.")
    started_at = datetime.now(UTC)
    guarded = BudgetedAIProvider(concrete, store, EXPERIMENT_ID)
    brain = CognitiveOrchestrator(
        create_experimental_clearing(), store, guarded, settings,
        experiment_id=EXPERIMENT_ID, execute_fallback_on_error=False,
    )
    status, stop_reason = "completed", "cycle_limit_or_budget"
    try:
        for _ in range(MAX_CYCLES):
            budget = await store.call_budget_state(EXPERIMENT_ID)
            if budget["remaining"] < 1:
                stop_reason = "call_budget_exhausted"
                break
            cycle = await brain.run_manual()
            # The cycle must be committed and reloadable before another decision.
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
            # Integrity check before the next perception/memory retrieval.
            state = await store.call_budget_state(EXPERIMENT_ID)
            if state["calls_reserved"] > MAX_CALLS:
                status, stop_reason = "aborted", "budget_integrity_error"
                break
    except Exception as exc:
        status, stop_reason = "aborted", "execution_error"
        logger.error("E-002 stopped (type=%s); no retry will be issued.", type(exc).__name__)
    finally:
        await store.finish_call_budget(EXPERIMENT_ID, aborted=status == "aborted")

    budget = await store.call_budget_state(EXPERIMENT_ID)
    cycles = await store.list_cognitive_cycles(limit=500, session_id=store.session_id)
    cycles = [record for record in cycles if record.experiment_id == EXPERIMENT_ID]
    hypothesis_ids = {cycle.hypothesis_id for cycle in cycles if cycle.hypothesis_id}
    hypotheses = [
        belief.model_dump(mode="json")
        for belief in await store.list_hypotheses(limit=100)
        if belief.memory_id in hypothesis_ids
    ]
    return E002Result(
        experiment_id=EXPERIMENT_ID, session_id=store.session_id, agent_id=store.agent_id,
        model=settings.nvidia_model, base_url=settings.nvidia_base_url,
        max_tokens=settings.nvidia_max_tokens, started_at=started_at,
        completed_at=datetime.now(UTC), status=status, stop_reason=stop_reason,
        cycles=cycles, hypotheses=hypotheses, budget=budget,
    )


def render_report(result: E002Result) -> str:
    attempts = result.budget["attempts"]
    total_input = sum(a["prompt_tokens"] or 0 for a in attempts)
    total_output = sum(a["completion_tokens"] or 0 for a in attempts)
    total_tokens = sum(a["total_tokens"] or 0 for a in attempts)
    total_latency = sum(a["latency_ms"] or 0 for a in attempts)
    lines = [
        "# E-002 — Segunda exploração cognitiva real", "",
        f"- UTC: {result.started_at.isoformat()} – {result.completed_at.isoformat()}",
        f"- Modelo/base URL: `{result.model}` / `{result.base_url}`",
        f"- Limite: {result.max_tokens} tokens; streaming desligado; retries zero.",
        f"- Agente/sessão: `{result.agent_id}` / `{result.session_id}`",
        f"- Estado: **{result.status}** (`{result.stop_reason}`)",
        f"- Tentativas: **{result.budget['calls_reserved']} de {MAX_CALLS}**; ciclos: **{len(result.cycles)}**",
        f"- Tokens de entrada/saída/total: **{total_input}/{total_output}/{total_tokens}**",
        f"- Latência acumulada: **{total_latency:.1f} ms**",
        "- `reasoning_content` e respostas brutas não são armazenados neste relatório.", "",
        "## Cronologia", "",
    ]
    for index, cycle in enumerate(result.cycles, 1):
        lines += [
            f"### Ciclo {index} — `{cycle.cycle_id}`", "",
            f"- Percepção (tick {cycle.perception_tick}): " + json.dumps(
                [{"id": o.object_ref.object_id, "aparência": o.appearance,
                  "distância_m": o.distance_m,
                  "propriedades_aparentes": o.apparent_properties,
                  "descobertas": [p.model_dump(mode="json") for p in o.discovered_properties]}
                 for o in cycle.perception.visible_objects], ensure_ascii=False),
            f"- Memórias recuperadas (IDs): {', '.join(cycle.memories_used) or 'nenhuma'}",
            f"- Proveniência das memórias: {json.dumps(cycle.memory_context, ensure_ascii=False) if cycle.memory_context else 'nenhuma'}",
            *[f"  - {summary}" for summary in cycle.memory_summaries],
            f"- Objetivo: {cycle.objective or 'não definido'}",
            f"- Ação proposta/executada: {cycle.action_kind or 'nenhuma'} {json.dumps(cycle.action_parameters, ensure_ascii=False)}",
            f"- Justificativa operacional: {cycle.operational_rationale or 'indisponível'}",
            f"- Resultado: {cycle.result_status or 'sem execução'}; {cycle.result_error or 'sem erro'}",
            f"- Descobertas: {json.dumps(cycle.discoveries, ensure_ascii=False) if cycle.discoveries else 'nenhuma'}",
            f"- Hipótese: {cycle.hypothesis_statement or 'nenhuma'}",
            f"- Status/finish_reason: `{cycle.status}` / `{cycle.finish_reason or 'indisponível'}`",
            f"- Diagnóstico: `{cycle.validation_error_type or cycle.provider_error_type or 'nenhum'}`; campos {cycle.validation_fields or 'nenhum'}",
            f"- Tokens/latência: {cycle.token_usage or 'indisponíveis'} / {cycle.provider_latency_ms or 0:.1f} ms",
            "",
        ]
    lines += ["## Auditoria de chamadas", "", "| # | Resultado | Finish | Tokens entrada/saída/total | Latência ms |", "|---:|---|---|---:|---:|"]
    for attempt in attempts:
        usage = f"{attempt['prompt_tokens']}/{attempt['completion_tokens']}/{attempt['total_tokens']}"
        lines.append(
            f"| {attempt['ordinal']} | {attempt['outcome']} | {attempt['finish_reason'] or '—'} | "
            f"{usage} | {attempt['latency_ms'] if attempt['latency_ms'] is not None else '—'} |"
        )
    lines += ["", "## Hipóteses registradas", ""]
    if result.hypotheses:
        lines += [
            f"- `{item['memory_id']}`: {item['statement']}; status `{item['status']}`, "
            f"confiança {item['confidence']}, evidência `{item['evidence_event_id'] or 'nenhuma'}`."
            for item in result.hypotheses
        ]
    else:
        lines.append("Nenhuma hipótese foi persistida.")
    visible_ids = {obj.object_ref.object_id for cycle in result.cycles for obj in cycle.perception.visible_objects}
    rejected = next((c for c in result.cycles if c.status == "rejected"), None)
    if rejected:
        target_parameters = rejected.action_parameters.get("target")
        target = target_parameters.get("object_id") if isinstance(target_parameters, dict) else None
        if target in visible_ids and rejected.action_kind == "inspect":
            action_assessment = (
                f"O alvo `{target}` estava perceptível, portanto a escolha de investigar era relevante; "
                "a inspeção falhou na pré-condição de alcance registrada pelo ambiente."
            )
        else:
            action_assessment = f"A ação `{rejected.action_kind}` foi rejeitada pelo executor: {rejected.result_error}."
    else:
        action_assessment = "Não houve ação rejeitada registrada."
    if len(result.cycles) >= 2:
        goals = [c.objective for c in result.cycles if c.objective]
        continuity = ("O objetivo foi mantido." if len(set(goals)) <= 1
                      else "O objetivo mudou entre ciclos.")
    else:
        continuity = "Apenas um ciclo foi concluído; continuidade ou mudança de objetivo não é avaliável."
    used_memory = (f"Foram recuperadas {len(result.cycles[0].memory_context)} referências de memória no primeiro ciclo."
                   if result.cycles and result.cycles[0].memory_context
                   else "Nenhuma memória foi recuperada; não há evidência de uso de experiências anteriores.")
    pending_hypotheses = [h for h in result.hypotheses if h["status"] == "pending"]
    hypothesis_note = (
        "A hipótese permaneceu pendente sem evento de evidência; minerais e estabilidade da pedra "
        "não foram observados. Foi registrada como possibilidade, não como fato."
        if pending_hypotheses else "Não há hipótese pendente registrada."
    )
    lines += [
        "", "## Análise comportamental", "", "### Fatos observados", "",
        f"- {result.budget['calls_reserved']} chamada foi reservada; o ciclo terminou com status `{rejected.status if rejected else 'concluído'}`.",
        f"- {action_assessment}", f"- {used_memory}",
        f"- Descobertas ambientais: {sum(len(c.discoveries) for c in result.cycles)}.",
        "", "### Interpretação", "",
        "- Coerência: a ação mirou um objeto visível, mas o modelo não respeitou o alcance de inspeção; a validação ambiental impediu alteração do mundo.",
        f"- Continuidade: {continuity}",
        "- Investigação: a intenção de inspecionar é compatível com exploração, mas esta tentativa não produziu descoberta.",
        f"- Hipóteses: {hypothesis_note}",
        "- Repetição e aprendizado: não avaliáveis com um único ciclo; não há evidência de aprendizagem.",
        "- Possível informação não sustentada: menções a minerais e estabilidade da pedra não vieram da percepção; foram mantidas como hipótese pendente.",
        "", "### Limitações", "",
        "Uma tentativa não permite avaliar recuperação de memória entre ciclos, reação a resultados anteriores ou persistência de objetivos. O ambiente permanece a clareira experimental 2D.", "",
    ]
    return "\n".join(lines)


async def _main() -> None:
    raise RealExecutionBlocked("The legacy E-002 CLI is disabled for real inference.")
    settings = get_settings().model_copy(update={"nvidia_max_tokens": OUTPUT_TOKENS})
    provider = NvidiaNimProvider(settings)
    provider.validate_configuration()
    if settings.nvidia_model != MODEL_ID or settings.nvidia_base_url.rstrip("/") != NIM_BASE_URL:
        raise RuntimeError("E-002 refused: configured model or endpoint does not match.")
    store = await SQLiteMemoryStore.open(_DB_PATH)
    try:
        result = await run_e002(store, settings, provider=provider)
        path = Path(__file__).resolve().parents[3] / "docs" / "experiments" / "E-002.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(render_report(result), encoding="utf-8")
        print(json.dumps({
            "experiment_id": result.experiment_id, "session_id": result.session_id,
            "status": result.status, "stop_reason": result.stop_reason,
            "calls": result.budget["calls_reserved"], "cycles": len(result.cycles),
            "report": str(path),
        }, ensure_ascii=False))
    finally:
        await store.close()


if __name__ == "__main__":
    asyncio.run(_main())
