"""Read the imported locomotion clip timing/channels without editing the source GLB."""

import json
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GLB = ROOT / "godot/assets/animals/fox/optimized/fox.glb"


def read_glb() -> tuple[dict, bytes]:
    data = GLB.read_bytes()
    magic, version, total, json_size = struct.unpack_from("<4sIII", data)
    assert (magic, version, total) == (b"glTF", 2, len(data))
    binary_offset = 20 + json_size
    binary_size, binary_type = struct.unpack_from("<II", data, binary_offset)
    assert binary_type == 0x004E4942
    return json.loads(data[20:binary_offset]), data[binary_offset + 8:binary_offset + 8 + binary_size]


def accessor_values(gltf: dict, binary: bytes, index: int) -> list[tuple[float, ...]]:
    accessor = gltf["accessors"][index]
    view = gltf["bufferViews"][accessor["bufferView"]]
    components = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[accessor["type"]]
    start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    stride = view.get("byteStride", components * 4)
    return [struct.unpack_from("<" + "f" * components, binary, start + i * stride)
            for i in range(accessor["count"])]


def main() -> None:
    gltf, binary = read_glb()
    nodes = gltf["nodes"]
    report = {"source": str(GLB.relative_to(ROOT)), "clips": {}}
    for clip in gltf["animations"]:
        if clip["name"] not in ("Walk", "Gallop"):
            continue
        duration = 0.0
        channels = []
        for channel in clip["channels"]:
            sampler = clip["samplers"][channel["sampler"]]
            times = accessor_values(gltf, binary, sampler["input"])
            values = accessor_values(gltf, binary, sampler["output"])
            duration = max(duration, max(t[0] for t in times))
            node_name = nodes[channel["target"]["node"]].get("name", "")
            if node_name.startswith("IK") and channel["target"]["path"] == "translation":
                channels.append({
                    "bone": node_name,
                    "path": channel["target"]["path"],
                    "key_count": len(times),
                    "start_s": round(times[0][0], 4),
                    "end_s": round(times[-1][0], 4),
                    "translation_range_glb": [round(max(v[i] for v in values) - min(v[i] for v in values), 5) for i in range(len(values[0]))],
                    "translation_range_scene_m": [round((max(v[i] for v in values) - min(v[i] for v in values)) * 0.22, 5) for i in range(len(values[0]))],
                })
        report["clips"][clip["name"]] = {
            "duration_s": round(duration, 5),
            "single_cycle_hz_if_one_cycle": round(1.0 / duration, 4) if duration else None,
            "limb_channels": channels,
        }
    assert set(report["clips"]) == {"Walk", "Gallop"}
    out = ROOT / "docs/assets/rap-world-007c/gait-audit.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    for name, item in report["clips"].items():
        print(f"{name}: {item['duration_s']:.3f}s; {len(item['limb_channels'])} limb channels; timing is one-cycle upper estimate only")


if __name__ == "__main__":
    main()
