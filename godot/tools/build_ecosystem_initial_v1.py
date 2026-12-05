"""Build the approved functional bundle from the preserved spatial proposal."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "godot/data/ecosystem_initial_v1_candidate.json"
OUTPUT = ROOT / "godot/data/ecosystem_initial_v1.json"

FACTS = {
    "rock-01": ("Rocha de formato irregular.", "forma", "irregular"),
    "rock-02": ("Rocha de formato irregular.", "forma", "irregular"),
    "fallen-log-01": ("Tronco caído com superfície de madeira exposta.", "superficie", "madeira exposta"),
    "fallen-log-02": ("Tronco caído com superfície de madeira exposta.", "superficie", "madeira exposta"),
    "tree-01": ("Conífera alta com copa verde.", "asset_visual", "conífera"),
    "tree-02": ("Árvore de casca clara e copa verde.", "casca", "clara"),
    "cave-01": ("Abertura escura na entrada rochosa.", "aparência_da_entrada", "abertura escura"),
    "burrow-01": ("Abertura baixa na estrutura de terra.", "formato_da_entrada", "abertura baixa"),
    "burrow-02": ("Abertura baixa na estrutura de terra.", "formato_da_entrada", "abertura baixa"),
    "hollow-log-01": ("Abertura visível na extremidade do tronco.", "extremidade", "aberta"),
    "hollow-log-02": ("Abertura visível na extremidade do tronco.", "extremidade", "aberta"),
    "rock-shelter-01": ("Recesso sob uma formação rochosa.", "formato", "recesso sob rochas"),
    "rock-shelter-02": ("Recesso sob uma formação rochosa.", "formato", "recesso sob rochas"),
}


def main() -> None:
    proposal = json.loads(SOURCE.read_text(encoding="utf-8"))
    objects = []
    for entity in proposal["entities"]:
        entity_id = entity["id"]
        category = entity["category"]
        source = entity["godot_position_xyz"]
        access = entity["interaction_position_godot_xyz"]
        resource_type = entity["logical_type_candidate"] if category in {"water", "food"} else None
        item = {
            "object_id": entity_id,
            "category": category,
            "kind": entity["logical_type_candidate"],
            "position": dict(zip(("x", "y", "z"), source, strict=True)),
            "interaction_position": dict(zip(("x", "y", "z"), access, strict=True)),
            "visual_reference": entity["visual_reference"],
            "accessibility": {
                "sector": entity["sector"],
                "local_walkable": entity["local_walkable"],
                "connected_to_spawn_by_validated_grid": entity["reachable_from_spawn_by_validated_grid_segments"],
                "physical_clearance_certified": False,
            },
            "appearance": entity.get("appearance", ""),
            "apparent_properties": {},
            "hidden_properties": {},
            "inspection_stages": [],
            "simulation_enabled": True,
            "usable_actions": ["observe", "inspect", "approach"],
            "collision_radius_m": 0.0,
            "blocks_movement": False,
            "blocks_vision": False,
            "resource_type": resource_type,
            "quantity": entity["quantity_candidate"] if resource_type else None,
            "unit_size": 1.0 if resource_type else None,
        }
        if resource_type == "water":
            item["appearance"] = "Ponto de acesso à água junto à margem; a superfície aquática é a referência visual."
            item["apparent_properties"] = {"tipo": "água", "local": "margem"}
            item["usable_actions"].append("drink")
        elif resource_type == "food":
            item["appearance"] = "Arbusto individual com frutos visíveis; disponibilidade e quantidade são autoritativas no backend."
            item["apparent_properties"] = {"tipo": "arbusto com frutos"}
            item["usable_actions"].append("eat")
        elif category in {"investigable", "structure"}:
            text, key, value = FACTS[entity_id]
            item["appearance"] = text
            item["apparent_properties"] = {"tipo": entity["logical_type_candidate"]}
            item["hidden_properties"] = {key: value}
            item["inspection_stages"] = [[{
                "property_key": key,
                "value": value,
                "description": text,
            }]]
        objects.append(item)

    bundle = {
        "ecosystem_contract_version": 1,
        "environment_id": "rap-world-001-geography-v2-ecosystem-v1",
        "geography_environment_id": "rap-world-001-geography-v2",
        "functional_content_revision": "ecosystem-v1",
        "coordinate_system": "godot_xz_to_python_xy_v2",
        "geography_manifest": "world3d_vulpes_v2.json",
        "objects": objects,
    }
    ids = [item["object_id"] for item in objects]
    assert len(objects) == 20 and len(ids) == len(set(ids))
    assert sum(item["category"] == "water" for item in objects) == 3
    assert sum(item["category"] == "food" for item in objects) == 4
    assert sum(item["category"] == "investigable" for item in objects) == 6
    assert sum(item["category"] == "structure" for item in objects) == 7
    OUTPUT.write_text(json.dumps(bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Built {OUTPUT.relative_to(ROOT)} with {len(objects)} unique entities")


if __name__ == "__main__":
    main()
