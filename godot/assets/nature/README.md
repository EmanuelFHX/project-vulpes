# Nature asset source library

Original source FBX files from Ultimate Nature Pack - Jun 2019 are preserved in their source-oriented folders. The license is included as `LICENSE.txt`.

Reusable, editor-configurable scenes are organized by functional/artistic category under `res://scenes/natures/library/`.

The supplied pack provides 150 FBX models: 94 trees, 16 bush-family models, 13 grass/plant models, 21 rocks, and 6 logs/stumps. Flower models are regrouped into the flowers scene category while source files retain their original paths. The pack has no standalone fern or mushroom FBX. Some log models contain mushroom material surfaces as part of the original mesh.

Run `brain/.venv/Scripts/python.exe godot/tools/generate_vegetation_library.py` from the repository root to create wrappers for source FBX files not yet represented in the reusable library. The generator skips existing scenes and never modifies source assets or hand-authored scenes.
