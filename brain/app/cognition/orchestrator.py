"""Bounded cognitive execution with durable intent and cycle/action audit linkage."""

import asyncio
import json
import logging
import math
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from pydantic import ValidationError

from app.cognition.models import CognitiveDecision, CycleRecord, ProposedAction
from app.cognition.plans import (
    PLAN_ACTION_AVAILABLE, PLAN_ACTION_SUCCEEDED, PLAN_CRITICAL_GOAL_CHANGED,
    PLAN_NEW_DISCOVERY, PLAN_TARGET_UNAVAILABLE, StrategicPlan,
    StrategicPlanHistoryEntry, StrategicPlanStep,
)
from app.cognition.motivation import (
    Evidence, ExternalObjective, Goal, GoalKind, Lifecycle, MotivationConfig,
    motivation_goals, satisfied, select_goal,
)
from app.config import Settings
from app.memory.sqlite_store import MemoryStoreError, SQLiteMemoryStore
from app.memory.learning import build_learning_context
from app.providers.base import AIProvider, RealExecutionBlocked
from app.providers.nvidia_nim import ProviderConfigurationError, ProviderRequestError
from app.schemas.contracts import (
    ACTION_REQUEST_ADAPTER, ActionErrorCode, ActionStatus, WaitActionRequest, WorldPosition,
)
from app.perception.sensor import bearing_from, distance_between, relative_bearing
from app.simulation.biology import BiologyState
from app.simulation.clock import SimulationClock
from app.simulation.world import SimulationWorld

logger = logging.getLogger(__name__)
CONTINUOUS_REST_DURATION_US = 8 * 60 * 60 * 1_000_000
DECISION_CONTRACT_VERSION = "strategic-choice-v1"
DECISION_PROMPT_VERSION = "persistent-world-strategy-v3"
_ALLOWED_ACTIONS = {"observe", "inspect", "approach", "wait", "drink", "eat", "rest"}
_INVALID_RESPONSE_MESSAGES = {
    "ResponseTruncated": "Resposta truncada pelo limite de saída.",
    "EmptyFinalResponse": "Resposta final vazia.",
    "InvalidJSON": "JSON inválido.",
    "InvalidJSONTopLevel": "Resposta JSON incompatível; esperado um objeto.",
    "MissingRequiredDecisionFields": "Campos obrigatórios ausentes na decisão.",
    "InvalidProviderEnvelope": "Envelope da resposta incompatível.",
    "InvalidProviderResponse": "Resposta do provedor incompatível.",
    "CognitiveDecisionValidationError": "Contrato da decisão incompatível.",
    "InvalidCognitiveDecision": "Decisão cognitiva inválida.",
    "InvalidDecisionType": "Tipo da decisão incompatível.",
    "StrategicPlanValidationError": "Plano incompatível com as opções autorizadas.",
}


class StrategicPlanValidationError(ValueError):
    """A model-proposed plan is not authorized by its current decision context."""


def _resolve_high_level_decision(
    decision: CognitiveDecision, *, options: list[dict[str, object]], tick: int,
    provider_id: str, cycle_id: UUID, goal_kind: str | None, fox_heading_degrees: float,
    visible_resources: list[dict[str, object]] | None = None,
    continuous_rest: bool = False, activity_start_elapsed_us: int = 0,
    continuous_rest_energy_start: float | None = None,
) -> tuple[CognitiveDecision, StrategicPlan | None]:
    """Map a strategic choice only onto currently authorized action options."""
    strategy = decision.strategy
    if strategy is None:
        return decision, None
    available = [item for item in options if item.get("available") is True]
    selected: dict[str, object] | None = None
    plan: StrategicPlan | None = None

    if strategy in {"explore", "seek_water", "seek_food"}:
        kind = "drink" if strategy == "seek_water" else "eat" if strategy == "seek_food" else None
        resource_type = "water" if strategy == "seek_water" else "food"
        resource_ids = {
            str(item["object_id"]) for item in (visible_resources or [])
            if item.get("type") == resource_type and item.get("available") is True
            and isinstance(item.get("object_id"), str)
        } if kind else set()
        if kind and decision.target_id is not None and decision.target_id not in resource_ids:
            raise StrategicPlanValidationError("strategy-has-no-authorized-action")
        selected = next((item for item in available if kind and item.get("kind") == kind
                         and (decision.target_id is None or
                              (item.get("target") or {}).get("object_id") == decision.target_id)), None)
        if kind and selected is None and resource_ids:
            selected = next((item for item in available if item.get("kind") == "approach"
                             and (item.get("target") or {}).get("object_id") in resource_ids
                             and (decision.target_id is None or
                                  (item.get("target") or {}).get("object_id") == decision.target_id)), None)
            if decision.target_id is not None and selected is None:
                raise StrategicPlanValidationError("strategy-has-no-authorized-action")
        if selected is None:
            candidates = [item for item in available if item.get("exploration") is True]
            if strategy == "explore" or candidates:
                direction = decision.direction_degrees
                if direction is not None:
                    selected = next((item for item in candidates
                                     if item.get("exploration_direction_degrees") == direction), None)
                    if selected is None:
                        raise StrategicPlanValidationError("exploration-direction-not-authorized")
                else:
                    selected = min(candidates, key=lambda item: int(item.get("exploration_rank", 999)),
                                   default=None)
                if selected is None:
                    raise StrategicPlanValidationError("exploration-route-unavailable")
                direction = int(selected["exploration_direction_degrees"])
                steps = [StrategicPlanStep(index=index, action="approach") for index in range(3)]
                plan = StrategicPlan(
                    plan_id=uuid4().hex,
                    objective=decision.objective or "Explorar uma região ainda pouco observada",
                    declared_intention=decision.declared_intention,
                    max_actions=len(steps), actions=steps, created_tick=tick, updated_tick=tick,
                    provenance={"provider_id": provider_id, "cycle_id": str(cycle_id),
                                "goal_kind": goal_kind, "source": "cognitive_strategy",
                                "strategy": "explore", "direction_degrees": direction},
                )
            else:
                raise StrategicPlanValidationError("exploration-route-unavailable")
    elif strategy == "observe" or strategy == "reconsider":
        scans = [item for item in available if item.get("kind") == "observe" and item.get("scan") is True]
        heading = None
        if decision.direction_degrees is not None:
            heading = round(relative_bearing(fox_heading_degrees, decision.direction_degrees))
            if heading == 180:
                heading = -180
            if heading == 0:
                selected = next((item for item in available
                                 if item.get("kind") == "observe" and item.get("scan") is not True), None)
            if selected is None:
                selected = next((item for item in scans
                                 if item.get("heading_degrees") == heading), None)
            if selected is None:
                raise StrategicPlanValidationError("observation-direction-not-authorized")
        else:
            selected = min(scans, key=lambda item: int(item.get("scan_rank", 999)), default=None)
        if selected is None:
            selected = next((item for item in available if item.get("kind") == "wait"), None)
    elif strategy == "investigate":
        selected = next((item for item in available if item.get("kind") == "inspect"
                         and (decision.target_id is None or
                              (item.get("target") or {}).get("object_id") == decision.target_id)), None)
        if selected is None and decision.target_id is not None:
            selected = next((item for item in available if item.get("kind") == "approach"
                             and (item.get("target") or {}).get("object_id") == decision.target_id), None)
    elif strategy == "return_known":
        selected = next((item for item in available if item.get("kind") == "approach"
                         and item.get("memory_object_id")
                         and (decision.target_id is None or
                              item.get("memory_object_id") == decision.target_id)), None)
    elif strategy == "rest":
        selected = next((item for item in available if item.get("kind") == "rest"), None)

    if selected is None:
        raise StrategicPlanValidationError("strategy-has-no-authorized-action")
    action_parameters = {
        key: selected[key] for key in ("target", "position", "memory_object_id", "heading_degrees")
        if selected.get(key) is not None
    }
    if strategy == "rest":
        # Existing contracts retain hourly steps; continuous-life V3 stores one bounded intent.
        steps = [StrategicPlanStep(
            index=index, action="rest", parameters=action_parameters,
            preconditions=[PLAN_ACTION_AVAILABLE], completion_criteria=[PLAN_ACTION_SUCCEEDED],
            interruption_criteria=[PLAN_CRITICAL_GOAL_CHANGED],
        ) for index in range(1 if continuous_rest else 8)]
        plan = StrategicPlan(
            plan_id=uuid4().hex, objective=decision.objective or "Descansar",
            declared_intention=decision.declared_intention, max_actions=len(steps),
            actions=steps, created_tick=tick, updated_tick=tick,
            provenance={"provider_id": provider_id, "cycle_id": str(cycle_id),
                        "goal_kind": goal_kind, "source": "cognitive_strategy", "strategy": "rest",
                        **({"activity_contract": "rest-progress-v1",
                            "activity_started_elapsed_us": activity_start_elapsed_us,
                            "activity_duration_us": CONTINUOUS_REST_DURATION_US,
                            "energy_target": MotivationConfig().rest_satisfaction,
                            "energy_start": continuous_rest_energy_start}
                           if continuous_rest else {})},
        )
    objective = decision.objective or {
        "explore": "Explorar uma região ainda pouco observada",
        "observe": "Observar o entorno",
        "investigate": "Investigar algo percebido",
        "seek_water": "Procurar água",
        "seek_food": "Procurar alimento",
        "return_known": "Retornar a um lugar conhecido",
        "rest": "Descansar",
        "reconsider": "Reavaliar o entorno",
    }[strategy]
    return CognitiveDecision(
        objective=objective, declared_intention=decision.declared_intention,
        action=ProposedAction(kind=str(selected["kind"]), parameters=action_parameters),
        operational_rationale=decision.operational_rationale,
    ), plan


def _action_parameter_errors(kind: str, parameters: object) -> list[str]:
    try:
        ACTION_REQUEST_ADAPTER.validate_python({"kind": kind, "parameters": parameters})
    except ValidationError as exc:
        return sorted({
            ".".join(str(part) for part in item.get("loc", ()))[:120]
            for item in exc.errors(include_url=False)
        })[:16]
    return []


def _invalid_decision_message(
    error_type: str | None, fields: list[str], reason_code: str | None = None,
) -> str:
    if error_type == "CognitiveDecisionValidationError" and any(field.startswith("plan.") for field in fields):
        return "Formato das etapas do plano incompatível; nenhuma ação foi executada."
    if error_type == "StrategicPlanValidationError":
        return {
            "plan-first-step-mismatch": "A primeira etapa do plano não corresponde à ação escolhida; nenhuma ação foi executada.",
            "plan-step-not-authorized": "Uma etapa do plano não estava autorizada pela percepção atual; nenhuma ação foi executada.",
            "plan-resource-not-observed": "O plano incluiu um recurso não observado como disponível; nenhuma ação foi executada.",
            "exploration-direction-not-authorized": "A direção escolhida não estava entre as rotas exploratórias seguras atuais.",
            "exploration-route-unavailable": "Não havia rota exploratória autorizada neste estado.",
            "strategy-has-no-authorized-action": "A estratégia não tinha uma ação compatível com a percepção atual.",
            "observation-direction-not-authorized": "A direção pedida não estava entre as orientações de observação disponíveis.",
        }.get(reason_code or "", "Plano incompatível com as opções autorizadas; nenhuma ação foi executada.")
    return _INVALID_RESPONSE_MESSAGES.get(error_type or "", "Decisão inválida; nenhuma ação foi executada.")


