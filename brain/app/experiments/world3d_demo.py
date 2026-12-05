"""Validate, mock, or serve a local Godot-authored 3D world without real providers."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from app.simulation.biology import BiologyConfig
from app.simulation.world import create_world_from_3d_manifest
from app.simulation.ecosystem import load_world3d_scenario

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MANIFEST = ROOT / "godot" / "data" / "world3d_demo.json"


def _summary(path: Path) -> tuple[object, object]:
    manifest, _ecosystem = load_world3d_scenario(path)
    world = create_world_from_3d_manifest(manifest, biology=BiologyConfig())
    state = world.perceive()
    print(json.dumps({
        "status": "valid",
        "environment_id": manifest.environment_id,
        "schema_version": manifest.schema_version,
        "coordinate_system": manifest.coordinate_system,
        "functional_objects": len(manifest.real_objects()),
        "decorative_objects_omitted": sum(not item.simulation_enabled for item in manifest.objects),
        "navigation_obstacles": len(manifest.obstacles),
        "walkable_regions": len(manifest.walkable_regions),
        "fox_position_python_xy": state.fox_position.model_dump(mode="json"),
        "initial_visible_object_ids": [item.object_ref.object_id for item in state.visible_objects],
        "initial_biology": state.biology,
    }, ensure_ascii=False, indent=2))
    return manifest, world


def _run_local_mock(manifest: object, world: object) -> None:
    water = next((item for item in manifest.objects
                  if item.simulation_enabled and item.resource_type == "water"), None)
    if water is None:
        raise SystemExit("O manifesto não contém uma fonte de água funcional.")
    visible_ids = {item.object_ref.object_id for item in world.perceive().visible_objects}
    if water.object_id not in visible_ids:
        raise SystemExit(
            "A demonstração local roteirizada requer água perceptível no início. "
            "Reposicione a fonte ou o marcador de início no editor."
        )
    approach = world.execute({
        "kind": "approach", "parameters": {"target": {"object_id": water.object_id}},
    })
    if approach.status.value != "succeeded":
        raise SystemExit(f"Aproximação mock rejeitada pelo ambiente: {approach.error_code}")
    drink = world.execute({
        "kind": "drink", "parameters": {"target": {"object_id": water.object_id}},
    })
    observe = world.execute({"kind": "observe", "parameters": {}}) if drink.status.value == "succeeded" else None
    print(json.dumps({
        "mode": "local_deterministic_mock",
        "provider_calls": 0,
        "actions": [
            {"kind": "approach", "status": approach.status.value,
             "position": approach.state.fox_position.model_dump(mode="json") if approach.state else None},
            {"kind": "drink", "status": drink.status.value,
             "error_code": drink.error_code.value if drink.error_code else None},
            {"kind": "observe", "status": observe.status.value if observe else "not_run"},
        ],
        "final_tick": world.tick,
        "final_position_python_xy": world.perceive().fox_position.model_dump(mode="json"),
        "final_biology": world.perceive().biology,
    }, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--mock", action="store_true", help="run a bounded local deterministic mock")
    mode.add_argument("--serve", action="store_true", help="start the loopback-only supervised mock API")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    path = args.manifest.resolve()
    manifest, world = _summary(path)
    if args.mock:
        _run_local_mock(manifest, world)
    elif args.serve:
        if not 1 <= args.port <= 65535:
            raise SystemExit("Porta inválida.")
        os.environ["RAPOSA_WORLD3D_MANIFEST"] = str(path)
        import uvicorn

        uvicorn.run("app.live_demo_app:app", host="127.0.0.1", port=args.port, log_level="info")


if __name__ == "__main__":
    main()
