"""Clareira experimental, percepção filtrada e executor transacional de ações."""

from collections.abc import Mapping, Sequence
from copy import deepcopy
import math
from math import hypot
from typing import Any
from uuid import UUID, uuid4

from pydantic import ValidationError

from app.perception.sensor import (
    SensorConfig,
    bearing_from,
    distance_between,
    distance_to_segment,
    relative_bearing,
)
from app.schemas.contracts import (
    ACTION_REQUEST_ADAPTER,
    Action,
    ActionErrorCode,
    ActionAvailability,
    ActionExecutionResult,
    ActionRequest,
    ActionStatus,
    ApproachActionRequest,
    Discovery,
    DiscoveredProperty,
    EnvironmentEvent,
    InspectActionRequest,
    ObjectReference,
    ObserveActionRequest,
    PerceivedObject,
    PerceptibleWorldState,
    WaitActionRequest,
    DrinkActionRequest,
    EatActionRequest,
    RestActionRequest,
    WorldPosition,
)
from app.simulation.biology import (
    BiologyConfig, BiologyState, apply_action_effect, biological_perception, initial_state,
)
from app.simulation.models import (
    InternalWorldSnapshot,
    PropertyReveal,
    RealWorldObject,
    WorldBounds,
)
from app.simulation.world3d import World3DManifest

FOX_ID = "fox-01"
SUPPORTED_ACTIONS = frozenset({"observe", "inspect", "approach", "wait", "drink", "eat", "rest"})
_ERROR_MESSAGES = {
    ActionErrorCode.ACTION_NOT_AVAILABLE: "A ação não está disponível neste estado.",
    ActionErrorCode.UNKNOWN_ACTION: "Ação desconhecida.",
    ActionErrorCode.INVALID_PARAMETERS: "Parâmetros inválidos para a ação.",
    ActionErrorCode.OBJECT_NOT_FOUND: "O objeto referenciado não existe.",
    ActionErrorCode.NOT_VISIBLE: "O alvo não está no campo perceptivo atual.",
    ActionErrorCode.OUT_OF_REACH: "O alvo está além do alcance de interação.",
    ActionErrorCode.ACTION_NOT_PERMITTED: "A ação não é permitida para esse alvo.",
    ActionErrorCode.BLOCKED: "O caminho está bloqueado.",
    ActionErrorCode.OUT_OF_BOUNDS: "A posição está fora dos limites do mundo.",
}