def _provider_failure_message(error_type: str | None, stage: str | None) -> str:
    if stage is not None or error_type in {"APITimeoutError", "RequestDeadlineExceeded"}:
        phase = {"connect": "conexão", "read": "leitura", "write": "envio",
                 "pool": "conexão disponível", "overall_request": "requisição total"}.get(stage, "requisição")
        return f"Tempo limite da {phase} excedido; nenhuma ação foi executada."
    return "Provedor indisponível; nenhuma ação foi executada."


def _decision_diagnostics(
    provider: AIProvider, options: list[dict[str, object]], *,
    reason_code: str | None, fields: list[str], decision: CognitiveDecision | None,
) -> dict[str, object]:
    permitted_keys = {
        "kind", "target", "position", "memory_object_id", "heading_degrees",
        "available", "reason_code", "exploration", "exploration_direction_degrees",
    }
    authorized = [
        {key: item[key] for key in permitted_keys if key in item}
        for item in options[:24]
    ]
    action = decision.action if decision is not None else None
    safe_parameters: dict[str, object] = {}
    if action is not None:
        for key in ("target", "position", "memory_object_id", "heading_degrees"):
            value = action.parameters.get(key)
            if key == "target" and isinstance(value, dict):
                value = {"object_id": value.get("object_id")} if isinstance(value.get("object_id"), str) else None
            if isinstance(value, dict) and key == "position":
                value = {axis: value.get(axis) for axis in ("x", "y") if isinstance(value.get(axis), (int, float))}
            if isinstance(value, (str, int, float, dict)):
                safe_parameters[key] = value
    return {
        "contract_version": DECISION_CONTRACT_VERSION,
        "prompt_version": DECISION_PROMPT_VERSION,
        "operation_id": getattr(provider, "operation_id", None),
        "rule_violated": reason_code,
        "validation_fields": fields[:16],
        "authorized_options": authorized,
        "rejected_decision": ({
            "strategy": decision.strategy,
            "direction_degrees": decision.direction_degrees,
            "target_id": decision.target_id,
            "action": action.kind if action else None,
            "parameters": safe_parameters,
        } if decision is not None else None),
        "sanitized_final_response": getattr(provider, "last_sanitized_final_response_excerpt", None),
    }


def _decision_action_is_available(
    kind: str, parameters: object, options: list[dict[str, object]]
) -> bool:
    if not isinstance(parameters, dict) or _action_parameter_errors(kind, parameters):
        return False
    target = parameters.get("target")
    target_id = target.get("object_id") if isinstance(target, dict) else None
    position = parameters.get("position")
    memory_object_id = parameters.get("memory_object_id")
    heading_degrees = parameters.get("heading_degrees")
    return any(
        option.get("available") is True
        and option.get("kind") == kind
        and (option.get("target") or {}).get("object_id") == target_id
        and option.get("position") == position
        and option.get("memory_object_id") == memory_object_id
        and option.get("heading_degrees") == heading_degrees
        for option in options
        if isinstance(option.get("target") or {}, dict)
    )


def _planned_action_matches_step(kind: str, parameters: dict[str, object],
                                 options: list[dict[str, object]], *, future: bool) -> bool:
    if _decision_action_is_available(kind, parameters, options):
        return True
    if not future or kind not in {"drink", "eat", "inspect"}:
        return False
    target = parameters.get("target")
    target_id = target.get("object_id") if isinstance(target, dict) else None
    return any(
        item.get("kind") == kind
        and (item.get("target") or {}).get("object_id") == target_id
        and item.get("reason_code") == ActionErrorCode.OUT_OF_REACH.value
        for item in options
        if isinstance(item.get("target") or {}, dict)
    )


def _build_strategic_plan(decision: CognitiveDecision, *, tick: int,
                          options: list[dict[str, object]], provider_id: str,
                          cycle_id: UUID, goal_kind: str | None,
                          visible_resources: list[dict[str, object]]) -> StrategicPlan | None:
    if decision.plan is None:
        return None
    first = decision.plan[0].action
    if first.kind != decision.action.kind or first.parameters != decision.action.parameters:
        raise StrategicPlanValidationError("plan-first-step-mismatch")
    resource_ids = {
        item.get("object_id") for item in visible_resources
        if isinstance(item, dict) and item.get("available") is True
        and item.get("type") in {"water", "food"}
    }
    steps: list[StrategicPlanStep] = []
    for index, proposal in enumerate(decision.plan):
        action = proposal.action
        target = action.parameters.get("target")
        target_id = target.get("object_id") if isinstance(target, dict) else None
        if not _planned_action_matches_step(
            action.kind, action.parameters, options, future=index > 0
        ):
            raise StrategicPlanValidationError("plan-step-not-authorized")
        if action.kind in {"drink", "eat"} and target_id not in resource_ids:
            raise StrategicPlanValidationError("plan-resource-not-observed")
        steps.append(StrategicPlanStep(
            index=index, action=action.kind, parameters=action.parameters,
            preconditions=[PLAN_ACTION_AVAILABLE],
            completion_criteria=[PLAN_ACTION_SUCCEEDED],
            interruption_criteria=[PLAN_TARGET_UNAVAILABLE, PLAN_NEW_DISCOVERY,
                                    PLAN_CRITICAL_GOAL_CHANGED],
        ))
    return StrategicPlan(
        plan_id=uuid4().hex, objective=decision.objective,
        declared_intention=decision.declared_intention, max_actions=len(steps),
        actions=steps, created_tick=tick, updated_tick=tick,
        provenance={"provider_id": provider_id, "cycle_id": str(cycle_id),
                    "goal_kind": goal_kind, "source": "cognitive_decision"},
    )


