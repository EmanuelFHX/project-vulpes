"""Assert scale consolidation preserves identities, placement and orientation."""

from __future__ import annotations

import json
import itertools
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BEFORE = ROOT / "docs/assets/rap-world-007d1/inventory-before.json"
AFTER = ROOT / "docs/assets/rap-world-007d1/inventory-after.json"
CONSOLIDATION = ROOT / "docs/assets/rap-world-007d1/scale-consolidation.json"


def close_vec(a: list[float], b: list[float], epsilon: float = 2e-5) -> bool:
    return len(a) == len(b) and all(abs(x - y) <= epsilon for x, y in zip(a, b))


def main() -> None:
    before = json.loads(BEFORE.read_text(encoding="utf-8"))
    after = json.loads(AFTER.read_text(encoding="utf-8"))
    report = json.loads(CONSOLIDATION.read_text(encoding="utf-8"))
    key = lambda row: (row["parent"], row["name"], row["asset"])
    old = {key(row): row for row in before["roots"]}
    new = {key(row): row for row in after["roots"]}
    dimensions = {row["scene"]: row["dimensions_m"] for row in json.loads((ROOT / "docs/assets/rap-world-007d/scale-audit.json").read_text(encoding="utf-8"))["assets"]}
    assert len(old) == len(new) == 10009
    assert old.keys() == new.keys(), "Root identities and inventory must be unchanged"
    trees = ground = untouched = 0
    canopy_envelopes: list[tuple[float, float, float]] = []
    for identity, previous in old.items():
        current = new[identity]
        assert close_vec(previous["position"], current["position"]), f"position changed: {identity}"
        for old_axis, new_axis in zip(previous["rotation_basis"], current["rotation_basis"]):
            assert close_vec(old_axis, new_axis), f"orientation changed: {identity}"
        if previous["category"] == "trees":
            trees += 1
            assert max(current["scale"]) - min(current["scale"]) < 2e-5, f"tree scale must remain uniform: {identity}"
            width = max(dimensions[identity[2]][0], dimensions[identity[2]][2]) * current["scale"][0]
            canopy_envelopes.append((current["position"][0], current["position"][2], width * 0.5))
        elif previous["category"] == "groundcover":
            ground += 1
            assert abs(previous["scale"][0] - current["scale"][0]) < 2e-5, f"groundcover X footprint changed: {identity}"
            assert abs(previous["scale"][2] - current["scale"][2]) < 2e-5, f"groundcover Z footprint changed: {identity}"
            height = dimensions[identity[2]][1] * current["scale"][1]
            assert 0.05 - 1e-4 <= height <= 1.0 + 1e-4, f"groundcover height outside approved bands: {identity}"
        else:
            untouched += 1
            assert close_vec(previous["scale"], current["scale"]), f"non-tree asset scale changed: {identity}"
    assert trees == 1345 and ground == 7853 and untouched == 811
    overlaps = [
        (radius_a + radius_b) / math.hypot(x_a - x_b, z_a - z_b)
        for (x_a, z_a, radius_a), (x_b, z_b, radius_b) in itertools.combinations(canopy_envelopes, 2)
        if math.hypot(x_a - x_b, z_a - z_b) > 0 and radius_a + radius_b > math.hypot(x_a - x_b, z_a - z_b)
    ]
    assert max(overlaps, default=0.0) <= 1.2501, "Conservative canopy envelopes exceed the allowed spacing cap"
    assert report["positions_and_rotations_preserved"]
    assert report["bake"]["instances_processed"] == 10009
    assert report["bake"]["batch_count"] == 112
    assert report["bake"]["incompatible_roots"] == 0
    print(f"PASS 007D.1: {len(old)} IDs, positions and rotations preserved; trees={trees}, groundcover={ground}, untouched scales={untouched}; conservative_envelope_overlaps={len(overlaps)}, max_ratio={max(overlaps, default=0.0):.3f}; bake=112 batches/10,009 meshes")


if __name__ == "__main__":
    main()
