"""Inspect a GLB entrance with dependency-free axial mesh rays."""

from __future__ import annotations

import json
import struct
from pathlib import Path


ASSET = Path(__file__).parents[1] / "assets/external/natural_structures/caves/cave_entrance_trellis.glb"


def read_glb() -> tuple[dict, bytes]:
    data = ASSET.read_bytes()
    if data[:4] != b"glTF" or struct.unpack_from("<I", data, 4)[0] != 2:
        raise ValueError("Expected a GLB 2.0 asset")
    json_length = struct.unpack_from("<I", data, 12)[0]
    document = json.loads(data[20 : 20 + json_length])
    binary_offset = 20 + json_length + 8
    return document, data[binary_offset:]


def intersections(vertices: list[tuple[float, ...]], indices: list[int], x: float, y: float) -> list[float]:
    origin = (x, y, -0.62)
    hits: list[float] = []
    for offset in range(0, len(indices), 3):
        a, b, c = (vertices[indices[offset + i]] for i in range(3))
        e1 = tuple(b[i] - a[i] for i in range(3))
        e2 = tuple(c[i] - a[i] for i in range(3))
        h = (-e2[1], e2[0], 0.0)
        determinant = e1[0] * h[0] + e1[1] * h[1]
        if abs(determinant) < 1e-10:
            continue
        inverse = 1.0 / determinant
        s = tuple(origin[i] - a[i] for i in range(3))
        u = inverse * (s[0] * h[0] + s[1] * h[1])
        if u < 0.0 or u > 1.0:
            continue
        cross = (
            s[1] * e1[2] - s[2] * e1[1],
            s[2] * e1[0] - s[0] * e1[2],
            s[0] * e1[1] - s[1] * e1[0],
        )
        v = inverse * cross[2]
        if v < 0.0 or u + v > 1.0:
            continue
        distance = inverse * (e2[0] * cross[0] + e2[1] * cross[1] + e2[2] * cross[2])
        if distance >= 0.0:
            hits.append(distance)
    hits.sort()
    unique: list[float] = []
    for distance in hits:
        if not unique or distance - unique[-1] > 0.002:
            unique.append(distance)
    return [round(origin[2] + distance, 3) for distance in unique]


def main() -> None:
    document, binary = read_glb()
    mesh = document["meshes"][0]["primitives"][0]
    accessors = document["accessors"]
    views = document["bufferViews"]

    def accessor_data(index: int) -> tuple[int, int, int]:
        accessor = accessors[index]
        view = views[accessor["bufferView"]]
        start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
        stride = view.get("byteStride", 0)
        return start, accessor["count"], stride

    position_accessor = accessors[mesh["attributes"]["POSITION"]]
    start, count, stride = accessor_data(mesh["attributes"]["POSITION"])
    stride = stride or 12
    vertices = [struct.unpack_from("<3f", binary, start + i * stride) for i in range(count)]
    index_accessor = accessors[mesh["indices"]]
    start, index_count, _ = accessor_data(mesh["indices"])
    indices = list(struct.unpack_from(f"<{index_count}I", binary, start))
    print(f"vertices={len(vertices)} triangles={len(indices) // 3}")
    print(f"bounds={position_accessor['min']} .. {position_accessor['max']}")
    print("Ray intersections on lines from z=-0.62 toward +Z (source units):")
    for y in (-0.20, -0.10, 0.0, 0.10, 0.20, 0.28):
        rows = {x: intersections(vertices, indices, x, y) for x in (-0.25, 0.0, 0.25)}
        print(f"  y={y:+.2f}: {rows}")


if __name__ == "__main__":
    main()
