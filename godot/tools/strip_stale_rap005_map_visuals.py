"""Remove serialized RAP-WORLD-005 visual children so the live asset builder owns them.

The seven reusable structure roots, their transforms, IDs and the vegetation scene
text are preserved. NaturalStructureBuilder3D.gd rebuilds each visual from the
licensed asset scenes when the map is instantiated. A backup is required before
running this one-time scene cleanup.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path


SCENE = Path(__file__).resolve().parents[1] / "scenes/WorldGeography3DDecorated.tscn"
STRUCTURE_ROOTS = {
    "Cave01",
    "Burrow01",
    "Burrow02",
    "HollowLog01",
    "HollowLog02",
    "RockShelter01",
    "RockShelter02",
}


def main() -> None:
    raw = SCENE.read_bytes()
    text = raw.decode("utf-8")
    node_pattern = re.compile(r"(?ms)^\[node [^\r\n]*\r?\n.*?(?=^\[|\Z)")
    matches = list(node_pattern.finditer(text))
    roots_found: set[str] = set()
    remove: list[re.Match[str]] = []
    removed_by_root: Counter[str] = Counter()

    for match in matches:
        header = match.group(0).splitlines()[0]
        parent_match = re.search(r'parent="([^"]+)"', header)
        name_match = re.search(r'name="([^"]+)"', header)
        if parent_match is None or name_match is None:
            continue
        parent = parent_match.group(1)
        name = name_match.group(1)
        if parent == "NaturalStructuresRAP005":
            if name in STRUCTURE_ROOTS:
                roots_found.add(name)
            continue
        for root_name in STRUCTURE_ROOTS:
            root_path = f"NaturalStructuresRAP005/{root_name}"
            if parent == root_path or parent.startswith(root_path + "/"):
                remove.append(match)
                removed_by_root[root_name] += 1
                break

    if roots_found != STRUCTURE_ROOTS:
        raise RuntimeError(f"Expected seven map structure roots; found {sorted(roots_found)}")
    if len(remove) < 7 or set(removed_by_root) != STRUCTURE_ROOTS:
        raise RuntimeError(f"Expected saved visual children under every structure; found {dict(removed_by_root)}")

    for match in reversed(remove):
        text = text[: match.start()] + text[match.end() :]

    remaining_nodes = list(node_pattern.finditer(text))
    for match in remaining_nodes:
        header = match.group(0).splitlines()[0]
        parent_match = re.search(r'parent="([^"]+)"', header)
        if parent_match is None:
            continue
        parent = parent_match.group(1)
        if any(
            parent == f"NaturalStructuresRAP005/{root_name}"
            or parent.startswith(f"NaturalStructuresRAP005/{root_name}/")
            for root_name in STRUCTURE_ROOTS
        ):
            raise RuntimeError(f"Stale structure child remains: {header}")

    SCENE.write_bytes(text.encode("utf-8"))
    print(f"Removed {len(remove)} serialized visual child nodes: {dict(removed_by_root)}")
    print("Kept all seven structure instance roots; runtime builder will add current external asset compositions.")


if __name__ == "__main__":
    main()
