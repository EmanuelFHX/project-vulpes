"""One-shot E-001 experiment; never retries or replans after a cycle outcome."""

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
from app.memory.sqlite_store import SQLiteMemoryStore
from app.providers.base import AIProvider
from app.providers.budget import BudgetedAIProvider
from app.providers.base import RealExecutionBlocked
from app.providers.nvidia_nim import NvidiaNimProvider
from app.providers.mock import ScriptedMockProvider
from app.schemas.contracts import ContractModel
from app.simulation.world import create_experimental_clearing

logger = logging.getLogger(__name__)
EXPERIMENT_ID = "E-001"
MODEL_ID = "nvidia/nemotron-3-ultra-550b-a55b"
NIM_BASE_URL = "https://integrate.api.nvidia.com/v1"


class ExperimentResult(ContractModel):
    experiment_id: str
    session_id: str
    agent_id: str
    model: str
    base_url: str
    started_at: datetime
    completed_at: datetime
    status: str
    stop_reason: str
    error_type: str | None = None
    cycles: list[CycleRecord] = Field(default_factory=list)
    hypotheses: list[dict[str, Any]] = Field(default_factory=list)
    budget: dict[str, Any]


async def run_e001(
    store: SQLiteMemoryStore,
    settings: Settings,
    *,
    provider: AIProvider | None = None,
) -> ExperimentResult:
    """Executes <=3 sequential provider attempts in an isolated fresh world/session."""
    if type(provider) is not ScriptedMockProvider:
        raise RealExecutionBlocked(
            "Legacy E-001 execution accepts only the offline scripted mock."
        )
    if settings.nvidia_model != MODEL_ID or settings.nvidia_base_url.rstrip("/") != NIM_BASE_URL:
        raise ValueError("E-001 model/base URL do not match the approved NVIDIA NIM configuration.")
    concrete_provider = provider or NvidiaNimProvider(settings)
    if provider is None:
        assert isinstance(concrete_provider, NvidiaNimProvider)
        concrete_provider.validate_configuration()

    # A persistent uniqueness constraint makes this experiment non-repeatable by design.
    state = await store.create_call_budget(EXPERIMENT_ID, max_calls=3)
    started_at = datetime.now(UTC)
    guarded_provider = BudgetedAIProvider(concrete_provider, store, EXPERIMENT_ID)
    brain = CognitiveOrchestrator(
        create_experimental_clearing(), store, guarded_provider, settings,
        experiment_id=EXPERIMENT_ID, execute_fallback_on_error=False,
    )
    status = "completed"
    stop_reason = "cycle_limit_or_call_budget"
    error_type = None

    try:
        # Manual calls only: any failure or rejected action ends the experiment immediately.
        for _ in range(3):
            current = await store.call_budget_state(EXPERIMENT_ID)
            if current["remaining"] <= 0:
                stop_reason = "call_budget_exhausted"
                break
            cycle = await brain.run_manual()
            if cycle.status == "provider_error":
                status, stop_reason = "aborted", "provider_error"
                break
            if cycle.status == "invalid_response":
                status, stop_reason = "aborted", "invalid_model_response"
                break
            if cycle.status == "rejected" or cycle.result_status == "rejected":
                status, stop_reason = "stopped", "action_rejected_no_replanning"
                break
            if cycle.status != "completed" or cycle.result_status != "succeeded":
                status, stop_reason = "aborted", "cycle_or_world_integrity_error"
                break
    except Exception as exc:
        status, stop_reason, error_type = "aborted", "execution_error", type(exc).__name__
        logger.error("E-001 aborted (type=%s); no call will be retried.", type(exc).__name__)
    finally:
        await store.finish_call_budget(EXPERIMENT_ID, aborted=status == "aborted")

    budget = await store.call_budget_state(EXPERIMENT_ID)
    all_cycles = await store.list_cognitive_cycles(limit=500)
    cycles = [cycle for cycle in all_cycles if cycle.experiment_id == EXPERIMENT_ID]
    hypothesis_ids = {cycle.hypothesis_id for cycle in cycles if cycle.hypothesis_id}
    hypotheses = [
        item.model_dump(mode="json")
        for item in await store.list_hypotheses(limit=500)
        if item.memory_id in hypothesis_ids
    ]
    return ExperimentResult(
        experiment_id=EXPERIMENT_ID,
        session_id=store.session_id,
        agent_id=store.agent_id,
        model=settings.nvidia_model,
        base_url=settings.nvidia_base_url,
        started_at=started_at,
        completed_at=datetime.now(UTC),
        status=status,
        stop_reason=stop_reason,
        error_type=error_type,
        cycles=cycles,
        hypotheses=hypotheses,
        budget=budget,
    )


