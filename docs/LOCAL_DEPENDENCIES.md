# Local dependencies excluded from the public checkpoint

This file records project inputs intentionally kept out of the public repository.

## Operator-provided cave model

The TRELLIS.2 cave model under `godot/assets/external/natural_structures/caves/` has no public redistribution license. Its use in this project was authorized, but public redistribution was not. The model and its optimized/imported derivatives remain local. Scenes or tools that reference `cave_entrance_trellis*` will need that asset restored locally; without it, those cave previews and related diagnostics are incomplete.

## Fox source file and audit metadata

The redistributable animated fox GLB and Godot import sidecar are included. The original Blender `.blend` source and local audit JSON remain on the development machine; the GLB contains the model and animation clips needed by the checked-in viewer scenes.

## Local runtime data and configuration

The local `.env`, SQLite databases, backups, virtual environment, Godot import cache, logs, and agent/editor profiles are excluded. Recreate Python dependencies from the project's dependency declarations and configure local environment values without committing credentials. Historical databases must remain local and must not be used as disposable test databases.

## Regenerable Godot state

Godot's `.godot/` directory is excluded. Open the project with Godot 4.4 to regenerate import/cache data. Checked-in `.import` sidecars and licensed source assets are retained where present.

## Asset licensing

Redistributable nature and cave assets are included with their local license/provenance notices. Archives are excluded when the extracted, licensed project inputs are sufficient. Assets without confirmed public redistribution rights remain local and are not required for the backend's authoritative simulation.

## Evidence images and local profiles

`docs/assets/` and `godot/screenshots/` are not part of this checkpoint because their images and evidence metadata were not individually reviewed for private information. Markdown reports can therefore contain links to locally retained evidence that is absent from the public clone. `.codex/`, `.godot_task_profile/`, lock files, and temporary diagnostics are also local-only.
