"""Versioned functional content layered over an unchanged geographic manifest."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import ConfigDict, Field, model_validator

from app.schemas.contracts import ContractModel
from app.simulation.world3d import (
    COORDINATE_SYSTEM_V2,
    GEOGRAPHY_ENVIRONMENT_V2,
    FunctionalSceneObject,
    World3DManifest,
    load_world3d_manifest,
)

ECOSYSTEM_ENVIRONMENT_ID = "rap-world-001-geography-v2-ecosystem-v1"
ECOSYSTEM_REVISION = "ecosystem-v1"
EXPECTED_IDS = {
    "water-river-01", "water-river-02", "water-lake-01",
    "food-berries-01", "food-berries-02", "food-berries-03", "food-berries-04",
    "rock-01", "rock-02", "fallen-log-01", "fallen-log-02", "tree-01", "tree-02",
    "cave-01", "burrow-01", "burrow-02", "hollow-log-01", "hollow-log-02",
    "rock-shelter-01", "rock-shelter-02",
}


class FunctionalEcosystemManifest(ContractModel):
    """Functional population; geographic samples remain in the referenced v2 file."""

    model_config = ConfigDict(allow_inf_nan=False)

    ecosystem_contract_version: Literal[1]
    environment_id: str = Field(min_length=1, max_length=128)
    geography_environment_id: str = Field(min_length=1, max_length=128)
    functional_content_revision: str = Field(min_length=1, max_length=64)
    coordinate_system: str
    geography_manifest: str = Field(min_length=1, max_length=128)
    objects: list[FunctionalSceneObject] = Field(min_length=20, max_length=20)

    @model_validator(mode="after")
    def validate_ecosystem(self) -> "FunctionalEcosystemManifest":
        if self.environment_id != ECOSYSTEM_ENVIRONMENT_ID:
            raise ValueError("unexpected ecosystem environment_id")
        if self.geography_environment_id != GEOGRAPHY_ENVIRONMENT_V2:
            raise ValueError("ecosystem must reference the approved geography v2")
        if self.functional_content_revision != ECOSYSTEM_REVISION:
            raise ValueError("unsupported functional content revision")
        if self.coordinate_system != COORDINATE_SYSTEM_V2:
            raise ValueError("ecosystem requires coordinate convention v2")
        if Path(self.geography_manifest).name != "world3d_vulpes_v2.json":
            raise ValueError("ecosystem must reference world3d_vulpes_v2.json")
        ids = [item.object_id for item in self.objects]
        if set(ids) != EXPECTED_IDS or len(ids) != len(set(ids)):
            raise ValueError("ecosystem must contain the 20 approved unique identifiers")
        categories = {item.object_id: item.category for item in self.objects}
        expected_categories = {
            **{key: "water" for key in ("water-river-01", "water-river-02", "water-lake-01")},
            **{key: "food" for key in ("food-berries-01", "food-berries-02", "food-berries-03", "food-berries-04")},
            **{key: "investigable" for key in ("rock-01", "rock-02", "fallen-log-01", "fallen-log-02", "tree-01", "tree-02")},
            **{key: "structure" for key in ("cave-01", "burrow-01", "burrow-02", "hollow-log-01", "hollow-log-02", "rock-shelter-01", "rock-shelter-02")},
        }
        if categories != expected_categories:
            raise ValueError("ecosystem categories do not match the approved population")
        for item in self.objects:
            if item.interaction_position is None or not item.visual_reference:
                raise ValueError(f"{item.object_id} needs an access anchor and visual association")
            if item.category in {"water", "food"}:
                resource_type = "water" if item.category == "water" else "food"
                quantity = 8.0 if resource_type == "water" else 5.0
                if item.resource_type != resource_type or item.quantity != quantity or item.unit_size != 1.0:
                    raise ValueError(f"{item.object_id} has incompatible resource initialization")
            elif item.resource_type is not None or item.quantity is not None or item.unit_size is not None:
                raise ValueError(f"non-resource {item.object_id} cannot carry resource state")
            if item.category in {"investigable", "structure"} and not item.inspection_stages:
                raise ValueError(f"{item.object_id} must have a supported inspection result")
        return self


def load_functional_ecosystem(path: str | Path) -> tuple[FunctionalEcosystemManifest, World3DManifest]:
    bundle_path = Path(path).resolve()
    bundle = FunctionalEcosystemManifest.model_validate(
        json.loads(bundle_path.read_text(encoding="utf-8"))
    )
    geography_path = (bundle_path.parent / bundle.geography_manifest).resolve()
    if geography_path.parent != bundle_path.parent:
        raise ValueError("geography manifest must remain beside the functional bundle")
    geography = load_world3d_manifest(geography_path)
    if (geography.environment_id != bundle.geography_environment_id
            or geography.coordinate_system != bundle.coordinate_system
            or geography.objects):
        raise ValueError("referenced geography is incompatible or already contains functional objects")
    data = geography.model_dump(mode="python")
    data["environment_id"] = bundle.environment_id
    data["objects"] = [item.model_dump(mode="python") for item in bundle.objects]
    effective = World3DManifest.model_validate(data)
    for item in effective.objects:
        if not effective.contains_walkable(
            item.interaction_position.x, -item.interaction_position.z
        ):
            raise ValueError(f"interaction anchor for {item.object_id} is not walkable")
        ground = effective.height_at(item.interaction_position.x, -item.interaction_position.z)
        if ground is None or abs(ground - item.interaction_position.y) > effective.max_step_height_m + 1e-6:
            raise ValueError(f"interaction anchor elevation for {item.object_id} is inconsistent")
    return bundle, effective


def load_world3d_scenario(path: str | Path) -> tuple[World3DManifest, FunctionalEcosystemManifest | None]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if "ecosystem_contract_version" not in raw:
        return load_world3d_manifest(path), None
    bundle, manifest = load_functional_ecosystem(path)
    return manifest, bundle