class SimulationWorld:
    """Mundo real privado, com saídas do agente limitadas aos modelos perceptíveis."""

    def __init__(
        self,
        objects: Sequence[RealWorldObject],
        *,
        sensor: SensorConfig | None = None,
        bounds: WorldBounds | None = None,
        biology: BiologyConfig | None = None,
        environment_id: str = "custom-world-v1",
        navigation_step_m: float | None = None,
        spatial_manifest: World3DManifest | None = None,
    ) -> None:
        copied_objects = [obj.model_copy(deep=True) for obj in objects]
        ids = [obj.object_id for obj in copied_objects]
        if len(ids) != len(set(ids)):
            raise ValueError("World object identifiers must be unique.")
        if FOX_ID not in ids:
            raise ValueError(f"World must contain the fox object '{FOX_ID}'.")
        self._objects = {obj.object_id: obj for obj in copied_objects}
        self._sensor = sensor or SensorConfig()
        self._bounds = bounds or WorldBounds()
        if not environment_id or len(environment_id) > 128:
            raise ValueError("environment_id must contain 1 to 128 characters")
        if navigation_step_m is None:
            navigation_step_m = min(3.0, self._sensor.max_distance_m)
        if not 0 < navigation_step_m <= self._sensor.max_distance_m:
            raise ValueError("navigation_step_m must be positive and no greater than sensor range")
        self.environment_id = environment_id
        self.navigation_step_m = navigation_step_m
        if spatial_manifest is not None and spatial_manifest.environment_id != environment_id:
            raise ValueError("3D manifest and SimulationWorld environment ids must match")
        self._spatial_manifest = spatial_manifest
        if any(not self._bounds.contains(obj.position) for obj in copied_objects):
            raise ValueError("Every initial object position must be inside world bounds.")
        self._tick = 0
        self._instance_id = uuid4().hex
        self._discoveries: list[Discovery] = []
        self._events: list[EnvironmentEvent] = []
        self._biology_config = biology
        self._biology: BiologyState | None = initial_state(biology) if biology is not None else None

    @property
    def tick(self) -> int:
        return self._tick

    @property
    def discovery_log(self) -> tuple[Discovery, ...]:
        """Registro da sessão, acessível ao runtime; não é enviado por percepção global."""
        return tuple(item.model_copy(deep=True) for item in self._discoveries)

    @property
    def event_log(self) -> tuple[EnvironmentEvent, ...]:
        return tuple(item.model_copy(deep=True) for item in self._events)

    def perceive(self) -> PerceptibleWorldState:
        """Retorna apenas objetos visíveis, aparência e fatos já descobertos."""
        fox = self._objects[FOX_ID]
        visible = [
            obj
            for obj in self._objects.values()
            if obj.object_id != FOX_ID and self._is_visible(obj.position, obj.object_id)
        ]
        visible.sort(key=lambda obj: (distance_between(fox.position, obj.position), obj.object_id))
        visible_ids = {obj.object_id for obj in visible}
        discoveries_by_object: dict[str, list[DiscoveredProperty]] = {}
        for discovery in self._discoveries:
            object_id = discovery.object_ref.object_id
            if object_id in visible_ids:
                discoveries_by_object.setdefault(object_id, []).append(
                    discovery.property.model_copy(deep=True)
                )

        perceived: list[PerceivedObject] = []
        for obj in visible:
            bearing = bearing_from(fox.position, obj.position)
            perceived.append(
                PerceivedObject(
                    object_ref=ObjectReference(object_id=obj.object_id),
                    distance_m=distance_between(fox.position, obj.position),
                    bearing_degrees=relative_bearing(fox.heading_degrees, bearing),
                    appearance=obj.appearance,
                    apparent_properties=deepcopy(obj.apparent_properties),
                    apparent_state=deepcopy(obj.apparent_state),
                    discovered_properties=discoveries_by_object.get(obj.object_id, []),
                )
            )

        return PerceptibleWorldState(
            tick=self._tick,
            environment_id=self.environment_id,
            fox_position=fox.position.model_copy(deep=True),
            fox_heading_degrees=fox.heading_degrees,
            visible_objects=perceived,
            biology=({**self._biology.model_dump(mode="json"),
                      "levels": biological_perception(self._biology, self._biology_config).model_dump(mode="json"),
                      "incapacitated": self._biology.incapacitated}
                     if self._biology is not None else None),
            resources=[{"object_id": item.object_ref.object_id,
                        "type": self._objects[item.object_ref.object_id].physical_properties["resource_type"],
                        "position": self._objects[item.object_ref.object_id].position.model_dump(mode="json"),
                        "available": self._objects[item.object_ref.object_id].state.get("quantity", 0) > 0,
                        "quantity": self._objects[item.object_ref.object_id].state.get("quantity", 0),
                        "unit_size": self._objects[item.object_ref.object_id].physical_properties.get("unit_size", 1.0),
                        "interaction_reach_m": self._sensor.interaction_reach_m}
                       for item in perceived
                       if "resource_type" in self._objects[item.object_ref.object_id].physical_properties],
        )

    def available_actions(self) -> list[ActionAvailability]:
        """Return read-only candidates derived from current perception and executor rules.

        Only visible object references are emitted. Hidden object identities/properties and
        obstacle identities are never included in the result.
        """
        state = self.perceive()
        fox = self._objects[FOX_ID]
        can_exert = (self._biology is None or
                     (not self._biology.incapacitated and self._biology.energy > 0))
        physically_alive = self._biology is None or not self._biology.incapacitated
        options = [
            self._action_availability(
                "observe", None, available="observe" in fox.allowed_actions and can_exert,
                preconditions=["the fox must permit observation"],
                reason_code=(None if "observe" in fox.allowed_actions and can_exert
                             else ActionErrorCode.ACTION_NOT_AVAILABLE if not can_exert
                             else ActionErrorCode.ACTION_NOT_PERMITTED),
            ),
            self._action_availability(
                "wait", None, available="wait" in fox.allowed_actions and physically_alive,
                preconditions=["ticks must be an integer from 1 to 100"],
                reason_code=(None if "wait" in fox.allowed_actions and physically_alive
                             else ActionErrorCode.ACTION_NOT_AVAILABLE if not physically_alive
                             else ActionErrorCode.ACTION_NOT_PERMITTED),
            ),
        ]
        for perceived in state.visible_objects:
            object_id = perceived.object_ref.object_id
            target = ObjectReference(object_id=object_id)
            obj = self._objects[object_id]

            observe_allowed = ("observe" in fox.allowed_actions and "observe" in obj.allowed_actions
                               and can_exert)
            options.append(self._action_availability(
                "observe", target, available=observe_allowed,
                distance_m=perceived.distance_m,
                preconditions=["target must remain visible", "target must permit observation"],
                reason_code=None if observe_allowed else ActionErrorCode.ACTION_NOT_PERMITTED,
            ))

            inspect_reason = None
            if not can_exert:
                inspect_reason = ActionErrorCode.ACTION_NOT_AVAILABLE
            elif "inspect" not in fox.allowed_actions or "inspect" not in obj.allowed_actions:
                inspect_reason = ActionErrorCode.ACTION_NOT_PERMITTED
            elif perceived.distance_m > self._sensor.interaction_reach_m:
                inspect_reason = ActionErrorCode.OUT_OF_REACH
            options.append(self._action_availability(
                "inspect", target, available=inspect_reason is None,
                distance_m=perceived.distance_m,
                required_reach_m=self._sensor.interaction_reach_m,
                preconditions=[
                    "target must remain visible", "target must permit inspection",
                    f"distance must be at most {self._sensor.interaction_reach_m:g} m",
                ],
                reason_code=inspect_reason,
            ))

            approach_reason = None
            destination = self._approach_destination(obj)
            if not can_exert:
                approach_reason = ActionErrorCode.ACTION_NOT_AVAILABLE
            elif "approach" not in fox.allowed_actions or "approach" not in obj.allowed_actions:
                approach_reason = ActionErrorCode.ACTION_NOT_PERMITTED
            elif not self._bounds.contains(destination):
                approach_reason = ActionErrorCode.OUT_OF_BOUNDS
            elif not self._path_is_clear(fox.position, destination, obj):
                approach_reason = ActionErrorCode.BLOCKED
            options.append(self._action_availability(
                "approach", target, available=approach_reason is None,
                distance_m=perceived.distance_m,
                preconditions=[
                    "target must remain visible", "target must permit approach",
                    "approach destination must be in bounds", "path must be clear",
                ],
                reason_code=approach_reason,
            ))
            resource_type = obj.physical_properties.get("resource_type")
            if self._biology is not None and resource_type in {"water", "food"}:
                kind = "drink" if resource_type == "water" else "eat"
                permitted = (kind in fox.allowed_actions and kind in obj.allowed_actions
                             and physically_alive)
                in_reach = perceived.distance_m <= self._sensor.interaction_reach_m
                stocked = float(obj.state.get("quantity", 0)) > 0
                reason = (None if permitted and in_reach and stocked else
                          ActionErrorCode.ACTION_NOT_PERMITTED if not permitted else
                          ActionErrorCode.OUT_OF_REACH if not in_reach else
                          ActionErrorCode.ACTION_NOT_AVAILABLE)
                options.append(self._action_availability(
                    kind, target, available=reason is None,
                    distance_m=perceived.distance_m,
                    required_reach_m=self._sensor.interaction_reach_m,
                    preconditions=["resource must be visible, stocked, and within reach"],
                    reason_code=reason,
                ))
        if self._biology is not None:
            can_rest = self._biology.energy < 100 and not self._biology.incapacitated
            options.append(self._action_availability(
                "rest", None, available=can_rest,
                preconditions=["fox must be able to rest"],
                reason_code=None if can_rest else ActionErrorCode.ACTION_NOT_AVAILABLE,
            ))
        return options

    def exploration_waypoints(self) -> list[WorldPosition]:
        """Offer bounded, collision-checked steps without revealing hidden contents."""
        fox = self._objects[FOX_ID]
        positions: list[WorldPosition] = []
        for degrees_ in range(-180, 180, 45):
            angle = math.radians(fox.heading_degrees + degrees_)
            point = WorldPosition(
                x=fox.position.x + self.navigation_step_m * math.cos(angle),
                y=fox.position.y + self.navigation_step_m * math.sin(angle),
            )
            if (self._bounds.contains(point) and self._is_visible(point, None)
                    and self._path_is_clear(fox.position, point, None)):
                positions.append(point)
        return positions

    @staticmethod
    def _action_availability(
        kind: str,
        target: ObjectReference | None,
        *,
        available: bool,
        preconditions: list[str],
        distance_m: float | None = None,
        required_reach_m: float | None = None,
        reason_code: ActionErrorCode | None = None,
    ) -> ActionAvailability:
        return ActionAvailability(
            kind=kind,
            target=target,
            available=available,
            distance_m=distance_m,
            required_reach_m=required_reach_m,
            preconditions=preconditions,
            reason_code=reason_code,
            reason=_ERROR_MESSAGES.get(reason_code) if reason_code is not None else None,
        )

    def execute(
        self, raw_action: ActionRequest | Action | Mapping[str, Any], *,
        known_destinations: Mapping[str, WorldPosition] | None = None,
    ) -> ActionExecutionResult:
        """Valida por completo antes de alterar tick, pose, estado, eventos ou descobertas."""
        payload = self._action_payload(raw_action)
        action_id = self._action_id(payload)
        kind = payload.get("kind")
        if not isinstance(kind, str) or kind not in SUPPORTED_ACTIONS:
            return self._reject(action_id, ActionErrorCode.UNKNOWN_ACTION)
        try:
            action = ACTION_REQUEST_ADAPTER.validate_python(payload)
        except ValidationError:
            return self._reject(action_id, ActionErrorCode.INVALID_PARAMETERS)

        fox = self._objects[FOX_ID]
        if action.kind not in fox.allowed_actions:
            return self._reject(action.id, ActionErrorCode.ACTION_NOT_PERMITTED)
        if self._biology is not None and self._biology.incapacitated:
            return self._reject(action.id, ActionErrorCode.ACTION_NOT_AVAILABLE)
        if (self._biology is not None and self._biology.energy <= 0
                and action.kind in {"approach", "inspect", "observe"}):
            return self._reject(action.id, ActionErrorCode.ACTION_NOT_AVAILABLE)
        before_tick = self._tick
        before_position = self._objects[FOX_ID].position.model_copy(deep=True)
        if isinstance(action, ObserveActionRequest):
            result = self._observe(action)
        elif isinstance(action, InspectActionRequest):
            result = self._inspect(action)
        elif isinstance(action, ApproachActionRequest):
            result = self._approach(action, known_destinations or {})
        elif isinstance(action, WaitActionRequest):
            result = self._wait(action)
        elif isinstance(action, (DrinkActionRequest, EatActionRequest)):
            result = self._consume(action)
        elif isinstance(action, RestActionRequest):
            result = self._rest(action)
        else:
            return self._reject(action.id, ActionErrorCode.UNKNOWN_ACTION)
        if self._biology is not None and result.status == ActionStatus.SUCCEEDED:
            distance = distance_between(before_position, self._objects[FOX_ID].position)
            elapsed = self._tick - before_tick
            units = float(result.events[0].data.get("units_consumed", 0)) if result.events else 0.0
            if action.kind == "rest":
                units = float(action.parameters.ticks)
            transition = apply_action_effect(
                self._biology, action.kind, self._biology_config, distance_m=distance,
                consumed_units=units, elapsed_ticks=elapsed,
            )
            self._biology = transition.state_after
            result.biological_transition = transition.model_dump(mode="json")
            bio_event = self._record_event("biology.changed", None, {
                "state": self._biology.model_dump(mode="json"),
                "delta": transition.delta,
                "action": action.kind,
                "resource_units_consumed": transition.resource_units_consumed,
            })
            result.events.append(bio_event)
            result.state = self.perceive()
        return result

    def internal_snapshot(self) -> InternalWorldSnapshot:
        """Snapshot completo exclusivo para testes/depuração; nunca usado como percepção."""
        return InternalWorldSnapshot(
            tick=self._tick,
            objects=[obj.model_copy(deep=True) for obj in self._objects.values()],
            discoveries=[item.model_copy(deep=True) for item in self._discoveries],
            events=[item.model_copy(deep=True) for item in self._events],
        )

    def _observe(self, action: ObserveActionRequest) -> ActionExecutionResult:
        target = action.parameters.target
        if target is not None:
            obj, perceived, error = self._resolve_visible_target(target, "observe")
            if error is not None:
                return self._reject(action.id, error)
            assert obj is not None and perceived is not None
            object_ref = ObjectReference(object_id=obj.object_id)
        else:
            object_ref = None

        self._tick += 1
        event = self._record_event("observation", object_ref, {})
        return ActionExecutionResult(
            action_id=action.id,
            status=ActionStatus.SUCCEEDED,
            state=self.perceive(),
            events=[event],
        )

    def _inspect(self, action: InspectActionRequest) -> ActionExecutionResult:
        obj, _, error = self._resolve_visible_target(action.parameters.target, "inspect")
        if error is not None:
            return self._reject(action.id, error)
        assert obj is not None
        distance = distance_between(self._objects[FOX_ID].position, obj.position)
        if distance > self._sensor.interaction_reach_m:
            return self._reject(action.id, ActionErrorCode.OUT_OF_REACH)

        stage_index = obj.inspection_level
        stage = obj.inspection_stages[stage_index] if stage_index < len(obj.inspection_stages) else []
        next_tick = self._tick + 1
        new_discoveries = [
            Discovery(
                discovery_id=(
                    f"discovery-{self._instance_id}-{len(self._discoveries) + index + 1:04d}"
                ),
                object_ref=ObjectReference(object_id=obj.object_id),
                property=DiscoveredProperty(
                    property_key=fact.property_key,
                    value=fact.value,
                    description=fact.description,
                ),
                tick=next_tick,
            )
            for index, fact in enumerate(stage)
        ]
        obj.inspection_level += 1
        self._discoveries.extend(new_discoveries)
        self._tick = next_tick
        event = self._record_event(
            "inspection",
            ObjectReference(object_id=obj.object_id),
            {"properties_revealed": len(new_discoveries)},
        )
        return ActionExecutionResult(
            action_id=action.id,
            status=ActionStatus.SUCCEEDED,
            discoveries=new_discoveries,
            events=[event],
            state=self.perceive(),
        )

    def _approach(
        self, action: ApproachActionRequest,
        known_destinations: Mapping[str, WorldPosition],
    ) -> ActionExecutionResult:
        parameters = action.parameters
        target_ref = parameters.target
        target_object: RealWorldObject | None = None
        if target_ref is not None:
            target_object, _, error = self._resolve_visible_target(target_ref, "approach")
            if error is not None:
                return self._reject(action.id, error)
            assert target_object is not None
            destination = self._approach_destination(target_object)
            event_ref = ObjectReference(object_id=target_object.object_id)
        else:
            assert parameters.position is not None
            destination = parameters.position
            if not self._bounds.contains(destination):
                return self._reject(action.id, ActionErrorCode.OUT_OF_BOUNDS)
            if parameters.memory_object_id is not None:
                remembered = known_destinations.get(parameters.memory_object_id)
                if remembered is None:
                    return self._reject(action.id, ActionErrorCode.NOT_VISIBLE)
                if not self._valid_memory_waypoint(self._objects[FOX_ID].position, destination, remembered):
                    return self._reject(action.id, ActionErrorCode.INVALID_PARAMETERS)
            elif not self._is_visible(destination, None):
                return self._reject(action.id, ActionErrorCode.NOT_VISIBLE)
            elif distance_between(self._objects[FOX_ID].position, destination) > self.navigation_step_m:
                return self._reject(action.id, ActionErrorCode.INVALID_PARAMETERS)
            event_ref = None

        if not self._bounds.contains(destination):
            return self._reject(action.id, ActionErrorCode.OUT_OF_BOUNDS)
        fox = self._objects[FOX_ID]
        if not self._path_is_clear(fox.position, destination, target_object):
            return self._reject(action.id, ActionErrorCode.BLOCKED)

        old_position = fox.position
        if destination != old_position:
            heading = bearing_from(old_position, destination)
            self._objects[FOX_ID] = fox.model_copy(
                update={
                    "position": destination.model_copy(deep=True),
                    "heading_degrees": heading,
                    "state": {**fox.state, "posture": "moving"},
                },
                deep=True,
            )
        self._tick += 1
        event = self._record_event(
            "approach",
            event_ref,
            {"from": old_position.model_dump(), "to": destination.model_dump(),
             "memory_object_id": action.parameters.memory_object_id,
             "arrived_at_remembered_place": (
                 action.parameters.memory_object_id is not None
                 and distance_between(destination,
                                      known_destinations[action.parameters.memory_object_id])
                 <= self._sensor.interaction_reach_m
             )},
        )
        return ActionExecutionResult(
            action_id=action.id,
            status=ActionStatus.SUCCEEDED,
            events=[event],
            state=self.perceive(),
        )

    def _valid_memory_waypoint(
        self, start: WorldPosition, waypoint: WorldPosition, remembered: WorldPosition
    ) -> bool:
        """Require a short, monotonic step toward an explicitly remembered coordinate."""
        step = distance_between(start, waypoint)
        before = distance_between(start, remembered)
        after = distance_between(waypoint, remembered)
        return (step > 0 and step <= self.navigation_step_m + 1e-6
                and after + 1e-6 < before
                and after <= before - step * 0.5 + 1e-6)
    def _wait(self, action: WaitActionRequest) -> ActionExecutionResult:
        ticks = action.parameters.ticks
        self._tick += ticks
        event = self._record_event("wait", None, {"ticks": ticks})
        return ActionExecutionResult(
            action_id=action.id,
            status=ActionStatus.SUCCEEDED,
            events=[event],
            state=self.perceive(),
        )

    def _consume(self, action: DrinkActionRequest | EatActionRequest) -> ActionExecutionResult:
        kind = action.kind
        obj, perceived, error = self._resolve_visible_target(action.parameters.target, kind)
        if error is not None:
            return self._reject(action.id, error)
        assert obj is not None and perceived is not None
        required_type = "water" if kind == "drink" else "food"
        if obj.physical_properties.get("resource_type") != required_type:
            return self._reject(action.id, ActionErrorCode.ACTION_NOT_PERMITTED)
        if perceived.distance_m > self._sensor.interaction_reach_m:
            return self._reject(action.id, ActionErrorCode.OUT_OF_REACH)
        remaining = float(obj.state.get("quantity", 0))
        if remaining <= 0:
            return self._reject(action.id, ActionErrorCode.ACTION_NOT_AVAILABLE)
        units = min((self._biology_config or BiologyConfig()).resource_units_per_action, remaining)
        obj.state["quantity"] = max(0.0, remaining - units)
        self._tick += 1
        event = self._record_event("resource.consumed", ObjectReference(object_id=obj.object_id),
                                   {"resource_type": required_type, "units_consumed": units,
                                    "remaining": obj.state["quantity"]})
        return ActionExecutionResult(action_id=action.id, status=ActionStatus.SUCCEEDED,
                                      events=[event], state=self.perceive())

    def _rest(self, action: RestActionRequest) -> ActionExecutionResult:
        if self._biology is None or self._biology.incapacitated:
            return self._reject(action.id, ActionErrorCode.ACTION_NOT_AVAILABLE)
        ticks = action.parameters.ticks
        self._tick += ticks
        event = self._record_event("rest", None, {"ticks": ticks})
        return ActionExecutionResult(action_id=action.id, status=ActionStatus.SUCCEEDED,
                                      events=[event], state=self.perceive())

    def _resolve_visible_target(
        self, target: ObjectReference, action_kind: str
    ) -> tuple[RealWorldObject | None, PerceivedObject | None, ActionErrorCode | None]:
        obj = self._objects.get(target.object_id)
        if obj is None or obj.object_id == FOX_ID:
            return None, None, ActionErrorCode.OBJECT_NOT_FOUND
        perceived = next(
            (
                item
                for item in self.perceive().visible_objects
                if item.object_ref.object_id == target.object_id
            ),
            None,
        )
        if perceived is None:
            return None, None, ActionErrorCode.NOT_VISIBLE
        if action_kind not in obj.allowed_actions:
            return None, None, ActionErrorCode.ACTION_NOT_PERMITTED
        return obj, perceived, None

    def _approach_destination(self, target: RealWorldObject) -> WorldPosition:
        fox = self._objects[FOX_ID]
        dx = fox.position.x - target.position.x
        dy = fox.position.y - target.position.y
        distance = hypot(dx, dy)
        stop_distance = (
            target.collision_radius_m + self._sensor.fox_collision_radius_m + 0.2
        )
        if distance <= stop_distance or distance == 0:
            return fox.position.model_copy(deep=True)
        scale = stop_distance / distance
        desired = WorldPosition(x=target.position.x + dx * scale,
                                y=target.position.y + dy * scale)
        travel = distance_between(fox.position, desired)
        if travel <= self.navigation_step_m:
            return desired
        fraction = self.navigation_step_m / travel
        return WorldPosition(
            x=fox.position.x + (desired.x - fox.position.x) * fraction,
            y=fox.position.y + (desired.y - fox.position.y) * fraction,
        )

    def _is_visible(self, position: WorldPosition, target_id: str | None) -> bool:
        fox = self._objects[FOX_ID]
        distance = distance_between(fox.position, position)
        if distance > self._sensor.max_distance_m:
            return False
        bearing = bearing_from(fox.position, position)
        offset = relative_bearing(fox.heading_degrees, bearing)
        if abs(offset) > self._sensor.fov_degrees / 2:
            return False
        for obstacle in self._objects.values():
            if (
                obstacle.object_id in {FOX_ID, target_id}
                or not obstacle.blocks_vision
            ):
                continue
            obstacle_distance, projection = distance_to_segment(
                obstacle.position, fox.position, position
            )
            if 0 < projection < 1 and obstacle_distance <= obstacle.collision_radius_m:
                return False
        if self._spatial_manifest is not None:
            target_position = (
                self._objects[target_id].position
                if target_id is not None and target_id in self._objects
                else position
            )
            if not self._spatial_manifest.terrain_line_is_clear(fox.position, target_position):
                return False
        return True

    def _path_is_clear(
        self,
        start: WorldPosition,
        end: WorldPosition,
        target: RealWorldObject | None,
    ) -> bool:
        if self._spatial_manifest is not None and not self._spatial_manifest.segment_is_walkable(
            start, end, self._sensor.fox_collision_radius_m
        ):
            return False
        for obstacle in self._objects.values():
            if (
                obstacle.object_id == FOX_ID
                or (target is not None and obstacle.object_id == target.object_id)
                or not obstacle.blocks_movement
            ):
                continue
            gap, projection = distance_to_segment(obstacle.position, start, end)
            if (
                0 <= projection <= 1
                and gap
                < obstacle.collision_radius_m + self._sensor.fox_collision_radius_m
            ):
                return False
        return True

    def _record_event(
        self,
        kind: str,
        object_ref: ObjectReference | None,
        data: dict[str, Any],
    ) -> EnvironmentEvent:
        event = EnvironmentEvent(
            event_id=f"event-{self._instance_id}-{len(self._events) + 1:04d}",
            tick=self._tick,
            kind=kind,
            object_ref=object_ref,
            data=data,
        )
        self._events.append(event)
        return event

    @staticmethod
    def _action_payload(raw_action: ActionRequest | Action | Mapping[str, Any]) -> dict[str, Any]:
        if isinstance(raw_action, Action):
            return raw_action.model_dump(mode="python")
        if isinstance(raw_action, Mapping):
            return dict(raw_action)
        return {}

    @staticmethod
    def _action_id(payload: Mapping[str, Any]) -> UUID:
        value = payload.get("id")
        try:
            return UUID(str(value)) if value is not None else uuid4()
        except (ValueError, TypeError, AttributeError):
            return uuid4()

    @staticmethod
    def _reject(action_id: UUID, code: ActionErrorCode) -> ActionExecutionResult:
        return ActionExecutionResult(
            action_id=action_id,
            status=ActionStatus.REJECTED,
            error_code=code,
            error=_ERROR_MESSAGES[code],
        )


