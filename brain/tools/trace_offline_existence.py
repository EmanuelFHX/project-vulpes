"""Run a bounded, disposable offline campaign and save sanitized telemetry."""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import tempfile
from collections import Counter
from pathlib import Path

from app.config import Settings
from app.experiments.persistent_world3d import PersistentWorld3DRuntime


def _point(snapshot: dict[str, object]) -> tuple[float, float]:
    position = snapshot["fox_position"]
    return float(position["x"]), float(position["y"])


async def run_campaign(cycles: int, output: Path) -> dict[str, object]:
    if not 1 <= cycles <= 2_000:
        raise ValueError("cycles must be between 1 and 2000")
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="vulpes-campaign-") as temporary:
        database = Path(temporary) / "existence.sqlite3"
        runtime = await PersistentWorld3DRuntime.create(
            database,
            settings=Settings(_env_file=None),
            physiology_contract_version=2,
            max_total_cycles=cycles,
            max_total_inferences=cycles,
        )
        trace: list[dict[str, object]] = []
        prior = await runtime.snapshot()
        path_length = 0.0
        try:
            for index in range(cycles):
                result = await runtime.run(cycles=1, timeout_seconds=30)
                current = await runtime.snapshot()
                old_x, old_y = _point(prior)
                x, y = _point(current)
                distance = math.hypot(x - old_x, y - old_y)
                path_length += distance
                last = result.get("last_cycle_completed") or {}
                visible = current.get("objects", [])
                trace.append({
                    "cycle": index + 1,
                    "position": {"x": x, "y": y},
                    "heading_degrees": current.get("fox_heading_degrees"),
                    "distance_m": round(distance, 3),
                    "tick": current.get("tick"),
                    "simulation_time": current.get("simulation_time"),
                    "biology": current.get("biology"),
                    "action": last.get("action_kind"),
                    "result": last.get("result_status"),
                    "error": last.get("result_error_code"),
                    "objective": last.get("objective"),
                    "visible_ids": sorted(item["object_id"] for item in visible),
                    "resource_state": current.get("resources"),
                    "active_goal": current.get("active_goal"),
                    "plan": current.get("strategic_plan"),
                    "stop_reason": result.get("stop_reason"),
                })
                prior = current
                if result.get("stop_reason") not in {"cycles", "paused"}:
                    break
            positions = [row["position"] for row in trace]
            visited_cells = {(int(p["x"] // 10), int(p["y"] // 10)) for p in positions}
            actions = Counter(str(row["action"]) for row in trace)
            summary = {
                "provider": runtime.provider.provider_id,
                "environment_id": runtime.world.environment_id,
                "session_id": runtime.session_id,
                "cycles_requested": cycles,
                "cycles_recorded": len(trace),
                "path_length_m": round(path_length, 3),
                "explored_10m_cells": len(visited_cells),
                "bounding_box": {
                    "min_x": min(p["x"] for p in positions), "max_x": max(p["x"] for p in positions),
                    "min_y": min(p["y"] for p in positions), "max_y": max(p["y"] for p in positions),
                } if positions else {},
                "actions": dict(actions),
                "final": trace[-1] if trace else {},
                "trace": trace,
            }
            output.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
            return summary
        finally:
            await runtime.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cycles", type=int, default=600)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    summary = asyncio.run(run_campaign(args.cycles, args.output))
    print(json.dumps({key: value for key, value in summary.items() if key != "trace"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
