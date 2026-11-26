"""Geometria sensorial 2D para distância, campo de visão e linha de visão."""

from math import atan2, degrees, hypot

from pydantic import Field

from app.schemas.contracts import ContractModel, WorldPosition


class SensorConfig(ContractModel):
    max_distance_m: float = Field(default=8.0, gt=0, le=50)
    fov_degrees: float = Field(default=120.0, gt=0, le=360)
    interaction_reach_m: float = Field(default=1.5, gt=0, le=5)
    fox_collision_radius_m: float = Field(default=0.35, gt=0, le=1)


def distance_between(a: WorldPosition, b: WorldPosition) -> float:
    return hypot(b.x - a.x, b.y - a.y)


def bearing_from(origin: WorldPosition, target: WorldPosition) -> float:
    return degrees(atan2(target.y - origin.y, target.x - origin.x))


def relative_bearing(heading_degrees: float, bearing_degrees: float) -> float:
    return (bearing_degrees - heading_degrees + 180.0) % 360.0 - 180.0


def distance_to_segment(
    point: WorldPosition, start: WorldPosition, end: WorldPosition
) -> tuple[float, float]:
    """Retorna distância e projeção normalizada do ponto sobre o segmento."""
    dx = end.x - start.x
    dy = end.y - start.y
    length_squared = dx * dx + dy * dy
    if length_squared == 0:
        return distance_between(point, start), 0.0
    t = ((point.x - start.x) * dx + (point.y - start.y) * dy) / length_squared
    t_clamped = max(0.0, min(1.0, t))
    closest = WorldPosition(x=start.x + t_clamped * dx, y=start.y + t_clamped * dy)
    return distance_between(point, closest), t_clamped