def create_experimental_clearing(
    *,
    sensor: SensorConfig | None = None,
    fox_position: WorldPosition | None = None,
    fox_heading_degrees: float = 0,
    object_positions: Mapping[str, WorldPosition] | None = None,
    environment_id: str = "clearing-v1",
) -> SimulationWorld:
    """Cria uma clareira fixa; overrides de posição facilitam cenários determinísticos."""
    fox_position = fox_position or WorldPosition(x=0, y=0)
    positions = {
        "stone-01": WorldPosition(x=3, y=0),
        "tree-01": WorldPosition(x=5, y=2.5),
        "bush-01": WorldPosition(x=2, y=-3),
        "structure-01": WorldPosition(x=-4, y=0),
    }
    if object_positions:
        for object_id, position in object_positions.items():
            if object_id not in positions:
                raise ValueError(f"Unknown clearing object id: {object_id}")
            positions[object_id] = position.model_copy(deep=True)

    common_actions = frozenset({"observe", "inspect", "approach"})
    objects = [
        RealWorldObject(
            object_id=FOX_ID,
            true_name="raposa",
            position=fox_position.model_copy(deep=True),
            heading_degrees=fox_heading_degrees,
            appearance="Pelagem alaranjada e corpo quadrúpede.",
            apparent_properties={"mobility": "móvel"},
            apparent_state={"posture": "em pé"},
            physical_properties={"collision_radius_m": 0.35, "mobile": True},
            hidden_properties={"species": "raposa-vermelha"},
            allowed_actions=frozenset({"observe", "inspect", "approach", "wait"}),
            state={"posture": "standing"},
            collision_radius_m=0.35,
        ),
        RealWorldObject(
            object_id="stone-01",
            true_name="pedra",
            position=positions["stone-01"],
            appearance="Objeto cinza, irregular e baixo.",
            apparent_properties={"cor": "cinza", "forma": "irregular", "altura": "baixa"},
            apparent_state={"motion": "parado"},
            physical_properties={"solid": True, "hardness": 8, "passable": False},
            hidden_properties={"composition": "basalto", "mass": "8 kg"},
            allowed_actions=common_actions,
            state={"stable": True},
            collision_radius_m=0.4,
            blocks_movement=True,
            inspection_stages=[
                [PropertyReveal(property_key="composition", value="basalto", description="A pedra é composta de basalto.")],
                [PropertyReveal(property_key="mass", value="8 kg", description="A pedra é pesada para o seu tamanho.")],
            ],
        ),
        RealWorldObject(
            object_id="tree-01",
            true_name="árvore",
            position=positions["tree-01"],
            appearance="Forma alta com tronco marrom e copa verde.",
            apparent_properties={"tronco": "marrom", "copa": "verde", "forma": "vertical"},
            apparent_state={"motion": "parada"},
            physical_properties={"solid": True, "height_m": 6.0, "passable": False},
            hidden_properties={"species": "pinheiro", "age": "aproximadamente 20 anos"},
            allowed_actions=common_actions,
            state={"alive": True},
            collision_radius_m=0.65,
            blocks_movement=True,
            blocks_vision=True,
            inspection_stages=[
                [PropertyReveal(property_key="bark_texture", value="áspera", description="A casca do tronco é áspera ao toque.")],
                [PropertyReveal(property_key="species", value="pinheiro", description="O formato das folhas é compatível com um pinheiro.")],
            ],
        ),
        RealWorldObject(
            object_id="bush-01",
            true_name="moita",
            position=positions["bush-01"],
            appearance="Volume verde e denso próximo ao solo.",
            apparent_properties={"cor": "verde", "densidade": "densa", "altura": "baixa"},
            apparent_state={"motion": "parada"},
            physical_properties={"solid": False, "dense": True, "passable": False},
            hidden_properties={"berries": "há frutos escuros", "shelter": "abrigo de pequeno animal"},
            allowed_actions=common_actions,
            state={"rustling": False},
            collision_radius_m=0.55,
            blocks_movement=True,
            blocks_vision=True,
            inspection_stages=[
                [PropertyReveal(property_key="interior", value="oculto", description="A folhagem impede ver o interior da moita.")],
                [PropertyReveal(property_key="ground", value="pequenas pegadas", description="Há pequenas pegadas no solo junto à moita.")],
            ],
        ),
        RealWorldObject(
            object_id="structure-01",
            true_name="construção com porta",
            position=positions["structure-01"],
            appearance="Volume retangular marrom com uma abertura escura.",
            apparent_properties={"cor": "marrom", "forma": "retangular", "abertura": "escura"},
            apparent_state={"opening": "escura"},
            physical_properties={"solid": True, "height_m": 2.5, "passable": False},
            hidden_properties={"material": "madeira", "has_door": "sim", "door_state": "fechada"},
            allowed_actions=common_actions,
            state={"door_open": False},
            collision_radius_m=0.9,
            blocks_movement=True,
            blocks_vision=True,
            inspection_stages=[
                [PropertyReveal(property_key="material", value="madeira", description="A estrutura parece ser feita de madeira.")],
                [PropertyReveal(property_key="door", value="móvel e fechada", description="A abertura contém uma porta móvel fechada.")],
            ],
        ),
    ]
    return SimulationWorld(objects, sensor=sensor, environment_id=environment_id)


