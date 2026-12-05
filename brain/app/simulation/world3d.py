"""Validated bridge from an authored Godot 3D scene to the authoritative 2D world.

Godot X/Z is the horizontal plane; Godot Y is elevation. Python keeps its
historical X/Y horizontal coordinates; the manifest declares the Y/Z mapping.
This module imports only an explicit export manifest, never scene visuals.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from pydantic import ConfigDict, Field, model_validator

from app.schemas.contracts import ContractModel, WorldPosition
from app.simulation.models import RealWorldObject

COORDINATE_SYSTEM_V1 = "godot_xz_to_python_xy_v1"
COORDINATE_SYSTEM_V2 = "godot_xz_to_python_xy_v2"
GEOGRAPHY_ENVIRONMENT_V1 = "rap-world-001-geography-v1"
GEOGRAPHY_ENVIRONMENT_V2 = "rap-world-001-geography-v2"


class Point3(ContractModel):
    model_config = ConfigDict(allow_inf_nan=False)

    x: float
    y: float
    z: float


class CircleObstacle(ContractModel):
    model_config = ConfigDict(allow_inf_nan=False)

    obstacle_id: str = Field(min_length=1, max_length=96)
    x: float
    z: float
    radius_m: float = Field(gt=0, le=100)
    blocks_vision: bool = False


class FunctionalSceneObject(ContractModel):
    model_config = ConfigDict(allow_inf_nan=False)

    object_id: str = Field(min_length=1, max_length=64)
    kind: str = Field(min_length=1, max_length=48)
    position: Point3
    interaction_position: Point3 | None = None
    category: str | None = Field(default=None, max_length=24)
    visual_reference: dict[str, Any] = Field(default_factory=dict)
    accessibility: dict[str, Any] = Field(default_factory=dict)
    appearance: str = Field(default="Objeto observado.", max_length=240)
    apparent_properties: dict[str, str] = Field(default_factory=dict)
    hidden_properties: dict[str, str] = Field(default_factory=dict)
    inspection_stages: list[list[dict[str, str]]] = Field(default_factory=list, max_length=16)
    simulation_enabled: bool = True
    usable_actions: list[str] = Field(default_factory=list, max_length=12)
    collision_radius_m: float = Field(default=0, ge=0, le=100)
    blocks_movement: bool = False
    blocks_vision: bool = False
    resource_type: str | None = Field(default=None, max_length=24)
    quantity: float | None = Field(default=None, ge=0)
    unit_size: float | None = Field(default=None, gt=0)


class HeightGrid(ContractModel):
    model_config = ConfigDict(allow_inf_nan=False)

    origin_x: float
    origin_z: float
    spacing_m: float = Field(gt=0, le=100)
    heights: list[list[float]] = Field(min_length=2, max_length=4096)
    walkable_mask: list[list[bool]] | None = None

    @model_validator(mode="after")
    def rectangular_grid(self) -> "HeightGrid":
        width = len(self.heights[0]) if self.heights else 0
        if width < 2 or any(len(row) != width for row in self.heights):
            raise ValueError("height grid must be rectangular and at least 2x2")
        if width * len(self.heights) > 4_000_000:
            raise ValueError("height grid exceeds the 4M sample limit")
        if any(not math.isfinite(value) for row in self.heights for value in row):
            raise ValueError("height grid contains a non-finite sample")
        if self.walkable_mask is not None and (
            len(self.walkable_mask) != len(self.heights)
            or any(len(mask_row) != width for mask_row in self.walkable_mask)
        ):
            raise ValueError("walkable_mask dimensions must match the height grid")
        return self


class World3DManifest(ContractModel):
    model_config = ConfigDict(allow_inf_nan=False)

    schema_version: int = Field(ge=1, le=1)
    environment_id: str = Field(min_length=1, max_length=128)
    coordinate_system: str
    bounds: dict[str, float]
    height_grid: HeightGrid
    max_step_height_m: float = Field(default=0.45, ge=0, le=10)
    max_slope_degrees: float = Field(default=38, gt=0, le=89)
    walkable_regions: list[list[Point3]] = Field(default_factory=list, max_length=1000)
    obstacles: list[CircleObstacle] = Field(default_factory=list, max_length=10000)
    objects: list[FunctionalSceneObject] = Field(default_factory=list, max_length=10000)
    fox_spawn_markers: list[Point3] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def validate_manifest(self) -> "World3DManifest":
        if self.coordinate_system not in {COORDINATE_SYSTEM_V1, COORDINATE_SYSTEM_V2}:
            raise ValueError("unsupported 3D coordinate_system")
        expected_geography_id = {
            COORDINATE_SYSTEM_V1: GEOGRAPHY_ENVIRONMENT_V1,
            COORDINATE_SYSTEM_V2: GEOGRAPHY_ENVIRONMENT_V2,
        }.get(self.coordinate_system)
        if self.environment_id in {GEOGRAPHY_ENVIRONMENT_V1, GEOGRAPHY_ENVIRONMENT_V2} and self.environment_id != expected_geography_id:
            raise ValueError("geography environment_id does not match coordinate_system")
        required = {"min_x", "max_x", "min_z", "max_z"}
        if set(self.bounds) != required:
            raise ValueError("bounds must contain exactly min_x, max_x, min_z, max_z")
        if not all(math.isfinite(v) for v in self.bounds.values()):
            raise ValueError("bounds must be finite")
        if self.bounds["min_x"] >= self.bounds["max_x"] or self.bounds["min_z"] >= self.bounds["max_z"]:
            raise ValueError("world bounds are inverted or empty")
        grid = self.height_grid
        grid_max_x = grid.origin_x + (len(grid.heights[0]) - 1) * grid.spacing_m
        grid_max_z = grid.origin_z + (len(grid.heights) - 1) * grid.spacing_m
        if (grid.origin_x > self.bounds["min_x"] or grid.origin_z > self.bounds["min_z"]
                or grid_max_x < self.bounds["max_x"] or grid_max_z < self.bounds["max_z"]):
            raise ValueError("height grid must cover all declared world bounds")
        ids = [obj.object_id for obj in self.objects]
        if len(ids) != len(set(ids)) or "fox-01" in ids:
            raise ValueError("functional object ids must be unique")
        supported_actions = {"observe", "inspect", "approach", "wait", "drink", "eat", "rest"}
        for obj in self.objects:
            if not set(obj.usable_actions).issubset(supported_actions):
                raise ValueError(f"object {obj.object_id} declares an unsupported action")
            if obj.resource_type not in (None, "water", "food"):
                raise ValueError(f"object {obj.object_id} has an unsupported resource type")
            if obj.resource_type is not None and obj.quantity is None:
                raise ValueError(f"resource {obj.object_id} must declare quantity")
            if obj.resource_type is None and obj.quantity is not None:
                raise ValueError(f"non-resource {obj.object_id} cannot declare resource quantity")
            if obj.resource_type is None and obj.unit_size is not None:
                raise ValueError(f"non-resource {obj.object_id} cannot declare a resource unit")
            if obj.interaction_position is not None and not (
                self.bounds["min_x"] <= obj.interaction_position.x <= self.bounds["max_x"]
                and self.bounds["min_z"] <= obj.interaction_position.z <= self.bounds["max_z"]
            ):
                raise ValueError(f"interaction point for {obj.object_id} lies outside world bounds")
        obstacle_ids = [item.obstacle_id for item in self.obstacles]
        if len(obstacle_ids) != len(set(obstacle_ids)):
            raise ValueError("navigation obstacle ids must be unique")
        for polygon in self.walkable_regions:
            if len(polygon) < 3:
                raise ValueError("walkable regions need at least three vertices")
            if any(not (self.bounds["min_x"] <= point.x <= self.bounds["max_x"]
                        and self.bounds["min_z"] <= point.z <= self.bounds["max_z"])
                   for point in polygon):
                raise ValueError("walkable region vertex lies outside world bounds")
        for point in self.fox_spawn_markers:
            if not (self.bounds["min_x"] <= point.x <= self.bounds["max_x"]
                    and self.bounds["min_z"] <= point.z <= self.bounds["max_z"]):
                raise ValueError("fox spawn marker lies outside world bounds")
        return self

    def python_position(self, point: Point3) -> WorldPosition:
        """Drop elevation and convert the declared horizontal coordinate system."""
        return WorldPosition(x=point.x, y=self._python_y(point.z))

    def _python_y(self, godot_z: float) -> float:
        return -godot_z if self.coordinate_system == COORDINATE_SYSTEM_V2 else godot_z

    def _godot_z(self, python_y: float) -> float:
        return -python_y if self.coordinate_system == COORDINATE_SYSTEM_V2 else python_y

    def python_y_bounds(self) -> tuple[float, float]:
        converted = (self._python_y(self.bounds["min_z"]), self._python_y(self.bounds["max_z"]))
        return min(converted), max(converted)

    def contains_walkable(self, x: float, y: float) -> bool:
        z = self._godot_z(y)
        if not (self.bounds["min_x"] <= x <= self.bounds["max_x"] and self.bounds["min_z"] <= z <= self.bounds["max_z"]):
            return False
        if not self.walkable_regions:
            in_region = True
        else:
            in_region = any(_point_in_polygon(x, z, polygon) for polygon in self.walkable_regions)
        if not in_region:
            return False
        if self.height_grid.walkable_mask is not None:
            grid = self.height_grid
            col = int(round((x - grid.origin_x) / grid.spacing_m))
            row = int(round((z - grid.origin_z) / grid.spacing_m))
            if not (0 <= row < len(grid.walkable_mask) and 0 <= col < len(grid.walkable_mask[row])):
                return False
            if not grid.walkable_mask[row][col]:
                return False
        return True

    def height_at(self, x: float, y: float) -> float | None:
        z = self._godot_z(y)
        grid = self.height_grid
        col = (x - grid.origin_x) / grid.spacing_m
        row = (z - grid.origin_z) / grid.spacing_m
        if col < 0 or row < 0 or col > len(grid.heights[0]) - 1 or row > len(grid.heights) - 1:
            return None
        x0, z0 = int(math.floor(col)), int(math.floor(row))
        x1, z1 = min(x0 + 1, len(grid.heights[0]) - 1), min(z0 + 1, len(grid.heights) - 1)
        tx, tz = col - x0, row - z0
        a, b = grid.heights[z0][x0], grid.heights[z0][x1]
        c, d = grid.heights[z1][x0], grid.heights[z1][x1]
        return (a * (1 - tx) + b * tx) * (1 - tz) + (c * (1 - tx) + d * tx) * tz

    def segment_is_walkable(self, start: WorldPosition, end: WorldPosition, fox_radius_m: float) -> bool:
        length = math.hypot(end.x - start.x, end.y - start.y)
        samples = max(1, math.ceil(length / min(0.25, self.height_grid.spacing_m / 2)))
        previous_height: float | None = None
        for idx in range(samples + 1):
            fraction = idx / samples
            x = start.x + (end.x - start.x) * fraction
            z = start.y + (end.y - start.y) * fraction
            if not self.contains_walkable(x, z):
                return False
            height = self.height_at(x, z)
            if height is None:
                return False
            if previous_height is not None:
                horizontal_step = length / samples
                rise = abs(height - previous_height)
                if rise > self.max_step_height_m + 1e-6:
                    return False
                if horizontal_step > 1e-6 and math.degrees(math.atan2(rise, horizontal_step)) > self.max_slope_degrees:
                    return False
            previous_height = height
        for obstacle in self.obstacles:
            distance = _point_segment_distance(
                obstacle.x, self._python_y(obstacle.z), start.x, start.y, end.x, end.y
            )
            if distance < obstacle.radius_m + fox_radius_m:
                return False
        return True

    def terrain_line_is_clear(self, start: WorldPosition, end: WorldPosition) -> bool:
        length = math.hypot(end.x - start.x, end.y - start.y)
        samples = max(1, math.ceil(length / min(0.5, self.height_grid.spacing_m / 2)))
        start_height = self.height_at(start.x, start.y)
        end_height = self.height_at(end.x, end.y)
        if start_height is None or end_height is None:
            return False
        start_eye, end_eye = start_height + 1.1, end_height + 0.7
        for idx in range(1, samples):
            fraction = idx / samples
            x = start.x + (end.x - start.x) * fraction
            z = start.y + (end.y - start.y) * fraction
            ground = self.height_at(x, z)
            if ground is None:
                return False
            sight_height = start_eye + (end_eye - start_eye) * fraction
            if ground > sight_height:
                return False
        for obstacle in self.obstacles:
            if obstacle.blocks_vision and _point_segment_distance(
                obstacle.x, self._python_y(obstacle.z), start.x, start.y, end.x, end.y
            ) <= obstacle.radius_m:
                return False
        return True

    def real_objects(self) -> list[RealWorldObject]:
        """Create only objects explicitly enabled for simulation; decor is omitted."""
        result: list[RealWorldObject] = []
        for item in self.objects:
            if not item.simulation_enabled:
                continue
            physical: dict[str, Any] = {"semantic_kind": item.kind}
            state: dict[str, Any] = {"available": True}
            if item.resource_type is not None:
                physical["resource_type"] = item.resource_type
                physical["unit_size"] = item.unit_size or 1.0
                physical["initial_quantity"] = item.quantity
            if item.quantity is not None:
                state["quantity"] = item.quantity
            result.append(RealWorldObject(
                object_id=item.object_id, true_name=item.kind,
                position=self.python_position(item.position), appearance=item.appearance,
                interaction_position=(self.python_position(item.interaction_position)
                                      if item.interaction_position is not None else None),
                visual_reference=item.visual_reference, category=item.category,
                accessibility=item.accessibility,
                apparent_properties=item.apparent_properties or {"tipo": item.kind}, apparent_state={},
                physical_properties=physical,
                allowed_actions=frozenset(item.usable_actions), state=state,
                collision_radius_m=item.collision_radius_m,
                blocks_movement=item.blocks_movement, blocks_vision=item.blocks_vision,
                hidden_properties=item.hidden_properties,
                inspection_stages=item.inspection_stages,
            ))
        return result


def load_world3d_manifest(path: str | Path) -> World3DManifest:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return World3DManifest.model_validate(raw)


def _point_in_polygon(x: float, z: float, polygon: list[Point3]) -> bool:
    inside = False
    previous = polygon[-1]
    for current in polygon:
        if ((current.z > z) != (previous.z > z)) and x < (previous.x - current.x) * (z - current.z) / (previous.z - current.z) + current.x:
            inside = not inside
        previous = current
    return inside


def _point_segment_distance(px: float, pz: float, ax: float, az: float, bx: float, bz: float) -> float:
    dx, dz = bx - ax, bz - az
    length_sq = dx * dx + dz * dz
    if length_sq == 0:
        return math.hypot(px - ax, pz - az)
    t = max(0.0, min(1.0, ((px - ax) * dx + (pz - az) * dz) / length_sq))
    return math.hypot(px - (ax + dx * t), pz - (az + dz * t))
