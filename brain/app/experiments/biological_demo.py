"""Deterministic, offline biology scenario using a disposable SQLite database."""

from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path
from typing import Any

from app.memory.sqlite_store import SQLiteMemoryStore
from app.simulation.world import create_biological_clearing


async def run_demo(database_path: Path) -> list[dict[str, Any]]:
    """Run a fixed environment validation sequence; this is not model behavior."""
    store = await SQLiteMemoryStore.open(
        database_path, agent_id="rap-008-biology-demo", display_name="Biology demo",
    )
    world = create_biological_clearing()
    def state_summary() -> dict[str, Any]:
        state = world.perceive()
        return {"tick": state.tick, "fox_position": state.fox_position.model_dump(mode="json"),
                "biology": state.biology, "resources": state.resources}

    results: list[dict[str, Any]] = [{"step": "initial", "state": state_summary()}]
    actions = [
        ("wait", {"ticks": 2}, "time_passage"),
        ("approach", {"target": {"object_id": "water-01"}}, "approach_water"),
        ("drink", {"target": {"object_id": "water-01"}}, "drink"),
        ("approach", {"target": {"object_id": "food-01"}}, "approach_food"),
        ("eat", {"target": {"object_id": "food-01"}}, "eat"),
        ("rest", {"ticks": 3}, "rest"),
    ]
    try:
        for kind, parameters, label in actions:
            result = world.execute({"kind": kind, "parameters": parameters})
            if result.status.value != "succeeded":
                raise RuntimeError(f"Deterministic biology step {label} was rejected: {result.error_code}")
            await store.record_action_result(result)
            results.append({
                "step": label, "tick": result.state.tick if result.state else None,
                "action": kind, "status": result.status.value,
                "biological_transition": result.biological_transition,
                "events": [event.model_dump(mode="json") for event in result.events],
                "state": state_summary(),
            })
        persisted = await store.recent_biological_events(50)
        results.append({"step": "persisted", "biological_event_count": len(persisted),
                        "event_kinds": sorted({record["kind"] for record in persisted}),
                        "final_biology": state_summary()["biology"]})
        return results
    finally:
        await store.close()


async def _main() -> None:
    with tempfile.TemporaryDirectory(prefix="rap-008-biology-") as temporary:
        output = await run_demo(Path(temporary) / "biology-demo.sqlite3")
        print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(_main())