def create_biological_clearing(
    *, sensor: SensorConfig | None = None, biology: BiologyConfig | None = None,
    environment_id: str = "biological-clearing-v1",
) -> SimulationWorld:
    """Biological demonstration scenario; historical experimental clearing stays unchanged."""
    historical = create_experimental_clearing(sensor=sensor)
    objects = list(historical.internal_snapshot().objects)
    fox = objects[0]
    fox.allowed_actions = frozenset({*fox.allowed_actions, "drink", "eat", "rest"})
    objects.extend([
        RealWorldObject(
            object_id="water-01", true_name="água limpa",
            position=WorldPosition(x=1.5, y=0.5),
            appearance="Pequena fonte de água limpa.",
            apparent_properties={"kind": "água"},
            apparent_state={"availability": "disponível"},
            physical_properties={"resource_type": "water", "unit_size": 1.0},
            hidden_properties={"potability": "segura"},
            allowed_actions=frozenset({"observe", "inspect", "approach", "drink"}), state={"quantity": 4.0},
            collision_radius_m=0.25,
        ),
        RealWorldObject(
            object_id="food-01", true_name="frutos silvestres apropriados",
            position=WorldPosition(x=2.0, y=-0.2),
            appearance="Pequena porção de frutos silvestres comestíveis.",
            apparent_properties={"kind": "frutos"},
            apparent_state={"availability": "disponível"},
            physical_properties={"resource_type": "food", "unit_size": 1.0},
            hidden_properties={"safety": "comestível para raposa"},
            allowed_actions=frozenset({"observe", "inspect", "approach", "eat"}), state={"quantity": 4.0},
            collision_radius_m=0.25,
        ),
    ])
    return SimulationWorld(
        objects, sensor=sensor, biology=biology or BiologyConfig(),
        environment_id=environment_id,
    )


