"""Static GLB checks for the Fox AnimationTree work (no Godot dependency)."""

import json
import hashlib
import struct
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
GLB = ROOT / "godot/assets/animals/fox/optimized/fox.glb"
EXPECTED = {
    "Attack", "Death", "Eating", "Gallop", "Gallop_Jump", "Idle", "Idle_2",
    "Idle_2_HeadLow", "Idle_HitReact_Left", "Idle_HitReact_Right", "Jump_ToIdle", "Walk",
}


def read_glb(path: Path) -> tuple[dict, bytes]:
    data = path.read_bytes()
    magic, version, total_length, json_length = struct.unpack_from("<4sIII", data)
    assert magic == b"glTF" and version == 2 and total_length == len(data)
    binary_offset = 20 + json_length
    binary_length, binary_type = struct.unpack_from("<II", data, binary_offset)
    assert binary_type == 0x004E4942
    return json.loads(data[20:binary_offset]), data[binary_offset + 8 : binary_offset + 8 + binary_length]


def main() -> None:
    gltf, binary = read_glb(GLB)
    nodes = gltf["nodes"]
    roots = {node for scene in gltf["scenes"] for node in scene["nodes"]}
    animations = gltf["animations"]
    assert {clip["name"] for clip in animations} == EXPECTED
    assert len(animations) == 12

    root_channels = [
        {"clip": clip["name"], "path": channel["target"]["path"]}
        for clip in animations
        for channel in clip["channels"]
        if channel["target"]["node"] in roots
    ]
    assert not root_channels, f"Scene-root animation channels found: {root_channels}"
    assert all(clip["channels"] for clip in animations)
    body_index = next(i for i, node in enumerate(nodes) if node.get("name") == "Body")
    armature = next(node for node in nodes if node.get("name") == "AnimalArmature")
    parents = {child: i for i, node in enumerate(nodes) for child in node.get("children", [])}
    assert nodes[parents[body_index]].get("name") == "AnimalArmature"
    assert all(abs(value - 0.22) < 1e-5 for value in armature["scale"])
    body_motion = {}
    for clip in animations:
        body_channels = [
            channel for channel in clip["channels"]
            if channel["target"]["node"] == body_index and channel["target"]["path"] == "translation"
        ]
        assert len(body_channels) == 1, f"Expected one Body translation channel in {clip['name']}"
        channel = body_channels[0]
        accessor = gltf["accessors"][clip["samplers"][channel["sampler"]]["output"]]
        assert accessor["type"] == "VEC3" and accessor["componentType"] == 5126 and accessor["count"] > 0
        assert "sparse" not in accessor
        view = gltf["bufferViews"][accessor["bufferView"]]
        start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
        stride = view.get("byteStride", 12)
        samples = [
            struct.unpack_from("<3f", binary, start + i * stride)
            for i in range(accessor["count"])
        ]
        ranges = [max(axis) - min(axis) for axis in zip(*samples)]
        body_motion[clip["name"]] = {
            "range_glb_units_xyz": [round(value, 6) for value in ranges],
            "range_scene_meters_xyz": [round(value * armature["scale"][axis], 6) for axis, value in enumerate(ranges)],
        }
    for clip_name in ("Gallop_Jump", "Jump_ToIdle"):
        assert abs(body_motion[clip_name]["range_scene_meters_xyz"][1] - 0.284341) < 0.001
    report = {
        "source": "godot/assets/animals/fox/optimized/fox.glb",
        "sha256": hashlib.sha256(GLB.read_bytes()).hexdigest(),
        "scene_roots": [nodes[index].get("name", str(index)) for index in roots],
        "clip_names": sorted(clip["name"] for clip in animations),
        "clip_count": len(animations),
        "scene_root_animation_channels": root_channels,
        "body_bone_parent": "AnimalArmature",
        "body_translation_range_by_clip": body_motion,
        "result": "PASS",
    }
    evidence_dir = ROOT / "docs/assets/rap-world-007b"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    (evidence_dir / "asset-audit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"PASS: {len(animations)} named clips, all animated; no scene-root channels.")
    jump_range = body_motion["Gallop_Jump"]["range_scene_meters_xyz"]
    print(f"NOTE: Body bone translation varies up to {max(jump_range):.3f} m in Gallop_Jump; scene root remains unanimated.")


if __name__ == "__main__":
    main()
