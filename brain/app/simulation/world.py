"""Clareira experimental, percepção filtrada e executor transacional de ações."""

from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import asdict, replace
import hashlib
import json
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
from app.simulation.biology_v2 import (
    BiologyActionV2, BiologyConfigV2, BiologyStateV2, apply_action_v2,
)
from app.simulation.continuous_life import (
    ContinuousLifeConfig, ContinuousLifeState, LifeStatus, transition as transition_continuous_life,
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
        biology_v2: BiologyConfigV2 | None = None,
        continuous_life: bool = False,
        continuous_life_config: ContinuousLifeConfig | None = None,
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
        self._initial_fox_position = self._objects[FOX_ID].position.model_copy(deep=True)
        self._initial_fox_heading = self._objects[FOX_ID].heading_degrees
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
        if biology is not None and biology_v2 is not None:
            raise ValueError("biology v1 and biology_v2 cannot be configured together")
        if any(not self._bounds.contains(obj.position) for obj in copied_objects):
            raise ValueError("Every initial object position must be inside world bounds.")
        self._tick = 0
        self._event_sequence = 0
        self._instance_id = uuid4().hex
        self._discoveries: list[Discovery] = []
        self._events: list[EnvironmentEvent] = []
        self._biology_config = biology
        self._biology: BiologyState | None = initial_state(biology) if biology is not None else None
        self._biology_v2_config = biology_v2
        self._biology_v2: BiologyStateV2 | None = BiologyStateV2() if biology_v2 is not None else None
        if continuous_life and biology_v2 is None:
            raise ValueError("continuous life requires physiology v2")
        if continuous_life and continuous_life_config is not None and not isinstance(
            continuous_life_config, ContinuousLifeConfig
        ):
            raise ValueError("continuous_life_config must use the versioned continuous-life contract")
        if not continuous_life and continuous_life_config is not None:
            raise ValueError("continuous_life_config requires continuous_life=True")
        threshold = biology_v2.critical_threshold if biology_v2 is not None else 90.0
        self._continuous_life_config = (
            continuous_life_config or ContinuousLifeConfig(
                critical_need_threshold=threshold,
                stabilized_need_max=min(89.0, threshold - 1.0),
            ) if continuous_life else None
        )
        self._continuous_life: ContinuousLifeState | None = (
            ContinuousLifeState() if continuous_life else None
        )

    @property
    def tick(self) -> int:
        return self._tick

    @property
    def physiology_contract_version(self) -> int | None:
        if self._biology_v2 is not None:
            return 3 if self._continuous_life is not None else 2
        return 1 if self._biology is not None else None

    @property
    def life_status(self) -> LifeStatus | None:
        return self._continuous_life.status if self._continuous_life is not None else None

    @property
    def fox_posture(self) -> str:
        return str(self._objects[FOX_ID].state.get("posture", "standing"))

    @property
    def incapacitated(self) -> bool:
        if self._biology is not None:
            return self._biology.incapacitated
        if self._continuous_life is not None:
            return self._continuous_life.status in {LifeStatus.COLLAPSED, LifeStatus.RECOVERING}
        return self._biology_v2.health <= 0 if self._biology_v2 is not None else False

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
        visible.sort(key=lambda obj: (distance_between(fox.position, obj.interaction_position or obj.position), obj.object_id))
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
            interaction_position = obj.interaction_position or obj.position
            bearing = bearing_from(fox.position, interaction_position)
            perceived.append(
                PerceivedObject(
                    object_ref=ObjectReference(object_id=obj.object_id),
                    distance_m=distance_between(fox.position, interaction_position),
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
                     if self._biology is not None else
                     ({**asdict(self._biology_v2), "version": 2,
                       "levels": {"health": self._biology_v2.health,
                                  "energy": self._biology_v2.energy,
                                  "hunger": self._biology_v2.hunger,
                                  "thirst": self._biology_v2.thirst},
                        "incapacitated": self.incapacitated,
                        **({"life_status": self._continuous_life.status.value,
                            "life_contract_version": 1,
                            "recovery_elapsed_us": self._continuous_life.recovery_elapsed_us,
                            "collapse_count": self._continuous_life.collapse_count}
                           if self._continuous_life is not None else {})}
                      if self._biology_v2 is not None else None)),
            resources=[{"object_id": item.object_ref.object_id,
                        "type": self._objects[item.object_ref.object_id].physical_properties["resource_type"],
                        "position": (self._objects[item.object_ref.object_id].interaction_position
                                     or self._objects[item.object_ref.object_id].position).model_dump(mode="json"),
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
        can_exert = self.can_exert
        incapacitated = self.incapacitated
        energy = self._biology.energy if self._biology is not None else (
            self._biology_v2.energy if self._biology_v2 is not None else 100)
        physically_alive = not incapacitated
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
            elif self._approach_step(destination, obj) is None:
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
            if (self._biology is not None or self._biology_v2 is not None) and resource_type in {"water", "food"}:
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
        if self._biology is not None or self._biology_v2 is not None:
            can_rest = energy < 100 and not incapacitated
            options.append(self._action_availability(
                "rest", None, available=can_rest,
                preconditions=["fox must be able to rest"],
                reason_code=None if can_rest else ActionErrorCode.ACTION_NOT_AVAILABLE,
            ))
        return options

    @property
    def can_exert(self) -> bool:
        if self._biology is not None:
            return not self._biology.incapacitated and self._biology.energy > 0
        if self._biology_v2 is not None:
            return not self.incapacitated and self._biology_v2.health > 0 and self._biology_v2.energy > 0
        return True

    @property
    def interaction_reach_m(self) -> float:
        return self._sensor.interaction_reach_m

    @property
    def sensor_max_distance_m(self) -> float:
        return self._sensor.max_distance_m

    @property
    def sensor_fov_degrees(self) -> float:
        return self._sensor.fov_degrees

    def remembered_approach_waypoint(
        self, start: WorldPosition, remembered: WorldPosition,
    ) -> WorldPosition | None:
        """Advance toward a remembered place, stopping just inside interaction reach."""
        dx, dy = remembered.x - start.x, remembered.y - start.y
        distance = hypot(dx, dy)
        remaining = distance - max(0.0, self._sensor.interaction_reach_m - 0.01)
        if remaining <= 1e-6:
            return None
        step = min(self.navigation_step_m, remaining)
        waypoint = WorldPosition(x=start.x + dx * step / distance,
                                 y=start.y + dy * step / distance)
        if (not self._valid_memory_waypoint(start, waypoint, remembered)
                or self._approach_step(waypoint, None) is None):
            return None
        return waypoint

    def exploration_waypoints(
        self, visited_positions: Sequence[WorldPosition] = (),
    ) -> list[WorldPosition]:
        """Offer safe first steps toward lightly observed frontiers, not hidden objects."""
        return [waypoint for _, waypoint in self.exploration_options(visited_positions)[:3]]

    def exploration_options(
        self, visited_positions: Sequence[WorldPosition] = (),
    ) -> list[tuple[int, WorldPosition]]:
        """Return authorized frontier bearings and safe next steps, without target data."""
        if not self.can_exert:
            return []
        fox = self._objects[FOX_ID]
        frontier_distance = min(
            self._sensor.max_distance_m * 2.0,
            max(self.navigation_step_m * 1.5,
                min(self._bounds.max_x - self._bounds.min_x,
                    self._bounds.max_y - self._bounds.min_y) * 0.4),
        )
        options: dict[tuple[float, float], tuple[int, float, int, WorldPosition]] = {}
        for degrees_ in range(-180, 180, 45):
            angle = math.radians(fox.heading_degrees + degrees_)
            direction = round((fox.heading_degrees + degrees_) % 360) % 360
            frontier = WorldPosition(
                x=fox.position.x + frontier_distance * math.cos(angle),
                y=fox.position.y + frontier_distance * math.sin(angle),
            )
            if not self._bounds.contains(frontier):
                continue
            step = self._approach_step(frontier, None)
            if (step is None or step == fox.position
                    or not self._is_visible(step, None)):
                continue
            observed = sum(
                distance_between(frontier, place) <= self._sensor.max_distance_m
                for place in visited_positions
            )
            forward = (
                (step.x - fox.position.x) * math.cos(math.radians(fox.heading_degrees))
                + (step.y - fox.position.y) * math.sin(math.radians(fox.heading_degrees))
            )
            key = (round(step.x, 3), round(step.y, 3))
            option = (observed, -forward, direction, step)
            if key not in options or option[:2] < options[key][:2]:
                options[key] = option
        ranked = sorted(options.values(), key=lambda option: (option[0], option[1]))
        return [(option[2], option[3]) for option in ranked]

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
        incapacitated = self.incapacitated
        energy = self._biology.energy if self._biology is not None else (
            self._biology_v2.energy if self._biology_v2 is not None else 100)
        if (self._biology is not None or self._biology_v2 is not None) and incapacitated:
            return self._reject(action.id, ActionErrorCode.ACTION_NOT_AVAILABLE)
        if ((self._biology is not None or self._biology_v2 is not None) and energy <= 0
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

    def apply_authoritative_biology_result(
        self, result: ActionExecutionResult, *, kind: str, action_id: str,
        sequence: int, duration_us: int, distance_m: float,
    ) -> ActionExecutionResult:
        """Apply V2 physiology after the caller supplies an authoritative terminal result."""
        if self._biology_v2 is None:
            raise ValueError("physiology v2 is not configured")
        if result.status not in {ActionStatus.SUCCEEDED, ActionStatus.FAILED}:
            return result
        if str(result.action_id) != action_id:
            raise ValueError("authoritative result action_id does not match")
        prior_life_status = self._continuous_life.status if self._continuous_life is not None else None
        units = sum(
            float(event.data["units_consumed"])
            for event in result.events
            if event.kind == "resource.consumed"
            and event.data.get("resource_type") == ("water" if kind == "drink" else "food")
        ) if kind in {"drink", "eat"} else 0.0
        transition = apply_action_v2(
            self._biology_v2, BiologyActionV2(action_id, kind, sequence),
            duration_us, distance_m=distance_m, units_consumed=units,
            config=self._biology_v2_config,
        )
        if transition.state_after == self._biology_v2:
            return result
        self._biology_v2 = transition.state_after
        if self._continuous_life is not None:
            self._continuous_life = transition_continuous_life(
                self._continuous_life, self._biology_v2, duration_us,
                transition_id=action_id,
                sequence=self._continuous_life.transition_sequence + 1,
                config=self._continuous_life_config,
            )
            if self._continuous_life.status in {LifeStatus.COLLAPSED, LifeStatus.RECOVERING}:
                self._objects[FOX_ID].state["posture"] = "lying"
            elif prior_life_status in {LifeStatus.COLLAPSED, LifeStatus.RECOVERING}:
                self._objects[FOX_ID].state["posture"] = "standing"
        result.biological_transition = transition.to_dict()
        event = self._record_event("biology.changed", None, {
            "state": asdict(self._biology_v2), "contract_version": 2,
            "delta": transition.delta, "action": kind,
            "action_id": action_id, "resource_units_consumed": transition.resource_units_consumed,
            **({"continuous_life": self._continuous_life.to_dict()}
               if self._continuous_life is not None else {}),
        })
        result.events.append(event)
        result.state = self.perceive()
        return result

    def advance_continuous_recovery(self, duration_us: int, transition_id: str) -> dict[str, Any]:
        """Advance one persisted virtual recovery interval without a cognitive action."""
        if self._continuous_life is None or self._biology_v2 is None:
            raise ValueError("continuous-life contract is not configured")
        if self._continuous_life.status not in {LifeStatus.COLLAPSED, LifeStatus.RECOVERING}:
            raise ValueError("fox is not in temporary collapse/recovery")
        self._continuous_life = transition_continuous_life(
            self._continuous_life, self._biology_v2, duration_us,
            transition_id=transition_id,
            sequence=self._continuous_life.transition_sequence + 1,
            config=self._continuous_life_config,
        )
        self._biology_v2 = replace(
            self._biology_v2, health=self._continuous_life.health,
            energy=self._continuous_life.energy, hunger=self._continuous_life.hunger,
            thirst=self._continuous_life.thirst,
            critical_duration_us=(0 if max(self._continuous_life.hunger,
                                           self._continuous_life.thirst) <
                                 self._biology_v2_config.critical_threshold
                                 else self._biology_v2.critical_duration_us),
        )
        self._objects[FOX_ID].state["posture"] = (
            "lying" if self._continuous_life.status in {LifeStatus.COLLAPSED, LifeStatus.RECOVERING}
            else "standing"
        )
        payload = {"to": self._continuous_life.status.value,
                   "state": self._continuous_life.to_dict(), "artificial_stabilization": True}
        return payload

    def advance_continuous_rest(self, duration_us: int, transition_id: str) -> dict[str, Any]:
        """Advance one V3 rest interval; the runtime owns pacing and durable clock commit."""
        if self._biology_v2 is None or self.physiology_contract_version != 3:
            raise ValueError("progressive rest requires physiology V3")
        if duration_us <= 0 or not transition_id:
            raise ValueError("rest interval and transition identity are required")
        action_uuid = uuid4()
        action_id = str(action_uuid)
        result = ActionExecutionResult(
            action_id=action_uuid, status=ActionStatus.SUCCEEDED, state=self.perceive(),
        )
        self.apply_authoritative_biology_result(
            result, kind="rest", action_id=action_id,
            sequence=self._biology_v2.transition_sequence + 1,
            duration_us=duration_us, distance_m=0.0,
        )
        state = self._biology_v2.to_dict()
        event = self._record_event("rest.progress", None, {
            "action_id": action_id, "transition_id": transition_id, "duration_us": duration_us,
            "biology": state, "continuous_life": (
                self._continuous_life.to_dict() if self._continuous_life is not None else None
            ),
        })
        result.events.append(event)
        result.state = self.perceive()
        return {"state": state, "continuous_life": (
            self._continuous_life.to_dict() if self._continuous_life is not None else None
        ), "event": event.model_dump(mode="json")}

    def internal_snapshot(self) -> InternalWorldSnapshot:
        """Snapshot completo exclusivo para testes/depuração; nunca usado como percepção."""
        return InternalWorldSnapshot(
            tick=self._tick,
            objects=[obj.model_copy(deep=True) for obj in self._objects.values()],
            discoveries=[item.model_copy(deep=True) for item in self._discoveries],
            events=[item.model_copy(deep=True) for item in self._events],
        )

    def checkpoint_payload(self) -> dict[str, Any]:
        """Serialize authoritative mutable state for a caller-owned durable checkpoint."""
        return {
            "version": self.physiology_contract_version if self._biology_v2 is not None else 1,
            "environment_id": self.environment_id,
            "tick": self._tick,
            "event_sequence": self._event_sequence,
            "objects": [obj.model_dump(mode="json") for obj in self._objects.values()],
            "discoveries": [item.model_dump(mode="json") for item in self._discoveries],
            "biology": (self._biology.model_dump(mode="json") if self._biology else
                        asdict(self._biology_v2) if self._biology_v2 else None),
            **({"physiology_contract_version": self.physiology_contract_version,
                "biology_contract_version": 2,
                "continuous_life": self._continuous_life.to_dict()}
               if self._continuous_life is not None else
               ({"physiology_contract_version": 2} if self._biology_v2 is not None else {})),
        }

    def content_fingerprint(self) -> str:
        """Hash immutable world content, excluding mutable agent/resource state."""
        entities = []
        for obj in self._objects.values():
            record = obj.model_dump(mode="json")
            record["allowed_actions"] = sorted(obj.allowed_actions)
            record.pop("state", None)
            record.pop("inspection_level", None)
            if obj.object_id == FOX_ID:
                record.pop("position", None)
                record.pop("heading_degrees", None)
            entities.append(record)
        content = {
            "environment_id": self.environment_id,
            "entities": sorted(entities, key=lambda item: item["object_id"]),
            "spawn": {"position": self._initial_fox_position.model_dump(mode="json"),
                      "heading_degrees": self._initial_fox_heading},
            "sensor": self._sensor.model_dump(mode="json"),
            "bounds": self._bounds.model_dump(mode="json"),
            "biology_config": (self._biology_config.model_dump(mode="json")
                               if self._biology_config is not None else None),
            **({"physiology_contract_version": self.physiology_contract_version} if self._biology_v2 is not None else {}),
            **({"biology_v2_config": asdict(self._biology_v2_config)}
               if self._biology_v2_config is not None else {}),
            **({"continuous_life_config": asdict(self._continuous_life_config)}
               if self._continuous_life_config is not None else {}),
            "navigation_step_m": self.navigation_step_m,
            "manifest": (self._spatial_manifest.model_dump(mode="json")
                         if self._spatial_manifest is not None else None),
        }
        encoded = json.dumps(content, sort_keys=True, separators=(",", ":"), allow_nan=False)
        return hashlib.sha256(encoded.encode("utf-8")).hexdigest()

    def restore_checkpoint(self, payload: Mapping[str, Any]) -> None:
        """Restore a checkpoint into a freshly constructed world, failing closed on mismatch."""
        from app.simulation.biology import BiologyState

        expected_version = self.physiology_contract_version or 1

        if (type(payload.get("version")) is not int or payload.get("version") != expected_version
                or payload.get("environment_id") != self.environment_id
                or type(payload.get("tick")) is not int or payload["tick"] < 0
                or type(payload.get("event_sequence")) is not int
                or payload["event_sequence"] < 0):
            raise ValueError("world checkpoint version, identity, or counters are invalid")
        records = payload.get("objects")
        if not isinstance(records, list):
            raise ValueError("world checkpoint objects are invalid")
        restored = [RealWorldObject.model_validate(item) for item in records]
        if {item.object_id for item in restored} != set(self._objects):
            raise ValueError("world checkpoint entity set does not match this environment")
        staged = {item.object_id: item for item in restored}
        for object_id, current in self._objects.items():
            candidate = staged[object_id]
            current_data = current.model_dump(mode="json")
            candidate_data = candidate.model_dump(mode="json")
            for data in (current_data, candidate_data):
                data.pop("state", None)
                data.pop("inspection_level", None)
                data["allowed_actions"] = sorted(data["allowed_actions"])
                if object_id == FOX_ID:
                    data.pop("position", None)
                    data.pop("heading_degrees", None)
            if current_data != candidate_data:
                changed = sorted(key for key in current_data.keys() | candidate_data.keys()
                                 if current_data.get(key) != candidate_data.get(key))
                raise ValueError(
                    f"world checkpoint static entity data changed: {object_id} ({', '.join(changed)})"
                )
            if (object_id == FOX_ID and
                    set(candidate.state) != set(current.state)):
                raise ValueError("world checkpoint fox state schema changed")
            if object_id != FOX_ID and candidate.position != current.position:
                raise ValueError(f"world checkpoint moved fixed entity: {object_id}")
            if candidate.inspection_level > len(current.inspection_stages):
                raise ValueError(f"world checkpoint inspection level is invalid: {object_id}")
            if object_id != FOX_ID:
                if set(candidate.state) != set(current.state):
                    raise ValueError(f"world checkpoint state schema changed: {object_id}")
                for key, value in candidate.state.items():
                    initial = current.state[key]
                    if key == "quantity":
                        if (not isinstance(value, (int, float)) or not math.isfinite(value)
                                or value < 0 or value > initial):
                            raise ValueError(f"world checkpoint resource quantity is invalid: {object_id}")
                    elif value != initial:
                        raise ValueError(f"world checkpoint changed immutable state: {object_id}")
        fox = staged[FOX_ID]
        if not self._bounds.contains(fox.position):
            raise ValueError("world checkpoint fox position is outside bounds")
        if (self._spatial_manifest is not None and
                not self._spatial_manifest.segment_is_walkable(
                    fox.position, fox.position, self._sensor.fox_collision_radius_m
                )):
            raise ValueError("world checkpoint fox position is not walkable")
        biology_data = payload.get("biology")
        if self._biology_v2 is not None:
            expected_physiology = self.physiology_contract_version
            if payload.get("physiology_contract_version") != expected_physiology:
                raise ValueError("world checkpoint physiology contract does not match")
            if expected_physiology == 3 and payload.get("biology_contract_version") != 2:
                raise ValueError("continuous-life biology contract does not match")
            biology_v2 = BiologyStateV2(**biology_data) if isinstance(biology_data, dict) else None
            if biology_v2 is None:
                raise ValueError("world checkpoint biological model does not match")
            life_data = payload.get("continuous_life")
            continuous_life = (
                ContinuousLifeState.from_dict(life_data)
                if expected_physiology == 3 and isinstance(life_data, dict) else None
            )
            if (expected_physiology == 3) != (continuous_life is not None):
                raise ValueError("world checkpoint continuous-life state does not match")
            if continuous_life is not None and any(
                getattr(continuous_life, key) != getattr(biology_v2, key)
                for key in ("health", "energy", "hunger", "thirst")
            ):
                raise ValueError("world checkpoint continuous-life and physiology values diverge")
        else:
            if "physiology_contract_version" in payload:
                raise ValueError("world checkpoint physiology contract does not match")
            biology_v2 = None
            continuous_life = None
        if (biology_data is None) != (self._biology is None and self._biology_v2 is None):
            raise ValueError("world checkpoint biological model does not match")
        biology = BiologyState.model_validate(biology_data) if self._biology is not None else None

        # Validation completes before the live world changes.
        discoveries = [Discovery.model_validate(item) for item in payload.get("discoveries", [])]
        seen_discoveries: set[str] = set()
        for discovery in discoveries:
            object_id = discovery.object_ref.object_id
            candidate = staged.get(object_id)
            if candidate is None or discovery.discovery_id in seen_discoveries:
                raise ValueError("world checkpoint discoveries are invalid")
            seen_discoveries.add(discovery.discovery_id)
            supported = [
                item for stage in self._objects[object_id].inspection_stages[:candidate.inspection_level]
                for item in stage
            ]
            if not any(
                item.property_key == discovery.property.property_key
                and item.value == discovery.property.value
                and item.description == discovery.property.description
                for item in supported
            ):
                raise ValueError("world checkpoint contains an unsupported discovery")

        self._objects = staged
        self._tick = payload["tick"]
        self._event_sequence = payload["event_sequence"]
        self._discoveries = discoveries
        self._biology = biology
        self._biology_v2 = biology_v2
        self._continuous_life = continuous_life
        if continuous_life is not None:
            self._objects[FOX_ID].state["posture"] = (
                "lying" if self.incapacitated else "standing"
            )

    def functional_entities_snapshot(self) -> list[dict[str, Any]]:
        """Full operator/viewer inventory; deliberately excluded from agent perception."""
        records: list[dict[str, Any]] = []
        for obj in self._objects.values():
            if obj.object_id == FOX_ID or not obj.category:
                continue
            resource_type = obj.physical_properties.get("resource_type")
            quantity = obj.state.get("quantity") if resource_type else None
            records.append({
                "object_id": obj.object_id,
                "category": obj.category,
                "kind": obj.true_name,
                "position": obj.position.model_dump(mode="json"),
                "interaction_position": (obj.interaction_position.model_dump(mode="json")
                                          if obj.interaction_position is not None else None),
                "resource_type": resource_type,
                "initial_quantity": obj.physical_properties.get("initial_quantity"),
                "quantity": quantity,
                "available": bool(quantity > 0) if quantity is not None else None,
                "unit_size": obj.physical_properties.get("unit_size"),
                "visual_reference": deepcopy(obj.visual_reference),
                "accessibility": deepcopy(obj.accessibility),
            })
        return records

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

        if action.parameters.heading_degrees is not None:
            fox = self._objects[FOX_ID]
            self._objects[FOX_ID] = fox.model_copy(
                update={"heading_degrees": action.parameters.heading_degrees}, deep=True,
            )

        self._tick += 1
        event_data = ({"heading_degrees": action.parameters.heading_degrees}
                      if action.parameters.heading_degrees is not None else {})
        event = self._record_event("observation", object_ref, event_data)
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
        interaction_position = obj.interaction_position or obj.position
        distance = distance_between(self._objects[FOX_ID].position, interaction_position)
        if distance > self._sensor.interaction_reach_m + 1e-6:
            return self._reject(action.id, ActionErrorCode.OUT_OF_REACH)
        if not self._path_is_clear(self._objects[FOX_ID].position, interaction_position, obj):
            return self._reject(action.id, ActionErrorCode.BLOCKED)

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
            elif distance_between(self._objects[FOX_ID].position, destination) > self.navigation_step_m + 1e-6:
                return self._reject(action.id, ActionErrorCode.INVALID_PARAMETERS)
            event_ref = None

        if not self._bounds.contains(destination):
            return self._reject(action.id, ActionErrorCode.OUT_OF_BOUNDS)
        fox = self._objects[FOX_ID]
        movement_target = self._approach_step(destination, target_object)
        if movement_target is None:
            return self._reject(action.id, ActionErrorCode.BLOCKED)

        old_position = fox.position
        if movement_target != old_position:
            heading = bearing_from(old_position, movement_target)
            self._objects[FOX_ID] = fox.model_copy(
                update={
                    "position": movement_target.model_copy(deep=True),
                    "heading_degrees": heading,
                    "state": {**fox.state, "posture": "moving"},
                },
                deep=True,
            )
        self._tick += 1
        event = self._record_event(
            "approach",
            event_ref,
            {"from": old_position.model_dump(), "to": movement_target.model_dump(),
             "memory_object_id": action.parameters.memory_object_id,
             "arrived_at_remembered_place": (
                 action.parameters.memory_object_id is not None
                and distance_between(movement_target,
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
        interaction_position = obj.interaction_position or obj.position
        if distance_between(self._objects[FOX_ID].position, interaction_position) > self._sensor.interaction_reach_m + 1e-6:
            return self._reject(action.id, ActionErrorCode.OUT_OF_REACH)
        if not self._path_is_clear(self._objects[FOX_ID].position, interaction_position, obj):
            return self._reject(action.id, ActionErrorCode.BLOCKED)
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
        incapacitated = self.incapacitated if self._biology is not None or self._biology_v2 is not None else True
        if incapacitated:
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
        interaction_position = target.interaction_position or target.position
        dx = fox.position.x - interaction_position.x
        dy = fox.position.y - interaction_position.y
        distance = hypot(dx, dy)
        stop_distance = (
            target.collision_radius_m + self._sensor.fox_collision_radius_m + 0.2
        )
        if distance <= stop_distance or distance == 0:
            return fox.position.model_copy(deep=True)
        scale = stop_distance / distance
        desired = WorldPosition(x=interaction_position.x + dx * scale,
                                y=interaction_position.y + dy * scale)
        return desired

    def _approach_step(
        self, destination: WorldPosition, target: RealWorldObject | None
    ) -> WorldPosition | None:
        fox = self._objects[FOX_ID]
        distance = distance_between(fox.position, destination)
        fraction = min(1.0, self.navigation_step_m / distance) if distance else 1.0
        direct_step = WorldPosition(
            x=fox.position.x + (destination.x - fox.position.x) * fraction,
            y=fox.position.y + (destination.y - fox.position.y) * fraction,
        )
        if self._path_is_clear(fox.position, direct_step, target):
            return direct_step
        if self._spatial_manifest is None:
            return None
        from app.planning.grid_navigation import find_grid_route

        route = find_grid_route(self._spatial_manifest, fox.position, destination,
                                self._sensor.fox_collision_radius_m)
        if route is None:
            return None
        for waypoint in reversed(route[1:]):
            if (distance_between(fox.position, waypoint) <= self.navigation_step_m + 1e-6
                    and self._path_is_clear(fox.position, waypoint, target)):
                return waypoint
        return None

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
        self._event_sequence += 1
        event = EnvironmentEvent(
            event_id=f"event-{self._instance_id}-{self._event_sequence:04d}",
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
    biology_v2: BiologyConfigV2 | None = None,
    continuous_life: bool = False,
    continuous_life_config: ContinuousLifeConfig | None = None,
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
    min_y, max_y = manifest.python_y_bounds()
    bounds = WorldBounds(
        min_x=manifest.bounds["min_x"], max_x=manifest.bounds["max_x"],
        min_y=min_y, max_y=max_y,
    )
    return SimulationWorld(
        objects, sensor=sensor, bounds=bounds, biology=biology, biology_v2=biology_v2,
        continuous_life=continuous_life, continuous_life_config=continuous_life_config,
        environment_id=manifest.environment_id, spatial_manifest=manifest,
    )