def render_report(result: ExperimentResult) -> str:
    attempts = result.budget["attempts"]
    tokens_prompt = sum(item["prompt_tokens"] or 0 for item in attempts)
    tokens_completion = sum(item["completion_tokens"] or 0 for item in attempts)
    tokens_total = sum(item["total_tokens"] or 0 for item in attempts)
    latencies = [item["latency_ms"] for item in attempts if item["latency_ms"] is not None]
    lines = [
        "# E-001 — Primeiro experimento cognitivo real",
        "",
        f"- Data/hora UTC: {result.started_at.isoformat()} – {result.completed_at.isoformat()}",
        f"- Modelo: `{result.model}`",
        f"- Base URL: `{result.base_url}`",
        f"- Agente: `{result.agent_id}`",
        f"- Sessão: `{result.session_id}`",
        f"- Estado final: **{result.status}** (`{result.stop_reason}`)",
        f"- Chamadas reservadas/tentadas: **{result.budget['calls_reserved']} de 3**",
        f"- Ciclos registrados: **{len(result.cycles)}**; com decisão válida e ação executada: **{sum(c.status == 'completed' and c.result_status == 'succeeded' for c in result.cycles)}**",
        f"- Tokens entrada/saída/total reportados: **{tokens_prompt}/{tokens_completion}/{tokens_total}**",
        f"- Latências (ms): {', '.join(f'{value:.1f}' for value in latencies) or 'indisponíveis'}",
        f"- Orçamento restante: **{result.budget['remaining']}**; estado `{result.budget['status']}`",
        "",
        "> O adaptador não expõe nem registra `reasoning_content`. Nenhum snapshot interno do mundo foi incluído.",
        "",
        "## Tentativas de inferência",
        "",
        "| # | Resultado | Latência (ms) | Entrada | Saída | Total | Ciclo |",
        "|---:|---|---:|---:|---:|---:|---|",
    ]
    for attempt in attempts:
        lines.append(
            f"| {attempt['ordinal']} | {attempt['outcome']} | "
            f"{attempt['latency_ms'] if attempt['latency_ms'] is not None else '—'} | "
            f"{attempt['prompt_tokens'] if attempt['prompt_tokens'] is not None else '—'} | "
            f"{attempt['completion_tokens'] if attempt['completion_tokens'] is not None else '—'} | "
            f"{attempt['total_tokens'] if attempt['total_tokens'] is not None else '—'} | "
            f"{attempt['cycle_id'] or '—'} |"
        )
    for index, cycle in enumerate(result.cycles, 1):
        lines.extend([
            "", f"## Ciclo {index} — `{cycle.cycle_id}`", "",
            f"- Status: `{cycle.status}`; percepção tick {cycle.perception_tick}.",
            f"- Percepção: {json.dumps([{'id': o.object_ref.object_id, 'appearance': o.appearance, 'distance_m': o.distance_m, 'apparent_properties': o.apparent_properties, 'discovered_properties': [p.model_dump(mode='json') for p in o.discovered_properties]} for o in cycle.perception.visible_objects], ensure_ascii=False)}",
            f"- Memórias recuperadas (IDs): {', '.join(cycle.memories_used) or 'nenhuma'}",
            *[f"  - {summary}" for summary in cycle.memory_summaries],
            f"- Objetivo: {cycle.objective or 'não definido'}",
            f"- Ação proposta/executada: `{cycle.action_kind or 'nenhuma'}` {json.dumps(cycle.action_parameters, ensure_ascii=False)} (action_id `{cycle.action_id}`)",
            f"- Justificativa operacional explícita: {cycle.operational_rationale or 'indisponível'}",
            f"- Resultado ambiental: `{cycle.result_status or 'sem ação'}`; {cycle.result_error or 'sem erro reportado'}",
            f"- Percepção após ação: {cycle.result_perception.model_dump_json() if cycle.result_perception else 'nenhuma'}",
            f"- Descobertas: {json.dumps(cycle.discoveries, ensure_ascii=False) if cycle.discoveries else 'nenhuma'}",
            f"- Hipótese: {cycle.hypothesis_statement or 'nenhuma'} (memory_id `{cycle.hypothesis_id or '—'}`)",
            f"- Latência: {cycle.provider_latency_ms if cycle.provider_latency_ms is not None else 'indisponível'} ms; tokens: {cycle.token_usage or 'indisponíveis'}",
        ])
    lines.extend(["", "## Hipóteses registradas", ""])
    if result.hypotheses:
        lines.extend(
            f"- `{item['memory_id']}` — {item['statement']} — status `{item['status']}`, confiança {item['confidence']}."
            for item in result.hypotheses
        )
    else:
        lines.append("Nenhuma hipótese foi registrada.")
    valid_cycles = [
        cycle for cycle in result.cycles
        if cycle.status in {"completed", "rejected"} and cycle.action_kind is not None
    ]
    if not valid_cycles:
        behavior_notes = [
            "- Evidência observada: a resposta não passou pela validação Pydantic; o backend registrou `invalid_response` e não executou fallback nem ação.",
            "- Objetivo/ação: nenhum objetivo ou ação foi aceito como decisão; coerência da ação não avaliável.",
            "- Memória: nenhuma memória foi recuperada; não há evidência de uso de memória ou de descobertas anteriores.",
            "- Descoberta/hipótese: nenhuma foi produzida ou atualizada.",
            "- Repetição/aprendizado: uma única amostra sem ação não permite avaliar comportamento repetitivo ou mudança após experiência.",
            "- Afirmações não sustentadas: não avaliável; o conteúdo inválido não foi preservado nem exibido para auditoria.",
            "- Interpretação: o resultado é inconclusivo quanto à cognição; não há evidência de aprendizado ou consciência.",
        ]
    else:
        behavior_notes = [
            "- Evidência observada: consulte as ações validadas, percepções, memórias e resultados registrados por ciclo acima.",
            "- Interpretação comportamental limitada à evidência ambiental; decisões não comprovam aprendizado nem consciência.",
        ]
    lines.extend([
        "", "## Análise comportamental", "", *behavior_notes,
        "", "## Falhas e limitações", "",
        f"- Motivo de encerramento: `{result.stop_reason}`; tipo de exceção: `{result.error_type or 'nenhum'}`.",
        "- Se a saída atingir exatamente o teto de tokens configurado, truncamento é uma hipótese; sem `finish_reason` persistido, não é possível confirmá-lo.",
        "- Tokens/latência dependem dos campos de uso retornados pelo serviço; valores ausentes são indicados como indisponíveis.",
        "- A simulação continua sendo a clareira 2D experimental; este ensaio não avalia Godot.",
        "- A conclusão comportamental limita-se a no máximo três tentativas nesta única sessão.",
        "",
    ])
    return "\n".join(lines)


async def _main() -> None:
    raise RealExecutionBlocked("The legacy E-001 CLI is disabled for real inference.")
    settings = get_settings()
    provider = NvidiaNimProvider(settings)
    provider.validate_configuration()
    if settings.nvidia_model != MODEL_ID or settings.nvidia_base_url.rstrip("/") != NIM_BASE_URL:
        raise RuntimeError("E-001 was refused: configured model or NVIDIA endpoint did not match.")
    store = await SQLiteMemoryStore.open(settings.memory_db_path)
    try:
        result = await run_e001(store, settings, provider=provider)
        report_path = Path(__file__).resolve().parents[3] / "docs" / "experiments" / "E-001.md"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(render_report(result), encoding="utf-8")
        print(json.dumps({
            "experiment_id": result.experiment_id, "session_id": result.session_id,
            "status": result.status, "calls_reserved": result.budget["calls_reserved"],
            "remaining": result.budget["remaining"], "cycles": len(result.cycles),
            "report": str(report_path),
        }, ensure_ascii=False))
    finally:
        await store.close()


if __name__ == "__main__":
    asyncio.run(_main())