def create_world_from_3d_manifest(
    manifest: World3DManifest,
    *,
    spawn_index: int = 0,
    sensor: SensorConfig | None = None,
    biology: BiologyConfig | None = None,
) -> SimulationWorld:
    """Load an exported authoring scene while keeping movement authoritative here."""
    if not manifest.fox_spawn_markers:
        raise ValueError("3D scenario must export at least one fox spawn marker")
    if spawn_index < 0 or spawn_index >= len(manifest.fox_spawn_markers):
        raise ValueError("spawn_index does not identify an exported fox spawn marker")
    spawn = manifest.fox_spawn_markers[spawn_index]
    fox_position = manifest.python_position(spawn)
    spawn_height = manifest.height_at(fox_position.x, fox_position.y)
    if spawn_height is None:
        raise ValueError("selected fox spawn marker has no exported terrain height")
    if abs(spawn.y - spawn_height) > manifest.max_step_height_m + 1e-6:
        raise ValueError("fox spawn marker elevation does not match exported terrain")
    if not manifest.contains_walkable(fox_position.x, fox_position.y):
        raise ValueError("selected fox spawn marker is outside walkable terrain")
    fox = RealWorldObject(
        object_id=FOX_ID, true_name="raposa",
        position=fox_position, appearance="Raposa de pelagem alaranjada.",
        apparent_properties={"mobilidade": "móvel"}, apparent_state={"posture": "standing"},
        physical_properties={"collision_radius_m": 0.35, "mobile": True},
        hidden_properties={},
        allowed_actions=frozenset({*SUPPORTED_ACTIONS}), state={"posture": "standing"},
        collision_radius_m=0.35, heading_degrees=0,
    )
    objects = [fox, *manifest.real_objects()]
    bounds = WorldBounds(
        min_x=manifest.bounds["min_x"], max_x=manifest.bounds["max_x"],
        min_y=manifest.bounds["min_z"], max_y=manifest.bounds["max_z"],
    )
    return SimulationWorld(
        objects, sensor=sensor, bounds=bounds, biology=biology,
        environment_id=manifest.environment_id, spatial_manifest=manifest,
    )
