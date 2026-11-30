"""Read-only baseline audit for the 007D.1 authored vegetation scene."""

from __future__ import annotations

import json
import math
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCENE = ROOT / "godot/scenes/WorldGeography3DDecorated.tscn"
SCALE_AUDIT = ROOT / "docs/assets/rap-world-007d/scale-audit.json"
OUTPUT = ROOT / "docs/assets/rap-world-007d1/inventory-before.json"


def percentile(values: list[float], value: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, math.ceil(len(ordered) * value) - 1)]


def main() -> None:
    scene_path = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else SCENE.resolve()
    output_path = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else OUTPUT
    source = scene_path.read_text(encoding="utf-8")
    resources = dict(
        (resource_id, path)
        for path, resource_id in re.findall(
            r'\[ext_resource [^\]]*?path="([^"]+)"[^\]]*?id="([^"]+)"[^\]]*?\]', source
        )
    )
    roots: list[dict] = []
    blocks = re.split(r"(?=\[node )", source)
    for block in blocks:
        if "metadata/vegetation_painter_managed = true" not in block:
            continue
        header = re.search(r'^\[node name="([^"]+)"[^\]]*\]', block, re.M)
        if not header:
            continue
        header_text = header.group(0)
        parent = re.search(r'parent="([^"]+)"', header_text)
        if not parent:
            continue
        name = header.group(1)
        instance = re.search(r'instance=ExtResource\("([^"]+)"\)', header_text)
        asset_match = re.search(r'metadata/vegetation_asset_path = "([^"]+)"', block)
        asset = asset_match.group(1) if asset_match else resources.get(instance.group(1), "") if instance else ""
        transform_match = re.search(r'^transform = Transform3D\(([^)]+)\)', block, re.M)
        if transform_match:
            values = [float(x.strip()) for x in transform_match.group(1).split(",")]
            columns = [[values[0], values[3], values[6]], [values[1], values[4], values[7]], [values[2], values[5], values[8]]]
            scales = [math.sqrt(sum(component**2 for component in column)) for column in columns]
            rotation = [[component / scale for component in column] for column, scale in zip(columns, scales)]
            sx, sy, sz = scales
            x, y, z = values[9:12]
        else:
            sx = sy = sz = 1.0
            rotation = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
            x = y = z = 0.0
        if "/trees/" in asset:
            category = "trees"
        elif "/grass/" in asset or "/flowers/" in asset:
            category = "groundcover"
        elif "/bushes/" in asset:
            category = "bushes"
        elif "/rocks/" in asset or "Rock_" in asset:
            category = "rocks"
        elif "/logs/" in asset or "WoodLog" in asset:
            category = "logs"
        else:
            category = "unresolved"
        roots.append({"name": name, "parent": parent.group(1), "asset": asset, "category": category, "position": [x, y, z], "scale": [sx, sy, sz], "rotation_basis": rotation})

    dimensions = json.loads(SCALE_AUDIT.read_text(encoding="utf-8"))["assets"]
    asset_heights = {item["scene"]: item["dimensions_m"][1] for item in dimensions}
    measured_samples = [item for item in dimensions if item["scene"].endswith(("pinetree_1.tscn", "birchtree_1.tscn", "grass.tscn"))]
    counts = Counter(item["category"] for item in roots)
    by_asset = Counter(item["asset"] or "MISSING" for item in roots)
    tree_roots = [item for item in roots if item["category"] == "trees"]
    nearest: list[float] = []
    for index, tree in enumerate(tree_roots):
        x, _, z = tree["position"]
        nearest.append(min(math.hypot(x - other["position"][0], z - other["position"][2])
                           for other_index, other in enumerate(tree_roots) if other_index != index))
    current_heights = [asset_heights[item["asset"]] * item["scale"][1] for item in tree_roots if item["asset"] in asset_heights]
    inventory = {
        "source": str(scene_path),
        "managed_root_count": len(roots),
        "counts_by_category": dict(sorted(counts.items())),
        "counts_by_asset": dict(sorted(by_asset.items())),
        "measured_asset_dimensions_m": {item["scene"]: item["dimensions_m"] for item in measured_samples},
        "tree_height_m": {"min": min(current_heights), "median": statistics.median(current_heights), "p95": percentile(current_heights, .95), "max": max(current_heights)},
        "tree_nearest_neighbor_xz_m": {"min": min(nearest), "p10": percentile(nearest, .10), "median": statistics.median(nearest), "p90": percentile(nearest, .90)},
        "roots": roots,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(inventory, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in inventory.items() if key != "roots"}, indent=2))


if __name__ == "__main__":
    main()