class CognitiveOrchestrator:
    def __init__(
        self, world: SimulationWorld, memory: SQLiteMemoryStore, provider: AIProvider,
        settings: Settings, *, experiment_id: str | None = None,
        execute_fallback_on_error: bool = True,
        event_publisher: Callable[[str, str, dict[str, object]], object] | None = None,
        persist_provider_context: bool = False,
        inference_reserver: Callable[[], Awaitable[bool]] | None = None,
        context_guidance: str | None = None,
        action_admission: Callable[[str, dict[str, object]], Awaitable[bool]] | None = None,
    ) -> None:
        self.world = world
        self.memory = memory
        self.provider = provider
        self.settings = settings
        self.experiment_id = experiment_id
        self.execute_fallback_on_error = execute_fallback_on_error
        self.event_publisher = event_publisher
        self.persist_provider_context = persist_provider_context
        self.inference_reserver = inference_reserver
        self.context_guidance = context_guidance
        self.action_admission = action_admission
        self._model_calls = 0
        self._rejected_actions: set[str] = set()
        self._execution_lock = asyncio.Lock()
        self._recovery_required = False
        self._simulation_clock: SimulationClock | None = None
        self._clock_revision = 0
        self._clock_last_action_id: str | None = None
        self._clock_last_cycle_id: str | None = None
        self._clock_last_duration_us = 0
        self._clock_initialized = False

    async def _ensure_simulation_clock(self) -> None:
        if self._clock_initialized:
            return
        initial = SimulationClock.from_hhmm(
            session_id=self.memory.session_id,
            environment_id=self.world.environment_id,
            **self.settings.simulation_clock_options(),
        )
        record = await self.memory.initialize_simulation_clock(initial)
        if record is not None:
            checkpoint = await self.memory.load_world_checkpoint(
                self.world.environment_id, self.world.content_fingerprint()
            )
            if checkpoint is not None:
                if not self.memory.is_new_session and not self.memory.resume_session:
                    raise MemoryStoreError(
                        "Existing session requires an explicit checkpoint resume request."
                    )
                self.world.restore_checkpoint(checkpoint["payload"])
                if self.memory.resume_session:
                    await self.memory.activate_resumed_session()
            elif self.memory.is_new_session:
                await self.memory.save_world_checkpoint(self.world, revision=0)
            else:
                raise MemoryStoreError(
                    "This historical session has no world checkpoint and cannot be resumed safely."
                )
            self._simulation_clock = SimulationClock.from_dict(record)
            self._clock_revision = int(record["revision"])
            self._clock_last_action_id = record["last_action_id"]
            self._clock_last_cycle_id = record["last_cycle_id"]
            self._clock_last_duration_us = int(record["last_action_duration_us"])
        elif self.memory.is_new_session:
            await self.memory.save_world_checkpoint(self.world, revision=0)
        elif self.memory.resume_session:
            raise MemoryStoreError(
                "This historical session has no authoritative clock and cannot be resumed."
            )
        self._clock_initialized = True

    def _clock_snapshot(self, *, action_id: str | None = None, cycle_id: str | None = None,
                        duration_us: int | None = None) -> dict[str, object] | None:
        if self._simulation_clock is None:
            return None
        return self._simulation_clock.snapshot(
            revision=self._clock_revision + (1 if duration_us is not None else 0),
            last_action_id=action_id if duration_us is not None else self._clock_last_action_id,
            last_cycle_id=cycle_id if duration_us is not None else self._clock_last_cycle_id,
            last_action_duration_us=(duration_us if duration_us is not None
                                     else self._clock_last_duration_us),
        )

    def _publish(self, event_type: str, cycle: CycleRecord, payload: dict[str, object]) -> None:
        """Fan out audit-safe facts; transport failures never fail cognitive execution."""
        if self.event_publisher is None:
            return
        try:
            self.event_publisher(cycle.session_id, event_type, payload)
        except Exception as exc:
            logger.warning(
                "Live event publication failed (type=%s, event=%s).",
                type(exc).__name__, event_type,
            )

    def _publish_session_event(self, event_type: str, payload: dict[str, object]) -> None:
        """Publish pre-cycle state events before a CycleRecord exists."""
        if self.event_publisher is None:
            return
        try:
            self.event_publisher(self.memory.session_id, event_type, payload)
        except Exception as exc:
            logger.warning(
                "Live event publication failed (type=%s, event=%s).",
                type(exc).__name__, event_type,
            )

    @property
    def is_running(self) -> bool:
        return self._execution_lock.locked()

    async def run_manual(self, idempotency_key: str | None = None) -> CycleRecord:
        async with self._execution_lock:
            cycle_id = None
            if idempotency_key is not None:
                key = idempotency_key.strip()
                if not key or len(key) > 128:
                    raise ValueError("Idempotency-Key must contain 1 to 128 characters.")
                cycle_id = uuid5(
                    NAMESPACE_URL,
                    f"raposa-artificial:{self.memory.agent_id}:{self.memory.session_id}:{key}",
                )
                existing = await self.memory.cognitive_cycle(str(cycle_id))
                if existing is not None:
                    if existing.status in {"started", "execution_started"}:
                        raise MemoryStoreError("Cycle intent is unresolved; action will not be replayed.")
                    return existing
            return await self._run_one_locked(cycle_id=cycle_id)

    async def run_limited(
        self, cycles: int | None = None, *, stop_event: asyncio.Event | None = None
    ) -> list[CycleRecord]:
        limit = cycles if cycles is not None else self.settings.cognition_max_cycles
        if limit < 1 or limit > self.settings.cognition_max_cycles:
            raise ValueError("cycles must be between 1 and COGNITION_MAX_CYCLES")
        records: list[CycleRecord] = []
        async with self._execution_lock:
            for _ in range(limit):
                if stop_event is not None and stop_event.is_set():
                    break
                record = await self._run_one_locked()
                records.append(record)
                await asyncio.sleep(0)
                if record.status in {"invalid_response", "provider_error"}:
                    break
                if record.status == "rejected" and record.action_kind == "wait":
                    break
        return records

    async def _run_one_locked(self, *, cycle_id: UUID | None = None) -> CycleRecord:
        if self._recovery_required:
            raise MemoryStoreError(
                "Session requires restart/recovery after an ambiguous action commit; no action was retried."
            )
        self._model_calls = 0
        await self._ensure_simulation_clock()
        started = datetime.now(UTC)
        cycle_id = cycle_id or uuid4()
        state = self.world.perceive()
        # Recover a committed cycle whose learning transaction was interrupted;
        # this only consolidates durable records and never repeats an action.
        recovered_behavior = await self.memory.reconcile_behavior_profile(
            experiment_id=self.experiment_id,
        )
        for recovered in recovered_behavior:
            for update in recovered["updates"]:
                self._publish_session_event("behavior.trait.changed", {
                    "cycle_id": recovered["cycle_id"],
                    "source_session_id": recovered["source_session_id"],
                    "recovered": True,
                    "change": update,
                    "profile": recovered["profile"]["compact"],
                })
        behavior_state = await self.memory.behavior_profile(experiment_id=self.experiment_id)
        behavior_compact = behavior_state["compact"]
        episode_limit = min(self.settings.cognition_recent_memory_limit,
                            self.settings.cognition_learning_experience_limit)
        episodes = (await self.memory.recent_experiences(
            episode_limit, session_id=self.memory.session_id, experiment_id=self.experiment_id,
            include_continuity=self.memory.learning_continuity_id is not None,
        )) if episode_limit else []
        # Keep every movement in durable memory; routine position updates are not useful
        # as independent strategic evidence in the next provider context.
        episodes = [item for item in episodes
                    if not ("from" in item.payload and "to" in item.payload)]
        episode_count = await self.memory.count_recent_experiences(
            session_id=self.memory.session_id, experiment_id=self.experiment_id,
            include_continuity=self.memory.learning_continuity_id is not None,
        )
        biological_events = (
            await self.memory.recent_biological_events(
                max(3, min(4, self.settings.cognition_recent_memory_limit))
            )
            if state.biology is not None else []
        )
        hypotheses = await self.memory.pending_hypotheses(self.settings.cognition_hypothesis_limit)
        active_goal, motivation_snapshot, goal_transitions = await self._evaluate_motivation(
            state, evidence=Evidence(),
        )
        goal = active_goal["objective"] if active_goal else await self.memory.current_goal()
        motivation_kind = (active_goal or {}).get("goal_type")
        spatial_context, spatial_metrics = await self.memory.spatial_context(
            self.world.environment_id, current_tick=state.tick,
            current_x=state.fox_position.x, current_y=state.fox_position.y,
            motivation=motivation_kind,
            limit=self.settings.cognition_spatial_memory_limit,
            max_age_ticks=self.settings.cognition_spatial_stale_after_ticks,
        )
        discoveries = []
        for obj in state.visible_objects[: self.settings.cognition_object_limit]:
            discoveries.extend(await self.memory.discoveries_for_object(
                obj.object_ref.object_id, self.settings.cognition_discovery_limit
            ))
        memories_used = [item.memory_id for item in episodes]
        memories_used.extend(item.memory_id for item in hypotheses)
        memories_used.extend(item.discovery.discovery_id for item in discoveries)
        memory_summaries = (
            [f"Experiência: {item.content}" for item in episodes]
            + [f"Hipótese pendente: {item.statement}" for item in hypotheses]
            + [f"Descoberta: {item.discovery.property.description}" for item in discoveries]
            + [f"Registro fisiológico: {item['kind']} no tick {item['tick']}"
               for item in biological_events]
        )
        memory_context = (
            [{"memory_id": item.memory_id, "memory_type": "episodic",
              "session_id": item.session_id, "source_event_id": item.evidence_event_id,
              "source_discovery_id": item.evidence_discovery_id, "relation": "recent experience"}
             for item in episodes]
            + [{"memory_id": item.memory_id, "memory_type": "hypothesis",
                "session_id": item.session_id, "source_event_id": item.evidence_event_id,
                "source_discovery_id": None, "relation": f"pending hypothesis: {item.status.value}"}
               for item in hypotheses]
            + [{"memory_id": item.discovery.discovery_id, "memory_type": "discovery",
                "session_id": item.session_id, "source_event_id": item.source_event_id,
                "source_discovery_id": item.discovery.discovery_id,
                "relation": f"related to {item.discovery.object_ref.object_id}"}
               for item in discoveries]
        )
        action_availability = self.world.available_actions()
        availability_payload = [
            item.model_dump(
                mode="json",
                include={"kind", "target", "position", "memory_object_id", "heading_degrees", "available",
                         "distance_m", "required_reach_m", "reason_code"},
            )
            for item in action_availability
        ]
        currently_visible = {obj.object_ref.object_id for obj in state.visible_objects}
        for place in spatial_context["known_places"]:
            if place["object_id"] in currently_visible or place["object_id"] == "fox-01":
                continue
            remembered_position = WorldPosition(x=place["x"], y=place["y"])
            waypoint = self.world.remembered_approach_waypoint(
                state.fox_position, remembered_position,
            )
            if waypoint is None:
                continue
            availability_payload.append({
                "kind": "approach", "target": None,
                "position": waypoint.model_dump(mode="json"),
                "memory_object_id": place["object_id"], "available": True,
                "memory_kind": place["kind"],
                "distance_m": distance_between(state.fox_position, remembered_position),
                "required_reach_m": self.world.interaction_reach_m, "reason_code": None,
                "remembered": True, "stale": place["stale"],
            })
        visited_positions = [
            WorldPosition(x=place["x"], y=place["y"])
            for place in spatial_context["visited_positions"]
        ]
        if any(item.kind == "observe" and item.available for item in action_availability):
            for heading in range(-180, 180, 45):
                observed = sum(
                    distance_between(state.fox_position, place) <= self.world.sensor_max_distance_m
                    and abs(relative_bearing(
                        heading, bearing_from(state.fox_position, place)
                    )) <= self.world.sensor_fov_degrees / 2
                    for place in visited_positions
                    if distance_between(state.fox_position, place) > 0.5
                )
                availability_payload.append({
                    "kind": "observe", "target": None, "heading_degrees": heading,
                    "available": True, "scan": True, "scan_rank": observed,
                })
        for rank, (direction, waypoint) in enumerate(self.world.exploration_options(visited_positions)):
            position = waypoint.model_dump(mode="json")
            availability_payload.append({
                "kind": "approach", "target": None, "position": position,
                "memory_object_id": None, "available": True, "distance_m": self.world.navigation_step_m,
                "required_reach_m": None, "reason_code": None, "exploration": True,
                "exploration_rank": rank, "exploration_direction_degrees": direction,
            })
        if (self.world.can_exert
                and not any(item.get("exploration") is True for item in availability_payload)):
            seen_visits: set[tuple[float, float]] = set()
            for place in spatial_context["visited_positions"]:
                x, y = round(float(place["x"]), 3), round(float(place["y"]), 3)
                point_key = (x, y)
                if point_key in seen_visits:
                    continue
                seen_visits.add(point_key)
                if len(seen_visits) > 3:
                    break
                remembered = WorldPosition(x=x, y=y)
                waypoint = self.world.remembered_approach_waypoint(state.fox_position, remembered)
                if waypoint is None:
                    continue
                memory_id = f"visited-{int(place['tick'])}-{round(x * 1000)}-{round(y * 1000)}"
                availability_payload.append({
                    "kind": "approach", "target": None,
                    "position": waypoint.model_dump(mode="json"),
                    "memory_object_id": memory_id, "available": True,
                    "distance_m": distance_between(state.fox_position, remembered),
                    "required_reach_m": None, "reason_code": None,
                    "remembered_visit": True,
                })
        active_plan_data = await self.memory.current_strategic_plan()
        active_plan = StrategicPlan.model_validate(active_plan_data) if active_plan_data else None
        planned_action: dict[str, object] | None = None
        if active_plan is not None and active_plan.status == "active":
            if active_plan.index >= len(active_plan.actions):
                raise MemoryStoreError("Active strategic plan has no current step.")
            previous_cycle = await self.memory.list_cognitive_cycles(limit=1, session_id=self.memory.session_id)
            prior_state = previous_cycle[0].perception if previous_cycle else None
            prior_visible = ({item.object_ref.object_id for item in prior_state.visible_objects}
                             if prior_state is not None else set())
            current_visible = {item.object_ref.object_id for item in state.visible_objects}
            newly_discovered = bool(previous_cycle and (
                previous_cycle[0].discoveries or current_visible - prior_visible
            ))
            step = active_plan.actions[active_plan.index]
            executable_criteria = {
                PLAN_ACTION_AVAILABLE, PLAN_ACTION_SUCCEEDED, PLAN_TARGET_UNAVAILABLE,
                PLAN_NEW_DISCOVERY, PLAN_CRITICAL_GOAL_CHANGED,
            }
            legacy_criteria = not (set(step.preconditions + step.completion_criteria
                                       + step.interruption_criteria) & executable_criteria)
            interrupt_on_discovery = legacy_criteria or PLAN_NEW_DISCOVERY in step.interruption_criteria
            interrupt_on_goal_change = (legacy_criteria
                                        or PLAN_CRITICAL_GOAL_CHANGED in step.interruption_criteria)
            plan_goal = active_plan.provenance.get("goal_kind")
            urgent_goal_changed = any(
                item.get("critical") is True and item.get("kind") != plan_goal
                for item in motivation_snapshot if isinstance(item, dict)
            ) if interrupt_on_goal_change else False
            action_available = _decision_action_is_available(
                step.action, step.parameters, availability_payload,
            )
            is_exploration_plan = active_plan.provenance.get("strategy") == "explore"
            exploration_candidate: dict[str, object] | None = None
            if is_exploration_plan:
                direction = active_plan.provenance.get("direction_degrees")
                exploration_candidate = next((item for item in availability_payload
                                              if item.get("exploration") is True
                                              and item.get("exploration_direction_degrees") == direction), None)
                action_available = exploration_candidate is not None
            should_interrupt = (
                (interrupt_on_goal_change and urgent_goal_changed)
                or (interrupt_on_discovery and newly_discovered)
                or not action_available
            )
            if not should_interrupt:
                if is_exploration_plan and exploration_candidate is not None:
                    planned_action = {
                        "kind": "approach",
                        "parameters": {"position": exploration_candidate["position"]},
                    }
                else:
                    planned_action = {"kind": step.action, "parameters": step.parameters}
            else:
                reason = ("Uma motivação crítica alterou o objetivo." if urgent_goal_changed and interrupt_on_goal_change else
                          "Uma nova descoberta exige reavaliação." if newly_discovered and interrupt_on_discovery else
                          "A etapa deixou de estar disponível na percepção atual.")
                active_plan = StrategicPlan.model_validate(await self.memory.save_strategic_plan(
                    active_plan.model_copy(update={
                        "status": "interrupted", "updated_tick": state.tick,
                        "history": [*active_plan.history, StrategicPlanHistoryEntry(
                            tick=state.tick, event="interrupted", index=active_plan.index,
                            details=reason,
                        )][-100:],
                    })
                ))
        learning_topics: set[str] = set()
        if motivation_kind == "hydration":
            learning_topics.add("hydration")
        elif motivation_kind == "feeding":
            learning_topics.add("feeding")
        elif motivation_kind == "rest":
            learning_topics.add("rest")
        for option in availability_payload:
            target = option.get("target") or {}
            visible_resource = next((r for r in state.resources
                                     if r.get("object_id") == target.get("object_id")), None)
            if visible_resource and visible_resource.get("type") == "water":
                learning_topics.add("hydration")
                if option.get("reason_code") == "out_of_reach":
                    learning_topics.add("access")
            elif visible_resource and visible_resource.get("type") == "food":
                learning_topics.add("feeding")
                if option.get("reason_code") == "out_of_reach":
                    learning_topics.add("access")
        candidates, learning_candidate_count = await self.memory.relevant_learning_knowledge(
            topics=sorted(learning_topics), experiment_id=self.experiment_id,
            evidence_limit=self.settings.cognition_learning_evidence_limit,
        )
        learning_context, learning_metrics = build_learning_context(
            candidates,
            semantic_limit=self.settings.cognition_learning_semantic_limit,
            procedural_limit=self.settings.cognition_learning_procedural_limit,
            context_max_chars=self.settings.cognition_learning_context_max_chars,
        )
        selected_knowledge = learning_context["semantic"] + learning_context["procedural"]
        for item in selected_knowledge:
            memories_used.append(item["knowledge_id"])
        action_history_limit = self.settings.cognition_rejected_action_limit
        recent_cycles = (
            await self.memory.list_cognitive_cycles(
                limit=max(1, action_history_limit), session_id=self.memory.session_id
            )
            if action_history_limit else []
        )
        recent_cycles = list(reversed(recent_cycles))
        rejected_action_history = [
            {
                "cycle_id": str(item.cycle_id), "objective": item.objective,
                "action": {"kind": item.action_kind, "parameters": item.action_parameters},
                "error_code": item.result_error_code, "cause": item.result_error,
            }
            for item in recent_cycles if item.status == "rejected"
        ][-action_history_limit:]
        informative_cycles = [item for item in recent_cycles
                              if item.status not in {"started", "execution_started"}
                              and (item.action_kind != "approach"
                                   or item.status == "rejected" or item.discoveries)]
        if (recent_cycles and recent_cycles[-1].action_kind == "approach"
                and recent_cycles[-1].status not in {"started", "execution_started"}
                and recent_cycles[-1] not in informative_cycles):
            informative_cycles.append(recent_cycles[-1])
        prior_action_results = [
            {
                "action": {"kind": item.action_kind,
                           "parameters": item.action_parameters},
                "status": item.result_status or item.status,
                "error_code": item.result_error_code, "result": item.result_error,
                "simulation_time": item.simulation_time,
                "result_perception": (
                    {
                        "fox_position": item.result_perception.fox_position.model_dump(mode="json"),
                        "fox_heading_degrees": item.result_perception.fox_heading_degrees,
                        "visible_object_ids": [
                            obj.object_ref.object_id for obj in item.result_perception.visible_objects
                        ],
                    }
                    if item.action_kind in {"observe", "approach"} and item.result_perception is not None else None
                ),
                "discoveries": [
                    {"object_id": discovery.get("object_ref", {}).get("object_id"),
                     "property": discovery.get("property", {}).get("description")}
                    for discovery in item.discoveries
                ],
            }
            for item in informative_cycles[-4:]
        ]
        remembered_places = []
        for place in spatial_context["known_places"]:
            if not self.world.can_exert or place["object_id"] in currently_visible:
                continue
            remembered = {**place, "source": "spatial_memory",
                          "availability_currently_known": not place["stale"]}
            if place["stale"]:
                # A prior resource snapshot is not evidence of present stock or
                # availability. Retain its location/provenance, but remove dynamic
                # values from the cognitive context until the fox observes it again.
                remembered["availability"] = None
                known_state = dict(remembered.get("known_state") or {})
                known_state.pop("apparent_state", None)
                known_state.pop("resource", None)
                remembered["known_state"] = known_state
            remembered_places.append(remembered)
        exploration_directions = sorted({
            int(item["exploration_direction_degrees"]) for item in availability_payload
            if item.get("exploration") is True
        })
        context = {
            "perception": state.model_dump(mode="json"),
            "behavior_profile": behavior_compact,
            "behavior_profile_note": "persistent computational tendencies; they inform strategy but do not prescribe actions",
            "goal": goal,
            "active_goal": active_goal,
            "motivations": motivation_snapshot,
            "recent_experiences": [x.content for x in episodes],
            "memory_summaries": (
                [f"Hipótese pendente: {item.statement}" for item in hypotheses]
                + [f"Descoberta: {item.discovery.property.description}" for item in discoveries]
            ),
            "recent_biological_events": biological_events,
            "related_discoveries": [x.discovery.model_dump(mode="json") for x in discoveries],
            "pending_hypotheses": [x.statement for x in hypotheses],
            "available_actions": availability_payload,
            "exploration_directions_degrees": exploration_directions,
            "navigation_step_m": self.world.navigation_step_m,
            "active_plan": (active_plan.model_dump(mode="json")
                            if active_plan is not None and active_plan.status == "active" else None),
            "previously_rejected_actions": rejected_action_history,
            "prior_action_results": prior_action_results,
            "memory_context": memory_context,
            "learning": learning_context,
            "spatial_memory": {
                "environment_id": self.world.environment_id,
                "remembered_places_outside_current_perception": remembered_places,
            },
        }
        if self.context_guidance:
            context["experiment_guidance"] = self.context_guidance
        instruction = (
            "Retorne um JSON compacto. Contrato preferido: strategy, objective opcional, declared_intention "
            "opcional (relato natural de até 180 caracteres), operational_rationale opcional (justificativa breve), "
            "direction_degrees opcional e target_id opcional. Não inclua raciocínio interno. Escolha strategy entre "
            "explore, observe, investigate, seek_water, seek_food, return_known, rest, reconsider. O backend "
            "converte a estratégia em uma ação autorizada e constrói planos limitados; não gere action nem plan "
            "junto com strategy. Para explore, use somente uma direção de exploration_directions_degrees ou omita "
            "a direção para deixar o planejador escolher entre destinos válidos. Para observe, direction_degrees "
            "é rumo absoluto. target_id só pode ser um identificador presente na percepção atual ou em um lugar "
            "conhecido listado no contexto. Se não houver alvo visível para seek_water/seek_food, o backend pode "
            "executar busca exploratória sem revelar recursos. Exemplo: {\"strategy\":\"explore\","
            "\"objective\":\"Conhecer a região ao redor\",\"declared_intention\":\"Quero explorar "
            "mais adiante.\",\"direction_degrees\":90}. Respostas antigas com action continuam aceitas, "
            "mas não proponha etapas de plano. Use apenas alvos/opções autorizados; nunca invente posições, "
            "recursos ou fatos ocultos. "
            "Separe motivação (necessidade), objetivo ativo (resultado desejado), intenção (relato breve), "
            "estratégia/plano (abordagem limitada), ação (operação atual) e resultado (somente confirmação do backend). "
            "Preserve o objetivo ativo; não o substitua por instruções técnicas como escolher uma ação. Considere "
            "distância, alcance, percepção, motivações, memórias e consequências anteriores. Compare os headings "
            "e os objetos visíveis nas observações recentes; não afirme descoberta quando a percepção não mudou. "
            "Observações repetidas continuam permitidas quando houver motivo; reconsidere se a mesma direção e "
            "percepção não trouxerem informação nova. "
            "A percepção global do operador não é conhecimento do agente.\nCONTEXTO:\n"
        )
        prompt = self._fit_context_prompt(context, instruction)
        without_behavior = dict(context)
        without_behavior.pop("behavior_profile", None)
        without_behavior.pop("behavior_profile_note", None)
        context_chars_without_behavior = len(
            instruction + json.dumps(without_behavior, ensure_ascii=False, separators=(",", ":"))
        )
        learning_context = context["learning"]
        learning_char_count = len(json.dumps(learning_context, ensure_ascii=False, separators=(",", ":")))
        learning_metrics["semantic_selected"] = len(learning_context.get("semantic", []))
        learning_metrics["procedural_selected"] = len(learning_context.get("procedural", []))
        learning_metrics["semantic_omitted"] = max(
            learning_metrics["semantic_omitted"],
            learning_metrics["semantic_candidates"] - learning_metrics["semantic_selected"],
        )
        learning_metrics["procedural_omitted"] = max(
            learning_metrics["procedural_omitted"],
            learning_metrics["procedural_candidates"] - learning_metrics["procedural_selected"],
        )
        context_metrics = {
            "experiences_candidates": episode_count,
            "experiences_selected": len(episodes),
            "experiences_omitted": max(0, episode_count - len(context["recent_experiences"])),
            "knowledge_candidates": learning_candidate_count,
            **learning_metrics,
            "learning_context_chars": learning_char_count,
            "spatial_candidates": spatial_metrics["candidates"],
            "spatial_selected": len(context["spatial_memory"]["remembered_places_outside_current_perception"]),
            "spatial_omitted": max(
                spatial_metrics["omitted"],
                spatial_metrics["candidates"]
                - len(context["spatial_memory"]["remembered_places_outside_current_perception"]),
            ),
            "spatial_context_chars": len(json.dumps(context["spatial_memory"], ensure_ascii=False,
                                                       separators=(",", ":"))),
            "learning_records_selected": sum(len(items) for items in learning_context.values()),
            "behavior_profile_chars": len(json.dumps(behavior_compact, separators=(",", ":"))),
            "context_chars": len(prompt),
            "context_chars_without_behavior_profile": context_chars_without_behavior,
            "behavior_context_delta_chars": len(prompt) - context_chars_without_behavior,
            "context_limit_chars": self.settings.cognition_context_max_chars,
        }
        context_metrics.update({
            f"context_{key}_chars": len(json.dumps(value, ensure_ascii=False, separators=(",", ":")))
            for key, value in context.items()
        })
        provider_context = (
            prompt.partition("CONTEXTO:\n")[2] if self.persist_provider_context else None
        )
        base = CycleRecord(
            cycle_id=cycle_id, agent_id=self.memory.agent_id, session_id=self.memory.session_id,
            started_at=started, status="started", perception_tick=state.tick, perception=state,
            simulation_time=self._clock_snapshot(),
            provider_id=getattr(self.provider, "provider_id", type(self.provider).__name__),
            memories_used=memories_used, memory_summaries=memory_summaries,
            memory_context=memory_context,
            provider_context=provider_context,
            experiment_id=self.experiment_id,
            action_availability=availability_payload,
            rejected_action_history=rejected_action_history,
            active_goal=active_goal,
            strategic_plan_id=(active_plan.plan_id if active_plan and active_plan.status == "active" else None),
            strategic_plan_step=(active_plan.index if active_plan and active_plan.status == "active" else None),
            strategic_plan_status=(active_plan.status if active_plan else None),
            motivation_snapshot=motivation_snapshot,
            goal_transitions=goal_transitions,
            learning_context=learning_context,
            behavior_profile=behavior_compact,
            spatial_context=context["spatial_memory"],
            context_metrics=context_metrics,
        )
        # Durable cycle exists before model inference or action execution.
        await self.memory.save_cognitive_cycle(base)
        self._publish("cycle.started", base, {
            "cycle_id": str(cycle_id), "perception": state.model_dump(mode="json"),
            "available_actions": availability_payload, "memories": memory_context,
            "objective": goal,
            "active_goal": active_goal,
            "simulation_time": base.simulation_time,
            "motivations": motivation_snapshot,
            "behavior_profile": behavior_compact,
        })
        await self.memory.record_spatial_perception(state, cycle_id=str(cycle_id))
        initial_spatial, _ = await self.memory.spatial_context(
            self.world.environment_id, current_tick=state.tick,
            current_x=state.fox_position.x, current_y=state.fox_position.y,
            limit=100, max_age_ticks=self.settings.cognition_spatial_stale_after_ticks,
        )
        self._publish("spatial.observed", base, {
            "cycle_id": str(cycle_id), "spatial": initial_spatial,
        })

        decision: CognitiveDecision | None = None
        diagnostic_decision: CognitiveDecision | None = None
        proposed_plan: StrategicPlan | None = None
        status = "completed"
        diagnostic_type = "ProviderFailure"
        diagnostic_fields: list[str] = []
        diagnostic_reason_code: str | None = None
        try:
            if planned_action is not None and active_plan is not None:
                decision = CognitiveDecision(
                    objective=active_plan.objective,
                    declared_intention=active_plan.declared_intention,
                    action={"kind": planned_action["kind"],
                            "parameters": planned_action["parameters"]},
                operational_rationale=None,
                )
            else:
                if self.inference_reserver is not None and not await self.inference_reserver():
                    exhausted = base.model_copy(update={
                        "completed_at": datetime.now(UTC),
                        "status": "budget_exhausted",
                        "result_error_code": "inference_budget_exhausted",
                        "result_error": "Limite persistente de inferências atingido; nenhuma chamada foi feita.",
                        "simulation_time": self._clock_snapshot(),
                    })
                    await self.memory.save_cognitive_cycle(exhausted)
                    self._publish("cycle.completed", exhausted, {
                        "cycle_id": str(cycle_id), "status": exhausted.status,
                        "stop_reason": "inference_budget_exhausted",
                    })
                    return exhausted
                self._model_calls += 1
                bind_cycle = getattr(self.provider, "bind_cycle", None)
                if bind_cycle is not None:
                    bind_cycle(str(cycle_id))
                inference_started = time.perf_counter()
                self._publish("cognition.inference.started", base, {"cycle_id": str(cycle_id)})
                try:
                    completion = await self.provider.complete(prompt)
                except asyncio.CancelledError:
                    self._publish("cognition.inference.finished", base, {
                        "cycle_id": str(cycle_id), "status": "interrupted",
                        "elapsed_ms": round((time.perf_counter() - inference_started) * 1000),
                    })
                    raise
                except Exception as exc:
                    self._publish("cognition.inference.finished", base, {
                        "cycle_id": str(cycle_id),
                        "status": "blocked" if isinstance(exc, RealExecutionBlocked) else "provider_error",
                        "elapsed_ms": round((time.perf_counter() - inference_started) * 1000),
                        "error_type": getattr(self.provider, "last_error_type", None) or type(exc).__name__,
                        "error_stage": getattr(self.provider, "last_error_stage", None),
                    })
                    raise
                self._publish("cognition.inference.finished", base, {
                    "cycle_id": str(cycle_id), "status": "response_received",
                    "elapsed_ms": round((time.perf_counter() - inference_started) * 1000),
                })
                decision = CognitiveDecision.model_validate_json(completion.final_response)
                diagnostic_decision = decision
                if decision.strategy is not None:
                    decision, proposed_plan = _resolve_high_level_decision(
                        decision, options=availability_payload, tick=state.tick,
                        provider_id=getattr(self.provider, "provider_id", type(self.provider).__name__),
                        cycle_id=cycle_id, goal_kind=motivation_kind,
                        fox_heading_degrees=state.fox_heading_degrees,
                        visible_resources=state.resources,
                        continuous_rest=self.world.physiology_contract_version == 3,
                        activity_start_elapsed_us=(self._simulation_clock.elapsed_us
                                                   if self._simulation_clock is not None else 0),
                        continuous_rest_energy_start=(self.world._biology_v2.energy
                                                      if self.world._biology_v2 is not None else None),
                    )
                else:
                    proposed_plan = _build_strategic_plan(
                        decision, tick=state.tick, options=availability_payload,
                        provider_id=getattr(self.provider, "provider_id", type(self.provider).__name__),
                        cycle_id=cycle_id, goal_kind=motivation_kind,
                        visible_resources=state.resources,
                    )
        except asyncio.CancelledError:
            base.status = "interrupted"
            base.completed_at = datetime.now(UTC)
            base.result_error = "Ciclo interrompido antes de iniciar uma ação."
            await self.memory.save_cognitive_cycle(base)
            raise
        except (ProviderRequestError, ProviderConfigurationError):
            status = "provider_error"
            provider_error_type = getattr(self.provider, "last_error_type", None)
            provider_error_stage = getattr(self.provider, "last_error_stage", None)
            diagnostic_type = (
                "ProviderTimeout" if provider_error_stage is not None
                or provider_error_type in {"APITimeoutError", "RequestDeadlineExceeded"}
                else "ProviderFailure"
            )
            if diagnostic_type == "ProviderTimeout":
                logger.warning("Ciclo cognitivo: timeout do provedor na etapa=%s; nenhuma decisão aceita.",
                               provider_error_stage or "requisição")
            else:
                logger.warning("Ciclo cognitivo: provedor indisponível; nenhuma decisão aceita.")
        except RealExecutionBlocked:
            decision = None
            proposed_plan = None
            if getattr(self.provider, "last_limit_reason", None):
                status = "budget_exhausted"
                diagnostic_type = "PersistentRealBudgetExceeded"
                logger.info("Ciclo cognitivo encerrado pelo limite do orçamento antes do transporte.")
            else:
                status = "provider_error"
                diagnostic_type = "RealExecutionBlocked"
                logger.warning("Ciclo cognitivo bloqueado pela autorização; nenhuma ação será executada.")
        except (ValidationError, ValueError, TypeError) as exc:
            diagnostic_decision = decision
            decision = None
            proposed_plan = None
            status = "invalid_response"
            diagnostic_type = (
                "StrategicPlanValidationError" if isinstance(exc, StrategicPlanValidationError)
                else "CognitiveDecisionValidationError" if isinstance(exc, ValidationError)
                else "InvalidDecisionType" if isinstance(exc, TypeError)
                else "InvalidCognitiveDecision"
            )
            fields: list[str] = []
            if isinstance(exc, StrategicPlanValidationError):
                diagnostic_reason_code = str(exc)
            if isinstance(exc, ValidationError):
                fields = sorted({
                    ".".join(str(part) for part in item.get("loc", ()))[:120]
                    for item in exc.errors(include_url=False)
                })[:16]
            diagnostic_fields = fields
            mark_invalid = getattr(self.provider, "mark_decision_invalid", None)
            if mark_invalid is not None:
                await mark_invalid(error_type=diagnostic_type)
            logger.warning("Ciclo cognitivo: resposta inválida (%s).", diagnostic_type)
        except Exception as exc:
            decision = None
            proposed_plan = None
            status = "provider_error"
            diagnostic_type = "ProviderFailure"
            logger.warning("Ciclo cognitivo: falha no provedor (type=%s); nenhuma decisão aceita.",
                           type(exc).__name__)

        if decision is None and (not self.execute_fallback_on_error or status == "budget_exhausted"):
            final = base.model_copy(update={
                "completed_at": datetime.now(UTC), "status": status,
                "provider_latency_ms": (None if status == "budget_exhausted"
                                        else getattr(self.provider, "last_latency_ms", None)),
                "token_usage": (None if status == "budget_exhausted"
                                else getattr(self.provider, "last_token_usage", None)),
                "finish_reason": (None if status == "budget_exhausted"
                                  else getattr(self.provider, "last_finish_reason", None)),
                "validation_error_type": (
                    None if status == "budget_exhausted" else
                    getattr(self.provider, "last_validation_error_type", None) or diagnostic_type
                ),
                "validation_fields": ([] if status == "budget_exhausted" else
                                      getattr(self.provider, "last_validation_fields", None) or diagnostic_fields),
                "response_length": (None if status == "budget_exhausted"
                                    else getattr(self.provider, "last_response_length", None)),
                "provider_error_type": (None if status == "budget_exhausted"
                                        else getattr(self.provider, "last_error_type", None)),
                "provider_error_stage": (None if status == "budget_exhausted"
                                         else getattr(self.provider, "last_error_stage", None)),
                "reasoning_content_present": (None if status == "budget_exhausted"
                                              else getattr(self.provider, "last_reasoning_content_present", None)),
                "sanitized_final_response_excerpt": (
                    None if status == "budget_exhausted" else
                    getattr(self.provider, "last_sanitized_final_response_excerpt", None)
                ),
                "result_error": (
                    "Limite de orçamento real atingido antes do transporte; nenhuma chamada ou ação foi executada."
                    if status == "budget_exhausted"
                    else _provider_failure_message(
                        getattr(self.provider, "last_error_type", None),
                        getattr(self.provider, "last_error_stage", None),
                    )
                    if status == "provider_error"
                    else _invalid_decision_message(
                        getattr(self.provider, "last_validation_error_type", None) or diagnostic_type,
                        getattr(self.provider, "last_validation_fields", None) or diagnostic_fields,
                        diagnostic_reason_code,
                    )
                ),
                "result_error_code": (
                    "real_provider_budget_exhausted" if status == "budget_exhausted"
                    else "provider_timeout" if status == "provider_error" and diagnostic_type == "ProviderTimeout"
                    else "provider_unavailable" if status == "provider_error"
                    else getattr(self.provider, "last_validation_error_type", None) or diagnostic_type
                ),
                "validation_reason_code": diagnostic_reason_code,
                "decision_diagnostics": _decision_diagnostics(
                    self.provider, availability_payload,
                    reason_code=diagnostic_reason_code, fields=diagnostic_fields,
                    decision=diagnostic_decision,
                ),
            })
            await self.memory.save_cognitive_cycle(final)
            self._publish("cycle.completed", final, {
                "cycle_id": str(final.cycle_id), "status": final.status,
                "provider_latency_ms": final.provider_latency_ms,
                "token_usage": final.token_usage,
            })
            logger.warning("Ciclo cognitivo encerrado sem ação status=%s", status)
            return final

        action_request: dict[str, object]
        action_id = uuid4()
        if decision is None:
            action_request = WaitActionRequest(id=action_id, kind="wait").model_dump(mode="json")
        else:
            action_request = {
                "id": str(action_id), "kind": decision.action.kind,
                "parameters": decision.action.parameters,
            }
            signature = json.dumps(action_request | {"id": None}, sort_keys=True, separators=(",", ":"))
            parameter_fields = _action_parameter_errors(
                decision.action.kind, decision.action.parameters,
            ) if decision.action.kind in _ALLOWED_ACTIONS else []
            action_available = _decision_action_is_available(
                decision.action.kind, decision.action.parameters, availability_payload
            )
            if (decision.action.kind not in _ALLOWED_ACTIONS
                    or signature in self._rejected_actions or not action_available):
                if decision.action.kind not in _ALLOWED_ACTIONS:
                    reason = "Ação desconhecida. Nenhuma ação foi executada."
                    error_code = ActionErrorCode.UNKNOWN_ACTION.value
                    diagnostic_type = "UnknownAction"
                elif signature in self._rejected_actions:
                    reason = "Ação repetida anteriormente rejeitada. Nenhuma ação foi executada."
                    error_code = "previously_rejected"
                    diagnostic_type = "PreviouslyRejectedAction"
                elif parameter_fields:
                    reason = "Parâmetros da ação incompatíveis com o contrato. Nenhuma ação foi executada."
                    error_code = ActionErrorCode.INVALID_PARAMETERS.value
                    diagnostic_type = "ActionParametersValidationError"
                else:
                    reason = "Ação indisponível no estado perceptível atual. Nenhuma ação foi executada."
                    error_code = ActionErrorCode.ACTION_NOT_AVAILABLE.value
                    diagnostic_type = "ActionNotAvailable"
                mark_invalid = getattr(self.provider, "mark_decision_invalid", None)
                if mark_invalid is not None:
                    await mark_invalid(error_type=diagnostic_type)
                rejected = base.model_copy(update={
                    "completed_at": datetime.now(UTC), "status": "rejected",
                    "objective": decision.objective, "action_kind": decision.action.kind,
                    "action_parameters": decision.action.parameters,
                    "action_available_at_decision": False,
                    "operational_rationale": decision.operational_rationale,
                    "result_status": (
                        ActionStatus.REJECTED.value if decision.action.kind in _ALLOWED_ACTIONS else None
                    ),
                    "result_error": reason,
                    "result_error_code": error_code,
                    "replanning_required": True,
                    "provider_latency_ms": getattr(self.provider, "last_latency_ms", None),
                    "token_usage": getattr(self.provider, "last_token_usage", None),
                    "finish_reason": getattr(self.provider, "last_finish_reason", None),
                    "validation_error_type": diagnostic_type,
                    "validation_fields": parameter_fields,
                    "response_length": getattr(self.provider, "last_response_length", None),
                    "reasoning_content_present": getattr(self.provider, "last_reasoning_content_present", None),
                    "sanitized_final_response_excerpt": getattr(
                        self.provider, "last_sanitized_final_response_excerpt", None
                    ),
                    "decision_diagnostics": _decision_diagnostics(
                        self.provider, availability_payload, reason_code=error_code,
                        fields=parameter_fields, decision=decision,
                    ),
                    "simulation_time": self._clock_snapshot(),
                })
                await self.memory.save_cognitive_cycle(rejected)
                await self._consolidate_cycle(rejected)
                self._publish("action.rejected", rejected, {
                    "cycle_id": str(cycle_id), "objective": decision.objective,
                    "action": action_request, "reason": reason, "error_code": error_code,
                    "simulation_time": self._clock_snapshot(),
                })
                self._publish("cycle.completed", rejected, {
                    "cycle_id": str(cycle_id), "status": rejected.status,
                })
                return rejected

        if self.action_admission is not None and not await self.action_admission(
            str(action_request["kind"]), dict(action_request.get("parameters", {})),
        ):
            limited = base.model_copy(update={
                "completed_at": datetime.now(UTC), "status": "budget_exhausted",
                "objective": decision.objective if decision else active_plan.objective,
                "action_kind": str(action_request["kind"]),
                "action_parameters": action_request.get("parameters", {}),
                "action_available_at_decision": True,
                "operational_rationale": (
                    decision.operational_rationale if decision and planned_action is None else None
                ),
                "result_error_code": "simulation_time_limit",
                "result_error": "Limite de tempo simulado atingido; a ação não foi iniciada.",
                "simulation_time": self._clock_snapshot(),
            })
            await self.memory.save_cognitive_cycle(limited)
            self._publish("cycle.completed", limited, {
                "cycle_id": str(cycle_id), "status": limited.status,
                "stop_reason": "simulation_time_limit",
            })
            return limited

        intent = base.model_copy(update={
            "action_id": action_id, "status": "execution_started",
            "objective": decision.objective if decision else goal,
            "declared_intention": (
                decision.declared_intention if decision and planned_action is None
                else active_plan.declared_intention if active_plan else None
            ),
            "declared_intention_source": (
                "provider" if decision and planned_action is None and decision.declared_intention
                else "active_plan" if active_plan and active_plan.declared_intention else None
            ),
            "action_kind": str(action_request["kind"]),
            "action_parameters": action_request.get("parameters", {}),
            "action_available_at_decision": _decision_action_is_available(
                decision.action.kind if decision else "wait",
                action_request.get("parameters", {}), availability_payload,
            ),
            "operational_rationale": (
                decision.operational_rationale if decision and planned_action is None else None
            ),
            "hypothesis_statement": (decision.hypothesis.statement
                                     if decision and decision.hypothesis else None),
            "strategic_plan_id": (active_plan.plan_id if planned_action is not None and active_plan
                                  else proposed_plan.plan_id if proposed_plan else None),
            "strategic_plan_step": (active_plan.index if planned_action is not None and active_plan
                                    else proposed_plan.index if proposed_plan else None),
            "strategic_plan_status": "active" if (planned_action is not None or proposed_plan) else None,
            "provider_latency_ms": getattr(self.provider, "last_latency_ms", None),
            "token_usage": getattr(self.provider, "last_token_usage", None),
            "finish_reason": getattr(self.provider, "last_finish_reason", None),
            "validation_error_type": (
                getattr(self.provider, "last_validation_error_type", None)
                or (diagnostic_type if status == "invalid_response" else None)
            ),
            "validation_fields": getattr(self.provider, "last_validation_fields", None) or diagnostic_fields,
            "validation_reason_code": diagnostic_reason_code,
            "response_length": getattr(self.provider, "last_response_length", None),
            "reasoning_content_present": getattr(self.provider, "last_reasoning_content_present", None),
            "provider_error_type": getattr(self.provider, "last_error_type", None),
            "provider_error_stage": getattr(self.provider, "last_error_stage", None),
        })
        if proposed_plan is not None:
            proposed_plan = StrategicPlan.model_validate(await self.memory.save_strategic_plan(
                proposed_plan, replace_active=active_plan is not None and active_plan.status == "active"
            ))
        # If this commit fails, no world mutation has happened.
        await self.memory.save_cognitive_cycle(intent)
        self._publish("decision.accepted", intent, {
            "cycle_id": str(cycle_id), "objective": intent.objective,
            "active_goal": intent.active_goal,
            "declared_intention": intent.declared_intention,
            "declared_intention_source": intent.declared_intention_source,
            "simulation_time": intent.simulation_time,
            "action": {"id": str(action_id), "kind": intent.action_kind,
                       "parameters": intent.action_parameters},
            "operational_rationale": intent.operational_rationale,
            "hypothesis": ({"statement": intent.hypothesis_statement, "status": "pending"}
                           if intent.hypothesis_statement else None),
            "memories_used": intent.memories_used,
        })
        self._publish("action.started", intent, {
            "cycle_id": str(cycle_id), "action_id": str(action_id),
            "kind": intent.action_kind, "parameters": intent.action_parameters,
            "simulation_time": self._clock_snapshot(),
        })

        try:
            known_destinations = {
                place["object_id"]: WorldPosition(x=place["x"], y=place["y"])
                for place in spatial_context["known_places"]
            }
            known_destinations.update({
                f"visited-{int(place['tick'])}-{round(float(place['x']) * 1000)}-{round(float(place['y']) * 1000)}":
                    WorldPosition(x=place["x"], y=place["y"])
                for place in spatial_context["visited_positions"]
            })
            result = self.world.execute(action_request, known_destinations=known_destinations)
        except Exception:
            self._recovery_required = True
            logger.error("Falha durante execução (tipo desconhecido); ciclo mantido como intent.")
            raise
        final = intent.model_copy(update={
            "completed_at": datetime.now(UTC), "status": status,
            "result_status": result.status.value, "result_error": result.error,
            "result_error_code": result.error_code.value if result.error_code else None,
            "replanning_required": result.status == ActionStatus.REJECTED,
            "discoveries": [d.model_dump(mode="json") for d in result.discoveries],
            "result_perception": result.state,
            "biological_transition": result.biological_transition,
        })
        temporal_commit: dict[str, object] | None = None
        temporal_duration_us: int | None = None
        if result.status in {ActionStatus.SUCCEEDED, ActionStatus.FAILED} and self._simulation_clock is not None:
            temporal_parameters = dict(action_request.get("parameters", {}))
            if final.action_kind == "approach" and result.state is not None:
                temporal_parameters = {"distance_m": math.hypot(
                    result.state.fox_position.x - state.fox_position.x,
                    result.state.fox_position.y - state.fox_position.y,
                )}
            activity_plan = active_plan if planned_action is not None else proposed_plan
            starting_continuous_rest = (
                self.world.physiology_contract_version == 3
                and final.action_kind == "rest"
                and activity_plan is not None
                and activity_plan.provenance.get("activity_contract") == "rest-progress-v1"
            )
            temporal_duration_us = (0 if starting_continuous_rest else
                                    self._simulation_clock.duration_policy.duration_for(
                                        str(final.action_kind), temporal_parameters,
                                    ))
            next_clock = self._simulation_clock.advance(temporal_duration_us)
            temporal_commit = next_clock.to_dict()
            final.simulation_time = next_clock.snapshot(
                revision=self._clock_revision + 1, last_action_id=str(action_id),
                last_cycle_id=str(cycle_id), last_action_duration_us=temporal_duration_us,
            )
            if self.world.physiology_contract_version in {2, 3}:
                distance_m = 0.0
                if final.action_kind == "approach" and result.state is not None:
                    distance_m = math.hypot(
                        result.state.fox_position.x - state.fox_position.x,
                        result.state.fox_position.y - state.fox_position.y,
                    )
                result = self.world.apply_authoritative_biology_result(
                    result,
                    kind=str(final.action_kind),
                    action_id=str(action_id),
                    sequence=(self.world._biology_v2.transition_sequence + 1
                              if self.world._biology_v2 is not None else self._clock_revision + 1),
                    duration_us=temporal_duration_us,
                    distance_m=distance_m,
                )
                final.result_perception = result.state
                final.biological_transition = result.biological_transition
        elif self._simulation_clock is not None:
            final.simulation_time = self._clock_snapshot()
        if status == "completed" and result.status == ActionStatus.REJECTED:
            final.status = "rejected"
        if result.status == ActionStatus.REJECTED and decision:
            self._rejected_actions.add(json.dumps(
                {"kind": decision.action.kind, "parameters": decision.action.parameters},
                sort_keys=True, separators=(",", ":"),
            ))
        plan_after: StrategicPlan | None = None
        plan_being_executed = active_plan if planned_action is not None else proposed_plan
        if plan_being_executed is not None and plan_being_executed.status == "active":
            updated_at_tick = result.state.tick if result.state is not None else state.tick
            is_continuous_rest = (
                plan_being_executed.provenance.get("activity_contract") == "rest-progress-v1"
                and final.action_kind == "rest"
                and result.status == ActionStatus.SUCCEEDED
            )
            if is_continuous_rest:
                next_index = plan_being_executed.index
                next_status = "active"
                event = "updated"
                details = "Repouso contínuo persistente iniciado; avanço temporal em intervalos autoritativos."
            elif result.status == ActionStatus.SUCCEEDED:
                next_index = plan_being_executed.index + 1
                next_status = ("completed" if next_index == len(plan_being_executed.actions)
                               else "active")
                event = "completed" if next_status == "completed" else "advanced"
                details = None
            elif result.status == ActionStatus.FAILED:
                next_index = plan_being_executed.index
                next_status = "failed"
                event = "failed"
                details = "Uma etapa terminou como falha autoritativa."
            else:
                next_index = plan_being_executed.index
                next_status = "interrupted"
                event = "interrupted"
                details = f"A etapa terminou com resultado {result.status.value}."
            plan_after = StrategicPlan.model_validate(plan_being_executed.model_copy(update={
                "index": next_index,
                "actions_executed": (plan_being_executed.actions_executed + 1
                                     if result.status == ActionStatus.SUCCEEDED and not is_continuous_rest
                                     else plan_being_executed.actions_executed),
                "status": next_status, "updated_tick": updated_at_tick,
                "history": [*plan_being_executed.history, StrategicPlanHistoryEntry(
                    tick=updated_at_tick, event=event, index=next_index, details=details,
                )][-100:],
            }))
            final.strategic_plan_id = plan_after.plan_id
            final.strategic_plan_step = plan_after.index
            final.strategic_plan_status = plan_after.status
        try:
            if (result.status == ActionStatus.SUCCEEDED
                    or (result.status == ActionStatus.FAILED and temporal_commit is not None)):
                # Event/discovery/memory rows and final cycle payload share one SQLite transaction.
                await self.memory.record_action_result(
                    result, cycle_id=str(cycle_id), cycle_record=final,
                    simulation_time_after=temporal_commit,
                    simulation_time_before_us=(self._simulation_clock.elapsed_us
                                               if temporal_commit is not None else None),
                    simulation_time_duration_us=temporal_duration_us,
                    simulation_time_revision=(self._clock_revision if temporal_commit is not None else None),
                    world_checkpoint=(self.world.checkpoint_payload()
                                     if temporal_commit is not None else None),
                    world_checkpoint_revision=(self._clock_revision + 1
                                               if temporal_commit is not None else None),
                    world_content_hash=(self.world.content_fingerprint()
                                        if temporal_commit is not None else None),
                    strategic_plan_after=(plan_after if result.status != ActionStatus.REJECTED else None),
                )
            else:
                await self.memory.save_cognitive_cycle(final)
                if plan_after is not None:
                    await self.memory.save_strategic_plan(plan_after)
        except asyncio.CancelledError:
            self._recovery_required = True
            logger.error("Ciclo cancelado durante o commit; execução não será repetida nesta sessão.")
            raise
        except MemoryStoreError:
            self._recovery_required = True
            logger.error("Falha de commit após ação; sessão bloqueada para evitar repetição.")
            raise

        if temporal_commit is not None:
            self._simulation_clock = SimulationClock.from_dict(temporal_commit)
            self._clock_revision += 1
            self._clock_last_action_id = str(action_id)
            self._clock_last_cycle_id = str(cycle_id)
            self._clock_last_duration_us = int(temporal_duration_us or 0)

        if decision and decision.hypothesis:
            evidence_event = next((
                event.event_id for event in result.events
                if any(d.object_ref.object_id == decision.hypothesis.object_id
                       for d in result.discoveries)
            ), None)
            belief = await self.memory.add_hypothesis(
                decision.hypothesis.statement, decision.hypothesis.confidence,
                object_id=decision.hypothesis.object_id, evidence_event_id=evidence_event,
            )
            final.hypothesis_id = belief.memory_id
            await self.memory.save_cognitive_cycle(final)

        logger.info(
            "Ciclo cognitivo concluído",
            extra={"structured_data": {
                "cycle_id": str(final.cycle_id), "status": final.status,
                "perception_tick": final.perception_tick,
                "visible_object_ids": [x.object_ref.object_id for x in state.visible_objects],
                "memories_used": final.memories_used, "objective": final.objective,
                "hypothesis": final.hypothesis_statement,
                "action": {"kind": final.action_kind, "parameters": final.action_parameters},
                "operational_rationale": final.operational_rationale,
                "result_status": final.result_status, "discoveries": final.discoveries,
                "provider_latency_ms": final.provider_latency_ms, "token_usage": final.token_usage,
            }},
        )
        if result.status == ActionStatus.REJECTED:
            self._publish("action.rejected", final, {
                "cycle_id": str(cycle_id), "action_id": str(action_id),
                "kind": final.action_kind, "parameters": final.action_parameters,
                "reason": final.result_error, "error_code": final.result_error_code,
                "simulation_time": final.simulation_time,
            })
        else:
            movement_path = [
                {"from": item.data.get("from"), "to": item.data.get("to")}
                for item in result.events
                if item.kind == "approach"
                and isinstance(item.data.get("from"), dict)
                and isinstance(item.data.get("to"), dict)
            ]
            self._publish("action.completed", final, {
                "cycle_id": str(cycle_id), "action_id": str(action_id),
                "kind": final.action_kind, "status": final.result_status,
                "activity_continues": bool(
                    plan_after is not None and plan_after.status == "active"
                    and plan_after.provenance.get("activity_contract") == "rest-progress-v1"
                ),
                "movement_path": movement_path,
                "result_perception": (final.result_perception.model_dump(mode="json")
                                      if final.result_perception else None),
                "simulation_time": final.simulation_time,
            })
            for environment_event in result.events:
                self._publish("environment." + environment_event.kind, final, {
                    "cycle_id": str(cycle_id),
                    "event": environment_event.model_dump(mode="json"),
                    "biological_transition": result.biological_transition,
                })
            if result.state is not None:
                updated_spatial, _ = await self.memory.spatial_context(
                    self.world.environment_id, current_tick=result.state.tick,
                    current_x=result.state.fox_position.x, current_y=result.state.fox_position.y,
                    motivation=(final.post_action_goal or final.active_goal or {}).get("goal_type"),
                    limit=100, max_age_ticks=self.settings.cognition_spatial_stale_after_ticks,
                )
                final.spatial_context = updated_spatial
                self._publish("spatial.updated", final, {
                    "cycle_id": str(cycle_id), "spatial": updated_spatial,
                })
            for discovery in final.discoveries:
                self._publish("discovery.recorded", final, {
                    "cycle_id": str(cycle_id), "discovery": discovery,
                })
        if (result.status == ActionStatus.SUCCEEDED and result.state is not None
                and result.state.biology is not None):
            try:
                completed = await self._complete_satisfied_goal(
                    result.state, result.discoveries, tick=result.state.tick,
                )
                if completed is not None:
                    final.goal_transitions.append(completed)
                    self._publish("goal.transitioned", final, completed)
                post_goal, post_motivations, post_transitions = await self._evaluate_motivation(
                    result.state,
                    evidence=Evidence(discovery_ids=frozenset(
                        str(item.discovery_id) for item in result.discoveries
                    )),
                )
                final.post_action_goal = post_goal
                final.post_action_motivations = post_motivations
                final.post_action_evaluated = True
                final.goal_transitions.extend(post_transitions)
                await self.memory.save_cognitive_cycle(final)
            except asyncio.CancelledError:
                self._recovery_required = True
                raise
            except Exception:
                self._recovery_required = True
                logger.error("Falha ao registrar reavaliação motivacional após ação; sessão bloqueada.")
                raise
        await self._consolidate_cycle(final)
        self._publish("cycle.completed", final, {
            "cycle_id": str(cycle_id), "status": final.status,
            "provider_latency_ms": final.provider_latency_ms,
            "token_usage": final.token_usage,
            "memories_used": final.memories_used,
        })
        return final

    async def _consolidate_cycle(self, cycle: CycleRecord) -> None:
        """Learn from committed outcomes; errors cannot replay the action or inference."""
        try:
            outcome = await self.memory.consolidate_persisted_cycle(
                str(cycle.cycle_id), experiment_id=self.experiment_id,
            )
            cycle.learning_classification = outcome["classification"]
            cycle.learning_updates = outcome["updates"]
            await self.memory.save_cognitive_cycle(cycle)
        except asyncio.CancelledError:
            cycle.learning_classification = "consolidation_interrupted"
            try:
                await self.memory.save_cognitive_cycle(cycle)
            except Exception:
                logger.error("Learning interrupted after committed action; cycle remains finalized.")
            raise
        except Exception as exc:
            cycle.learning_classification = "consolidation_error"
            cycle.learning_updates = []
            logger.error("Learning consolidation failed after committed action (type=%s); no replay.",
                         type(exc).__name__)
            try:
                await self.memory.save_cognitive_cycle(cycle)
            except Exception:
                logger.error("Cycle result remains persisted; learning status is unavailable.")
            return
        self._publish("learning.experience.recorded", cycle, {
            "cycle_id": str(cycle.cycle_id), "classification": cycle.learning_classification,
            "reason": outcome["reason"],
            "experience": {"action": cycle.action_kind,
                           "outcome": cycle.result_status or cycle.status,
                           "tick": cycle.perception_tick},
        })
        for update in cycle.learning_updates:
            self._publish(f"learning.knowledge.{update['transition']}", cycle, update)
        try:
            behavior = await self.memory.adapt_behavior_from_cycle(
                str(cycle.cycle_id), experiment_id=self.experiment_id,
            )
            cycle.behavior_profile = behavior["profile"]["compact"]
            cycle.behavior_updates = behavior["updates"]
            for update in cycle.behavior_updates:
                self._publish("behavior.trait.changed", cycle, {
                    "cycle_id": str(cycle.cycle_id), "change": update,
                    "profile": cycle.behavior_profile,
                })
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.error("Behavior profile update failed after committed cycle (type=%s); no replay.",
                         type(exc).__name__)

    async def _evaluate_motivation(
        self, state, *, evidence: Evidence,
    ) -> tuple[dict | None, list[dict], list[dict]]:
        """Persist a deterministic goal choice from only the current perception."""
        if state.biology is None:
            return await self.memory.current_goal_record(), [], []
        config = MotivationConfig()
        biology = self._biology_state(state.biology)
        current = await self.memory.current_goal_record()
        previous = None
        if current is not None:
            if current["origin"] == "internal":
                try:
                    kind = GoalKind(current["goal_type"])
                except ValueError:
                    kind = GoalKind.EXPLORATION
                previous = Goal(
                    current["goal_id"], kind, float(current["intensity"]),
                    float(current["priority"]), Lifecycle.ACTIVE,
                )
            else:
                previous = ExternalObjective(
                    current["goal_id"], float(current["intensity"]),
                    float(current["priority"]), Lifecycle.ACTIVE,
                )
        candidates = list(motivation_goals(biology, config, evidence))
        if isinstance(previous, Goal):
            candidates = [
                Goal(previous.id, item.kind, item.intensity, item.priority, Lifecycle.ACTIVE)
                if item.kind == previous.kind else item for item in candidates
            ]
        suspended_external = await self.memory.suspended_goal_record("external", "external")
        resumable = None
        if suspended_external is not None and not isinstance(previous, ExternalObjective):
            resumable = ExternalObjective(
                suspended_external["goal_id"], float(suspended_external["intensity"]),
                float(suspended_external["priority"]), Lifecycle.ACTIVE,
            )
        if isinstance(previous, ExternalObjective):
            candidates.append(previous)
        if resumable is not None and not isinstance(previous, ExternalObjective):
            candidates.append(resumable)
        chosen = select_goal(
            candidates, previous, hysteresis=config.hysteresis,
            critical_threshold=config.critical_threshold,
            critical_rest_threshold=config.critical_rest_threshold,
            critical_health_threshold=config.critical_health_threshold,
            state=biology,
        )
        if chosen is None:
            return current, [], []
        existing = current if current and current["goal_id"] == chosen.id else None
        suspended = None if existing else await self.memory.suspended_goal_record(
            chosen.kind.value if isinstance(chosen, Goal) else "external",
            "internal" if isinstance(chosen, Goal) else "external",
        )
        if isinstance(chosen, Goal):
            goal_type, origin = chosen.kind.value, "internal"
            objective = self._goal_objective(chosen.kind, config)
            satisfaction = self._goal_satisfaction(chosen.kind, config)
            reason = "deterministic motivation selection"
        else:
            goal_type, origin = "external", "external"
            source = existing or suspended or {}
            objective = source.get("objective", "")
            satisfaction = source.get("satisfaction", {})
            reason = "resumed external objective after critical need cleared"
        old_transitions = await self.memory.goal_transitions(limit=100)
        old_transition_ids = {item["transition_id"] for item in old_transitions}
        prior_status = "active" if existing else ("suspended" if suspended else "candidate")
        await self.memory.activate_cognitive_goal(
            goal_id=chosen.id, goal_type=goal_type, origin=origin,
            objective=objective, intensity=chosen.intensity, priority=chosen.priority,
            satisfaction=satisfaction, tick=state.tick, reason=reason,
            previous_status=prior_status,
        )
        transitions = await self.memory.goal_transitions(limit=100)
        delta = [
            item for item in transitions
            if item["transition_id"] not in old_transition_ids
        ]
        active = await self.memory.current_goal_record()
        snapshot = [{
            "kind": item.kind.value, "intensity": item.intensity,
            "priority": item.priority, "score": item.score,
            "critical": (
                item.kind in {GoalKind.HYDRATION, GoalKind.FEEDING}
                and item.intensity >= config.critical_threshold
            ) or (
                item.kind == GoalKind.REST
                and item.intensity >= config.critical_rest_threshold
            ) or (
                item.kind in {GoalKind.HYDRATION, GoalKind.FEEDING, GoalKind.REST}
                and biology.health <= config.critical_health_threshold
            ),
            "active": isinstance(chosen, Goal) and item.kind == chosen.kind,
        } for item in candidates if isinstance(item, Goal)]
        if isinstance(chosen, ExternalObjective):
            snapshot.append({
                "kind": "external", "intensity": chosen.intensity,
                "priority": chosen.priority, "score": chosen.score, "active": True,
            })
        for transition in delta:
            self._publish_session_event("goal.transitioned", transition)
        self._publish_session_event("motivation.assessed", {
            "active_goal": active, "motivations": snapshot, "tick": state.tick,
        })
        return active, snapshot, delta

    @staticmethod
    def _goal_objective(kind: GoalKind, config: MotivationConfig) -> str:
        return {
            GoalKind.HYDRATION: f"Encontrar e consumir água até a sede ficar em {config.hydration_satisfaction:g} ou menos.",
            GoalKind.FEEDING: f"Encontrar e consumir alimento até a fome ficar em {config.feeding_satisfaction:g} ou menos.",
            GoalKind.REST: f"Recuperar energia até {config.rest_satisfaction:g} ou mais.",
            GoalKind.EXPLORATION: "Explorar o ambiente perceptível e obter informações novas.",
        }[kind]

    @staticmethod
    def _biology_state(perception: dict) -> BiologyState:
        fields = {"health", "energy", "hunger", "thirst", "critical_need_ticks"}
        return BiologyState.model_validate({key: value for key, value in perception.items()
                                             if key in fields})

    @staticmethod
    def _goal_satisfaction(kind: GoalKind, config: MotivationConfig) -> dict:
        if kind == GoalKind.HYDRATION:
            return {"biology.thirst_lte": config.hydration_satisfaction}
        if kind == GoalKind.FEEDING:
            return {"biology.hunger_lte": config.feeding_satisfaction}
        if kind == GoalKind.REST:
            return {"biology.energy_gte": config.rest_satisfaction}
        return {"discovery_recorded": True}

    async def _complete_satisfied_goal(self, state, discoveries, *, tick: int) -> dict | None:
        current = await self.memory.current_goal_record()
        if current is None or current["origin"] != "internal" or state is None or state.biology is None:
            return None
        try:
            kind = GoalKind(current["goal_type"])
        except ValueError:
            return None
        goal = Goal(
            current["goal_id"], kind, float(current["intensity"]),
            float(current["priority"]), Lifecycle.ACTIVE,
        )
        biology = self._biology_state(state.biology)
        evidence = Evidence(discovery_ids=frozenset(str(item.discovery_id) for item in discoveries))
        if not satisfied(goal, biology, evidence):
            return None
        return await self.memory.finish_cognitive_goal(
            goal_id=goal.id, lifecycle="completed", reason="backend satisfaction condition met",
            evidence={
                "tick": tick, "biology": biology.model_dump(mode="json"),
                "discovery_ids": sorted(evidence.discovery_ids),
            }, tick=tick,
        )

    def _fit_context_prompt(self, context: dict, instruction: str) -> str:
        """Keep the prompt valid JSON while trimming only older, optional context."""
        limit = self.settings.cognition_context_max_chars
        trim_order = (
            "memory_summaries",
            "available_actions",
            "recent_experiences",
            "memory_context",
            "related_discoveries",
            "pending_hypotheses",
            "prior_action_results",
            "spatial_memory",
            "recent_biological_events",
            "learning",
        )
        while True:
            serialized = json.dumps(context, ensure_ascii=False, separators=(",", ":"))
            prompt = instruction + serialized
            if len(prompt) <= limit:
                return prompt
            for key in trim_order:
                values = context.get(key)
                if key == "available_actions" and isinstance(values, list):
                    unavailable = next((index for index in range(len(values) - 1, -1, -1)
                                        if values[index].get("available") is False), None)
                    if unavailable is not None:
                        values.pop(unavailable)
                        break
                    scans = [(index, value) for index, value in enumerate(values)
                             if value.get("scan") is True]
                    if len(scans) > 4:
                        values.pop(scans[-1][0])
                        break
                    exploration = [(index, value) for index, value in enumerate(values)
                                   if value.get("exploration") is True]
                    if len(exploration) > 1:
                        values.pop(exploration[-1][0])
                        break
                    continue
                if key == "recent_biological_events" and isinstance(values, list):
                    event = next((item for item in values
                                  if item.get("kind") == "resource.consumed"
                                  and item.get("payload", {}).get("transition")), None)
                    event = event or next((item for item in values
                                           if item.get("payload", {}).get("transition")), None)
                    transition = (event or {}).get("payload", {}).get("transition")
                    if transition:
                        event["payload"].pop("transition", None)
                        break
                if key == "learning" and isinstance(values, dict):
                    changed = False
                    for kind in ("procedural", "semantic"):
                        entries = values.get(kind)
                        if isinstance(entries, list) and entries:
                            detail = next((item for item in reversed(entries)
                                           if item.get("evidence_details")), None)
                            if detail is not None:
                                detail["evidence_details"] = []
                            else:
                                entries.pop()
                            changed = True
                            break
                    if changed:
                        break
                    continue
                if key == "spatial_memory" and isinstance(values, dict):
                    places = values.get("remembered_places_outside_current_perception")
                    if isinstance(places, list) and places:
                        places.pop()
                        break
                    continue
                minimum = 1 if key == "prior_action_results" else 0
                if key == "recent_biological_events" and isinstance(values, list):
                    # Current physiology and prior_action_results carry the latest state/result.
                    # Keep a direct biological consequence when available, but allow older
                    # redundant metabolism events to yield room to relevant learned knowledge.
                    minimum = 1
                if isinstance(values, list) and len(values) > minimum:
                    if key == "recent_biological_events":
                        removable = next((index for index in range(len(values) - 1, -1, -1)
                                          if values[index].get("kind") not in {"resource.consumed", "rest"}),
                                         len(values) - 1)
                        values.pop(removable)
                    else:
                        values.pop(0)
                    break
            else:
                required_chars = len(instruction) + len(json.dumps(
                    {key: context.get(key) for key in ("perception", "available_actions")},
                    ensure_ascii=False, separators=(",", ":"),
                ))
                raise ValueError(
                    "Current perception and available-action context exceed "
                    "cognition_context_max_chars; refusing to send truncated JSON "
                    f"(minimum core {required_chars}, current {len(prompt)}, configured {limit})."
                )
