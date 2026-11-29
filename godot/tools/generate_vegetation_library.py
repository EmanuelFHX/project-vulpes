"""Create reusable Godot scenes around supplied FBX source models.

Run from the repository root with the project's existing Python interpreter:
    brain/.venv/Scripts/python.exe godot/tools/generate_vegetation_library.py
Only scenes in scenes/natures/library are generated; source FBX and hand-authored
scenes are never changed. Existing generated scene files are skipped.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets" / "nature"
SCENES = ROOT / "scenes" / "natures" / "library"
SCRIPT = "res://scripts/VegetationAsset3D.gd"

CATEGORIES = {
    "trees": (0, 0.80, 1.20, 25.0, 4.0, 0.25, 1.5),
    "bushes": (1, 0.80, 1.25, 30.0, 1.5, 0.35, 0.9),
    "grass": (2, 0.80, 1.30, 35.0, 0.30, 0.15, 0.4),
    "ferns": (3, 0.80, 1.25, 35.0, 0.50, 0.20, 0.6),
    "mushrooms": (4, 0.80, 1.30, 25.0, 0.35, 0.15, 0.3),
    "rocks": (5, 0.75, 1.25, 45.0, 1.5, 0.35, 0.8),
    "logs": (6, 0.80, 1.20, 20.0, 2.0, 0.30, 0.7),
    "flowers": (7, 0.80, 1.30, 30.0, 0.40, 0.15, 0.4),
}


def category_for(folder: str, stem: str) -> str:
    name = stem.casefold()
    if folder == "trees":
        return "trees"
    if folder == "bushes" and ("cactusflower" in name or name.startswith("flowers")):
        return "flowers"
    if name.startswith("flowers"):
        return "flowers"
    return folder if folder in CATEGORIES else "bushes"


def quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def scene_text(folder: str, filename: str, category: str) -> str:
    enum, scale_min, scale_max, slope, spacing, radius, height = CATEGORIES[category]
    stem = Path(filename).stem
    scene_name = re.sub(r"[^A-Za-z0-9]+", "_", stem).strip("_")
    asset_id = f"{category[:-1] if category == 'trees' else category}_{stem.casefold()}"
    source = f"res://assets/nature/{folder}/{filename}"
    return f'''[gd_scene load_steps=3 format=3]

[ext_resource type="Script" path="{SCRIPT}" id="1_asset"]
[ext_resource type="PackedScene" path="{source}" id="2_model"]

[node name="{scene_name}" type="Node3D"]
script = ExtResource("1_asset")
asset_id = {quote(asset_id)}
category = {enum}
scale_min = {scale_min}
scale_max = {scale_max}
maximum_ground_slope_degrees = {slope}
minimum_spacing_m = {spacing}
collision_radius_m = {radius}
collision_height_m = {height}

[node name="Model" parent="." instance=ExtResource("2_model")]
'''


def main() -> None:
    created = skipped = 0
    for category in CATEGORIES:
        (SCENES / category).mkdir(parents=True, exist_ok=True)
    for source_folder in ("trees", "bushes", "grass", "rocks", "logs"):
        source_dir = ASSETS / source_folder
        if not source_dir.is_dir():
            continue
        for model in sorted(source_dir.glob("*.fbx"), key=lambda item: item.name.casefold()):
            category = category_for(source_folder, model.stem)
            target = SCENES / category / f"{model.stem.casefold()}.tscn"
            if target.exists():
                skipped += 1
                continue
            target.write_text(scene_text(source_folder, model.name, category), encoding="utf-8")
            created += 1
    print(f"Created {created} reusable scenes; skipped {skipped} existing scenes.")
    for category in CATEGORIES:
        print(f"{category}: {len(list((SCENES / category).glob('*.tscn')))} scenes")


if __name__ == "__main__":
    main()
