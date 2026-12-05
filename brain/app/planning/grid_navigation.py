"""A* routes over the walkable samples of a World3DManifest grid."""

from __future__ import annotations

import heapq
import math

from app.schemas.contracts import WorldPosition
from app.simulation.world3d import World3DManifest


def find_grid_route(
    manifest: World3DManifest,
    start: WorldPosition,
    goal: WorldPosition,
    fox_radius_m: float = 0.25,
) -> list[WorldPosition] | None:
    """Return a walkable route, or None when either endpoint cannot be reached."""
    if not math.isfinite(fox_radius_m) or fox_radius_m < 0:
        return None
    if not manifest.segment_is_walkable(start, start, fox_radius_m):
        return None
    if not manifest.segment_is_walkable(goal, goal, fox_radius_m):
        return None
    if start == goal:
        return [start]
    grid = manifest.height_grid
    spacing = grid.spacing_m
    rows, cols = len(grid.heights), len(grid.heights[0])

    def position(node: tuple[int, int]) -> WorldPosition:
        row, col = node
        x = grid.origin_x + col * spacing
        z = grid.origin_z + row * spacing
        return WorldPosition(x=x, y=manifest._python_y(z))

    def connectors(point: WorldPosition) -> list[tuple[int, int]]:
        native_z = manifest._godot_z(point.y)
        col = (point.x - grid.origin_x) / spacing
        row = (native_z - grid.origin_z) / spacing
        candidates = {
            (r, c)
            for r in (math.floor(row), math.ceil(row))
            for c in (math.floor(col), math.ceil(col))
            if 0 <= r < rows and 0 <= c < cols
        }
        def connector_is_walkable(node: tuple[int, int]) -> bool:
            target = position(node)
            if not manifest.segment_is_walkable(point, target, fox_radius_m):
                return False
            if not (abs(col - node[1]) > 1e-9 and abs(row - node[0]) > 1e-9):
                return True
            sides = ((math.floor(row), node[1]), (node[0], math.floor(col)))
            return all(
                side in candidates
                and manifest.segment_is_walkable(point, position(side), fox_radius_m)
                and manifest.segment_is_walkable(position(side), target, fox_radius_m)
                for side in sides
            )

        return sorted(
            (node for node in candidates if connector_is_walkable(node)),
            key=lambda node: math.hypot(position(node).x - point.x, position(node).y - point.y),
        )

    starts, goals = connectors(start), set(connectors(goal))
    if not starts or not goals:
        return None

    def neighbors(node: tuple[int, int]):
        row, col = node
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == dc == 0:
                    continue
                nxt = row + dr, col + dc
                if not (0 <= nxt[0] < rows and 0 <= nxt[1] < cols):
                    continue
                end = position(nxt)
                if dr and dc:
                    # Both sides of a diagonal must be traversable: no corner cutting.
                    sides = ((row + dr, col), (row, col + dc))
                    if any(not manifest.segment_is_walkable(position(node), position(side), fox_radius_m)
                           for side in sides):
                        continue
                if manifest.segment_is_walkable(position(node), end, fox_radius_m):
                    yield nxt, math.hypot(dr, dc) * spacing

    goal_positions = {node: position(node) for node in goals}
    frontier: list[tuple[float, float, tuple[int, int]]] = []
    costs: dict[tuple[int, int], float] = {}
    previous: dict[tuple[int, int], tuple[int, int] | None] = {}
    for node in starts:
        cost = math.hypot(position(node).x - start.x, position(node).y - start.y)
        costs[node] = cost
        previous[node] = None
        heuristic = min(math.hypot(position(node).x - p.x, position(node).y - p.y) for p in goal_positions.values())
        heapq.heappush(frontier, (cost + heuristic, cost, node))

    while frontier:
        _, cost, node = heapq.heappop(frontier)
        if cost != costs.get(node):
            continue
        if node in goals:
            nodes = []
            cursor: tuple[int, int] | None = node
            while cursor is not None:
                nodes.append(cursor)
                cursor = previous[cursor]
            nodes.reverse()
            route = [start, *(position(item) for item in nodes), goal]
            compact = [route[0]]
            compact.extend(point for point in route[1:] if point != compact[-1])
            return compact
        for nxt, edge_cost in neighbors(node):
            new_cost = cost + edge_cost
            if new_cost >= costs.get(nxt, math.inf):
                continue
            costs[nxt] = new_cost
            previous[nxt] = node
            heuristic = min(
                math.hypot(position(nxt).x - p.x, position(nxt).y - p.y)
                for p in goal_positions.values()
            )
            heapq.heappush(frontier, (new_cost + heuristic, new_cost, nxt))
    return None
