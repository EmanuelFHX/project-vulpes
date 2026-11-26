"""Execução determinística da Fase A, sem dependência do provedor NVIDIA."""

from __future__ import annotations

import asyncio
import json
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.cognition.models import CycleRecord
from app.cognition.orchestrator import CognitiveOrchestrator
from app.config import Settings
from app.memory.sqlite_store import SQLiteMemoryStore
from app.schemas.contracts import ModelFinalResponse, WorldPosition
from app.simulation.world import create_experimental_clearing

PROVIDER_ID = "mock.e003.deterministic-context-aware"


def _decision(objective: str, kind: str, parameters: dict[str, Any], rationale: str) -> str:
    return json.dumps({
        "objective": objective,
        "action": {"kind": kind, "parameters": parameters},
        "operational_rationale": rationale,
        "hypothesis": None,
    }, ensure_ascii=False)


@dataclass
class ContextAwareE003Provider:
    """Deterministic mock that asserts relevant context before choosing each action."""

    provider_id: str = PROVIDER_ID
    calls: int = 0
    contexts: list[dict[str, Any]] = field(default_factory=list)

    async def complete(self, prompt: str) -> ModelFinalResponse:
        marker = "CONTEXTO:\n"
        if marker not in prompt:
            raise AssertionError("Cognitive prompt is missing its structured context.")
        context = json.loads(prompt.split(marker, 1)[1])
        self.contexts.append(context)
        cycle_number = self.calls + 1
        self.calls += 1
        options = context["available_actions"]

        if cycle_number == 1:
            stone = next(
                obj for obj in context["perception"]["visible_objects"]
                if obj["object_ref"]["object_id"] == "stone-01"
            )
            inspect = _option(options, "inspect", "stone-01")
            approach = _option(options, "approach", "stone-01")
            assert stone["distance_m"] == 3.0
            assert inspect["available"] is False
            assert inspect["required_reach_m"] == 1.5
            assert approach["available"] is True
            reply = _decision(
                "Investigar stone-01", "approach", {"target": {"object_id": "stone-01"}},
                "A pedra está visível; aproximar-se é uma ação disponível antes da inspeção.",
            )
        elif cycle_number == 2:
            assert context["goal"] == "Investigar stone-01"
            previous = context["prior_action_results"][-1]
            assert previous["action"]["kind"] == "approach"
            assert previous["status"] == "succeeded"
            assert previous["result_perception"]["fox_position"] != {"x": 0.0, "y": 0.0}
            inspect = _option(options, "inspect", "stone-01")
            assert inspect["available"] is True
            reply = _decision(
                "Investigar stone-01", "inspect", {"target": {"object_id": "stone-01"}},
                "A inspeção da pedra agora está disponível após a aproximação registrada.",
            )
        elif cycle_number == 3:
            assert context["goal"] == "Investigar stone-01"
            discoveries = context["related_discoveries"]
            assert any(item["object_ref"]["object_id"] == "stone-01" for item in discoveries)
            assert any(discoveries[0]["property"]["description"] in item
                       for item in context["memory_summaries"])
            assert any(
                reference["memory_type"] == "discovery"
                and reference["source_discovery_id"]
                for reference in context.get("memory_context", [])
            )
            # Only continue after the persisted environmental discovery is present.
            description = discoveries[0]["property"]["description"]
            reply = _decision(
                "Investigar stone-01", "observe", {"target": {"object_id": "stone-01"}},
                f"Retomar a pedra considerando a descoberta ambiental lembrada: {description}",
            )
        else:
            raise AssertionError("E-003 phase A allows exactly three model decisions.")
        return ModelFinalResponse(final_response=reply)


def _option(options: list[dict[str, Any]], kind: str, object_id: str) -> dict[str, Any]:
    return next(
        option for option in options
        if option["kind"] == kind and option.get("target", {}).get("object_id") == object_id
    )


@dataclass
class E003PhaseAResult:
    provider_id: str
    cycles: list[CycleRecord]
    initial_position: WorldPosition
    final_position: WorldPosition
    provider: ContextAwareE003Provider
    discovery_ids: list[str]


async def run_e003_phase_a(
    memory: SQLiteMemoryStore, settings: Settings | None = None
) -> E003PhaseAResult:
    """Run the fixed three-cycle scenario using only a context-aware local mock."""
    world = create_experimental_clearing()
    initial_position = world.perceive().fox_position
    provider = ContextAwareE003Provider()
    runtime = CognitiveOrchestrator(
        world, memory, provider, settings or Settings(_env_file=None, cognition_max_cycles=3),
        execute_fallback_on_error=False,
    )
    cycles = await runtime.run_limited(3)
    if len(cycles) != 3 or any(cycle.status != "completed" for cycle in cycles):
        raise RuntimeError("E-003 phase A did not complete the expected three valid cycles.")
    discoveries = await memory.discoveries_for_object("stone-01")
    if not discoveries:
        raise RuntimeError("E-003 phase A completed without a persisted stone discovery.")
    return E003PhaseAResult(
        provider_id=provider.provider_id,
        cycles=cycles,
        initial_position=initial_position,
        final_position=world.perceive().fox_position,
        provider=provider,
        discovery_ids=[item.discovery.discovery_id for item in discoveries],
    )


async def _run_isolated_cli() -> None:
    """Execute a one-off local run in a temporary database and print an audit summary."""
    with tempfile.TemporaryDirectory(prefix="raposa-e003-") as directory:
        memory = await SQLiteMemoryStore.open(Path(directory) / "e003.sqlite3")
        try:
            result = await run_e003_phase_a(memory)
            summary = {
                "provider_id": result.provider_id,
                "session_id": result.cycles[0].session_id,
                "calls": result.provider.calls,
                "initial_position": result.initial_position.model_dump(mode="json"),
                "final_position": result.final_position.model_dump(mode="json"),
                "cycles": [
                    {
                        "cycle_id": str(cycle.cycle_id),
                        "provider_id": cycle.provider_id,
                        "status": cycle.status,
                        "objective": cycle.objective,
                        "action": cycle.action_kind,
                        "result": cycle.result_status,
                        "perception_tick": cycle.perception_tick,
                        "result_tick": cycle.result_perception.tick if cycle.result_perception else None,
                        "memories_used": cycle.memories_used,
                        "memory_context": cycle.memory_context,
                        "availability": cycle.action_availability,
                        "discoveries": cycle.discoveries,
                    }
                    for cycle in result.cycles
                ],
            }
            print(json.dumps(summary, ensure_ascii=False, indent=2))
        finally:
            await memory.close()


if __name__ == "__main__":
    asyncio.run(_run_isolated_cli())
