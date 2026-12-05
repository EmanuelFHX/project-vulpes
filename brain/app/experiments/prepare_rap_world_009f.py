"""Prepare disposable spawn variants for the bounded 009F local mock runs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.simulation.ecosystem import load_world3d_scenario
from app.simulation.world import create_world_from_3d_manifest
from app.simulation.world3d import Point3
from app.simulation.biology import BiologyConfig


ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "godot" / "data"
OUTPUT = DATA / "rap-world-009f-run2"
OFFICIAL_BUNDLE = DATA / "ecosystem_initial_v1.json"
OFFICIAL_GEOGRAPHY = DATA / "world3d_vulpes_v2.json"


def _write_new(path: Path, value: dict[str, Any]) -> None:
    if path.exists():
        if json.loads(path.read_text(encoding="utf-8")) != value:
            raise FileExistsError(f"Refusing to replace a different existing artifact: {path}")
        return
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _verified_spawn(manifest: Any, profile: str, target_id: str,
                    plan: list[tuple[str, dict[str, Any]]]) -> tuple[float, float, float]:
    target = next(item for item in manifest.objects if item.object_id == target_id)
    anchor = target.interaction_position or target.position
    offsets = [(0.0, 0.0)] + [(dx, dy) for radius in (0.5, 1.0, 1.5, 2.0, 2.5, 3.0)
               for dx, dy in ((-radius, 0), (radius, 0), (0, -radius), (0, radius),
                              (-radius, -radius), (radius, -radius), (-radius, radius), (radius, radius))]
    for dx, dy in offsets:
        x, python_y = anchor.x + dx, -anchor.z + dy
        height = manifest.height_at(x, python_y)
        if height is None or not manifest.contains_walkable(x, python_y):
            continue
        trial = manifest.model_copy(update={
            "fox_spawn_markers": [Point3(x=x, y=height, z=-python_y)],
        })
        world = create_world_from_3d_manifest(trial, biology=BiologyConfig())
        if target_id not in {item.object_ref.object_id for item in world.perceive().visible_objects}:
            continue
        results = [world.execute({"kind": kind, "parameters": parameters})
                   for kind, parameters in plan]
        if all(result.status.value == "succeeded" for result in results):
            print(f"preflight {profile}: XY=({x:.3f},{python_y:.3f}), "
                  f"actions={[result.status.value for result in results]}")
            return x, python_y, height
    raise RuntimeError(f"No validated walkable spawn near {target_id} for {profile}.")


def prepare() -> dict[str, list[dict[str, str]]]:
    manifest, _ = load_world3d_scenario(OFFICIAL_BUNDLE)
    geo_source = json.loads(OFFICIAL_GEOGRAPHY.read_text(encoding="utf-8"))
    bundle_source = json.loads(OFFICIAL_BUNDLE.read_text(encoding="utf-8"))
    # Each temporary spawn is on the validated walkable approach side of its target.
    targets = {
        "water": ("water-river-01", [("approach", {"target": {"object_id": "water-river-01"}}),
                                      ("drink", {"target": {"object_id": "water-river-01"}}),
                                      ("observe", {})]),
        "water-river-02": ("water-river-02", [("approach", {"target": {"object_id": "water-river-02"}}),
                                                ("drink", {"target": {"object_id": "water-river-02"}}),
                                                ("observe", {})]),
        "water-lake-01": ("water-lake-01", [("approach", {"target": {"object_id": "water-lake-01"}}),
                                              ("drink", {"target": {"object_id": "water-lake-01"}}),
                                              ("observe", {})]),
        "food": ("food-berries-01", [("eat", {"target": {"object_id": "food-berries-01"}}),
                                     ("observe", {}), ("wait", {"ticks": 1})]),
        "food-exhaust": ("food-berries-01", [("eat", {"target": {"object_id": "food-berries-01"}})]),
        "water-exhaust": ("water-river-01", [("drink", {"target": {"object_id": "water-river-01"}})]),
        "inspect": ("rock-01", [("inspect", {"target": {"object_id": "rock-01"}}),
                                ("observe", {}), ("wait", {"ticks": 1})]),
        "structure-inspect": ("burrow-01", [("observe", {"target": {"object_id": "burrow-01"}}),
                                              ("inspect", {"target": {"object_id": "burrow-01"}}),
                                              ("observe", {"target": {"object_id": "burrow-01"}})]),
    }
    outputs: dict[str, list[dict[str, str]]] = {}
    for profile, (target_id, plan) in targets.items():
        x, python_y, height = _verified_spawn(manifest, profile, target_id, plan)
        geography = dict(geo_source)
        geography["fox_spawn_markers"] = [{"x": x, "y": height, "z": -python_y}]
        profile_dir = OUTPUT / profile
        profile_dir.mkdir(parents=True, exist_ok=True)
        geography_name = "world3d_vulpes_v2.json"
        _write_new(profile_dir / geography_name, geography)
        bundle = dict(bundle_source)
        bundle["geography_manifest"] = geography_name
        bundle_name = "ecosystem_initial_v1.json"
        _write_new(profile_dir / bundle_name, bundle)

        trial_manifest, _ = load_world3d_scenario(profile_dir / bundle_name)
        world = create_world_from_3d_manifest(trial_manifest, biology=BiologyConfig())
        results = [world.execute({"kind": kind, "parameters": parameters}) for kind, parameters in plan]
        if any(result.status.value != "succeeded" for result in results):
            raise RuntimeError(f"Disposable {profile} preflight failed: "
                               f"{[(result.status.value, str(result.error_code)) for result in results]}")
        outputs[profile] = [{
            "environment_id": world.environment_id,
            "spawn_python_xy": json.dumps({"x": x, "y": python_y}),
            "visible_ids": json.dumps([item.object_ref.object_id for item in world.perceive().visible_objects]),
            "actions": json.dumps([result.status.value for result in results]),
        }]

    neutral, _ = load_world3d_scenario(OFFICIAL_BUNDLE)
    neutral_world = create_world_from_3d_manifest(neutral, biology=BiologyConfig())
    for kind, parameters in (("approach", {"position": {"x": 3.0, "y": 0.0}}),
                             ("wait", {"ticks": 1}), ("rest", {"ticks": 1})):
        result = neutral_world.execute({"kind": kind, "parameters": parameters})
        if result.status.value != "succeeded":
            raise RuntimeError(f"Neutral profile preflight failed: {kind}/{result.error_code}")
    outputs["wait-rest"] = [{
        "environment_id": neutral_world.environment_id,
        "spawn_python_xy": json.dumps(neutral_world.perceive().fox_position.model_dump(mode="json")),
        "visible_ids": json.dumps([item.object_ref.object_id for item in neutral_world.perceive().visible_objects]),
        "first_action": "approach/wait/rest succeeded",
    }]
    return outputs


if __name__ == "__main__":
    print(json.dumps(prepare(), ensure_ascii=False, indent=2))
