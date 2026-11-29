"""Bounded cognitive execution with durable intent and cycle/action audit linkage."""

import asyncio
import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from pydantic import ValidationError

from app.cognition.models import CognitiveDecision, CycleRecord
from app.cognition.motivation import (
    Evidence, ExternalObjective, Goal, GoalKind, Lifecycle, MotivationConfig,
    motivation_goals, satisfied, select_goal,
)
from app.config import Settings
from app.memory.sqlite_store import MemoryStoreError, SQLiteMemoryStore
from app.memory.learning import build_learning_context
from app.providers.base import AIProvider
from app.providers.nvidia_nim import ProviderConfigurationError, ProviderRequestError
from app.schemas.contracts import ActionErrorCode, ActionStatus, WaitActionRequest, WorldPosition
from app.simulation.biology import BiologyState
from app.simulation.world import SimulationWorld

logger = logging.getLogger(__name__)
_ALLOWED_ACTIONS = {"observe", "inspect", "approach", "wait", "drink", "eat", "rest"}


def _decision_action_is_available(
    kind: str, parameters: object, options: list[dict[str, object]]
) -> bool:
    if not isinstance(parameters, dict):
        return False
    target = parameters.get("target")
    target_id = target.get("object_id") if isinstance(target, dict) else None
    position = parameters.get("position")
    memory_object_id = parameters.get("memory_object_id")
    return any(
        option.get("available") is True
        and option.get("kind") == kind
        and (option.get("target") or {}).get("object_id") == target_id
        and option.get("position") == position
        and option.get("memory_object_id") == memory_object_id
        for option in options
        if isinstance(option.get("target") or {}, dict)
    )


class CognitiveOrchestrator:
    def __init__(
        self, world: SimulationWorld, memory: SQLiteMemoryStore, provider: AIProvider,
        settings: Settings, *, experiment_id: str | None = None,
        execute_fallback_on_error: bool = True,
        event_publisher: Callable[[str, str, dict[str, object]], object] | None = None,
        persist_provider_context: bool = False,
        context_guidance: str | None = None,
    ) -> None:
        self.world = world
        self.memory = memory
        self.provider = provider
        self.settings = settings
        self.experiment_id = experiment_id
        self.execute_fallback_on_error = execute_fallback_on_error
        self.event_publisher = event_publisher
        self.persist_provider_context = persist_provider_context
        self.context_guidance = context_guidance
        self._model_calls = 0
        self._rejected_actions: set[str] = set()
        self._execution_lock = asyncio.Lock()
        self._recovery_required = False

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
                include={"kind", "target", "position", "memory_object_id", "available",
                         "distance_m", "required_reach_m", "reason_code"},
            )
            for item in action_availability
        ]
        currently_visible = {obj.object_ref.object_id for obj in state.visible_objects}
        for place in spatial_context["known_places"]:
            if place["object_id"] in currently_visible or place["object_id"] == "fox-01":
                continue
            dx, dy = place["x"] - state.fox_position.x, place["y"] - state.fox_position.y
            distance = (dx * dx + dy * dy) ** 0.5
            if distance <= 1e-6:
                continue
            step = min(self.world.navigation_step_m, distance)
            availability_payload.append({
                "kind": "approach", "target": None,
                "position": {"x": state.fox_position.x + dx * step / distance,
                             "y": state.fox_position.y + dy * step / distance},
                "memory_object_id": place["object_id"], "available": True,
                "distance_m": distance, "required_reach_m": None, "reason_code": None,
                "remembered": True, "stale": place["stale"],
            })
        for waypoint in self.world.exploration_waypoints():
            position = waypoint.model_dump(mode="json")
            availability_payload.append({
                "kind": "approach", "target": None, "position": position,
                "memory_object_id": None, "available": True, "distance_m": self.world.navigation_step_m,
                "required_reach_m": None, "reason_code": None, "exploration": True,
            })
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
        prior_action_results = [
            {
                "cycle_id": str(item.cycle_id), "objective": item.objective,
                "action": {"kind": item.action_kind, "parameters": item.action_parameters},
                "status": item.result_status or item.status,
                "error_code": item.result_error_code, "result": item.result_error,
                "biological_transition": item.biological_transition,
                "result_perception": (
                    {
                        "tick": item.result_perception.tick,
                        "fox_position": item.result_perception.fox_position.model_dump(mode="json"),
                        "visible_objects": [
                            {"object_id": obj.object_ref.object_id, "distance_m": obj.distance_m}
                            for obj in item.result_perception.visible_objects
                        ],
                    }
                    if item.result_perception is not None else None
                ),
                "discoveries": [
                    {"object_id": discovery.get("object_ref", {}).get("object_id"),
                     "property": discovery.get("property", {}).get("description")}
                    for discovery in item.discoveries
                ],
            }
            for item in recent_cycles
            if item.status not in {"started", "execution_started"}
        ]
        remembered_places = []
        for place in spatial_context["known_places"]:
            if place["object_id"] in currently_visible:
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
        context = {
            "perception": state.model_dump(mode="json"),
            "behavior_profile": behavior_compact,
            "behavior_profile_note": "persistent computational tendencies; they inform strategy but do not prescribe actions",
            "goal": goal,
            "active_goal": active_goal,
            "motivations": motivation_snapshot,
            "recent_experiences": [x.content for x in episodes],
            "recent_biological_events": biological_events,
            "related_discoveries": [x.discovery.model_dump(mode="json") for x in discoveries],
            "pending_hypotheses": [x.statement for x in hypotheses],
            "available_actions": availability_payload,
            "previously_rejected_actions": rejected_action_history,
            "prior_action_results": prior_action_results,
            "memory_context": memory_context,
            "memory_summaries": memory_summaries,
            "learning": learning_context,
            "spatial_memory": {
                "environment_id": self.world.environment_id,
                "remembered_places_outside_current_perception": remembered_places,
            },
        }
        if self.context_guidance:
            context["experiment_guidance"] = self.context_guidance
        instruction = (
            "Retorne exatamente um objeto JSON, sem Markdown, com estes campos: "
            '"objective" (string), "action" (objeto com "kind" e "parameters"), '
            '"operational_rationale" (string) e "hypothesis" (null ou objeto com '
            '"statement" string, "confidence" número de 0 a 1, "object_id" string ou null). '
            "Não acrescente outros campos. Escolha somente uma opção de available_actions marcada "
            '"available":true e use exatamente seu kind e target. Opções indisponíveis não podem '
            "ser executadas. Se o objetivo exigir uma ação indisponível, escolha por conta própria "
            "uma ação intermediária disponível, por exemplo approach a um alvo visível antes de "
            "inspect. Considere distance_m e required_reach_m; não repita uma ação rejeitada sem "
            "mudança observável. Considere prior_action_results. Não invente alvos. "
            "kind deve corresponder exatamente às opções disponíveis, incluindo ações biológicas quando habilitadas. "
            "inspect exige parameters.target.object_id de um objeto visível; approach exige "
            "parameters.target.object_id visível, uma opção disponível de navegação lembrada "
            "com position/memory_object_id correspondentes, ou uma opção disponível marcada "
            "exploration; não invente coordenadas; "
            "observe aceita target.object_id visível ou parâmetros vazios; wait aceita ticks "
            "inteiro de 1 a 100. A percepção pode incluir estado fisiológico e recursos visíveis; "
            "trate medidas fisiológicas como estados internos simulados, não emoções. Não invente "
            "recursos ou localizações ocultas. Escolha um objetivo curto e uma única ação. Não afirme fatos "
            "além da percepção/evidências; hipótese não é fato. Motivações e prioridades "
            "descrevem necessidades e objetivos, mas não determinam a ação; escolha por conta "
            "própria uma estratégia disponível e segura.\nCONTEXTO:\n"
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
            provider_id=getattr(self.provider, "provider_id", type(self.provider).__name__),
            memories_used=memories_used, memory_summaries=memory_summaries,
            memory_context=memory_context,
            provider_context=provider_context,
            experiment_id=self.experiment_id,
            action_availability=availability_payload,
            rejected_action_history=rejected_action_history,
            active_goal=active_goal,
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
        status = "completed"
        try:
            self._model_calls += 1
            bind_cycle = getattr(self.provider, "bind_cycle", None)
            if bind_cycle is not None:
                bind_cycle(str(cycle_id))
            completion = await self.provider.complete(prompt)
            decision = CognitiveDecision.model_validate_json(completion.final_response)
        except asyncio.CancelledError:
            base.status = "interrupted"
            base.completed_at = datetime.now(UTC)
            base.result_error = "Ciclo interrompido antes de iniciar uma ação."
            await self.memory.save_cognitive_cycle(base)
            raise
        except (ProviderRequestError, ProviderConfigurationError):
            status = "provider_error"
            logger.warning("Ciclo cognitivo: provedor indisponível; fallback wait.")
        except (ValidationError, ValueError, TypeError) as exc:
            status = "invalid_response"
            if isinstance(exc, ValidationError):
                if hasattr(self.provider, "last_validation_error_type") and self.provider.last_validation_error_type is None:
                    self.provider.last_validation_error_type = type(exc).__name__
                if hasattr(self.provider, "last_validation_fields"):
                    fields = sorted({
                        ".".join(str(part) for part in item.get("loc", ()))[:120]
                        for item in exc.errors(include_url=False)
                    })[:16]
                    if not self.provider.last_validation_fields:
                        self.provider.last_validation_fields = fields
            mark_invalid = getattr(self.provider, "mark_decision_invalid", None)
            if mark_invalid is not None:
                await mark_invalid()
            logger.warning("Ciclo cognitivo: decisão inválida.")
        except Exception as exc:
            status = "provider_error"
            logger.warning("Ciclo cognitivo: falha no provedor (type=%s); fallback wait.", type(exc).__name__)

        if decision is None and not self.execute_fallback_on_error:
            final = base.model_copy(update={
                "completed_at": datetime.now(UTC), "status": status,
                "provider_latency_ms": getattr(self.provider, "last_latency_ms", None),
                "token_usage": getattr(self.provider, "last_token_usage", None),
                "finish_reason": getattr(self.provider, "last_finish_reason", None),
                "validation_error_type": getattr(self.provider, "last_validation_error_type", None),
                "validation_fields": getattr(self.provider, "last_validation_fields", None) or [],
                "response_length": getattr(self.provider, "last_response_length", None),
                "provider_error_type": getattr(self.provider, "last_error_type", None),
                "result_error": (
                    "Provedor indisponível; nenhuma ação foi executada."
                    if status == "provider_error"
                    else "Resposta inválida; nenhuma ação foi executada."
                ),
            })
            await self.memory.save_cognitive_cycle(final)
            self._publish("cycle.completed", final, {
                "cycle_id": str(final.cycle_id), "status": final.status,
                "provider_latency_ms": final.provider_latency_ms,
                "token_usage": final.token_usage,
            })
            logger.warning("Ciclo E-001 encerrado sem ação status=%s", status)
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
            action_available = _decision_action_is_available(
                decision.action.kind, decision.action.parameters, availability_payload
            )
            if (decision.action.kind not in _ALLOWED_ACTIONS
                    or signature in self._rejected_actions or not action_available):
                if decision.action.kind not in _ALLOWED_ACTIONS:
                    reason = "Ação desconhecida. Nenhuma ação foi executada."
                    error_code = ActionErrorCode.UNKNOWN_ACTION.value
                elif signature in self._rejected_actions:
                    reason = "Ação repetida anteriormente rejeitada. Nenhuma ação foi executada."
                    error_code = "previously_rejected"
                else:
                    reason = "Ação indisponível no estado perceptível atual. Nenhuma ação foi executada."
                    error_code = ActionErrorCode.ACTION_NOT_AVAILABLE.value
                mark_invalid = getattr(self.provider, "mark_decision_invalid", None)
                if mark_invalid is not None:
                    await mark_invalid(error_type="ActionNotAllowed")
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
                    "validation_error_type": "ActionNotAllowed",
                    "response_length": getattr(self.provider, "last_response_length", None),
                })
                await self.memory.save_cognitive_cycle(rejected)
                await self._consolidate_cycle(rejected)
                self._publish("action.rejected", rejected, {
                    "cycle_id": str(cycle_id), "objective": decision.objective,
                    "action": action_request, "reason": reason, "error_code": error_code,
                })
                self._publish("cycle.completed", rejected, {
                    "cycle_id": str(cycle_id), "status": rejected.status,
                })
                return rejected

        intent = base.model_copy(update={
            "action_id": action_id, "status": "execution_started",
            "objective": decision.objective if decision else goal,
            "action_kind": str(action_request["kind"]),
            "action_parameters": action_request.get("parameters", {}),
            "action_available_at_decision": _decision_action_is_available(
                decision.action.kind if decision else "wait",
                action_request.get("parameters", {}), availability_payload,
            ),
            "operational_rationale": (decision.operational_rationale if decision else
                                      "Fallback seguro após falha/decisão inválida."),
            "hypothesis_statement": (decision.hypothesis.statement
                                     if decision and decision.hypothesis else None),
            "provider_latency_ms": getattr(self.provider, "last_latency_ms", None),
            "token_usage": getattr(self.provider, "last_token_usage", None),
            "finish_reason": getattr(self.provider, "last_finish_reason", None),
            "validation_error_type": getattr(self.provider, "last_validation_error_type", None),
            "validation_fields": getattr(self.provider, "last_validation_fields", None) or [],
            "response_length": getattr(self.provider, "last_response_length", None),
            "provider_error_type": getattr(self.provider, "last_error_type", None),
        })
        # If this commit fails, no world mutation has happened.
        await self.memory.save_cognitive_cycle(intent)
        self._publish("decision.accepted", intent, {
            "cycle_id": str(cycle_id), "objective": intent.objective,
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
        })

        try:
            known_destinations = {
                place["object_id"]: WorldPosition(x=place["x"], y=place["y"])
                for place in spatial_context["known_places"]
            }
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
        if status == "completed" and result.status == ActionStatus.REJECTED:
            final.status = "rejected"
        if result.status == ActionStatus.REJECTED and decision:
            self._rejected_actions.add(json.dumps(
                {"kind": decision.action.kind, "parameters": decision.action.parameters},
                sort_keys=True, separators=(",", ":"),
            ))
        try:
            if result.status == ActionStatus.SUCCEEDED:
                # Event/discovery/memory rows and final cycle payload share one SQLite transaction.
                await self.memory.record_action_result(
                    result, cycle_id=str(cycle_id), cycle_record=final
                )
            else:
                await self.memory.save_cognitive_cycle(final)
        except asyncio.CancelledError:
            self._recovery_required = True
            logger.error("Ciclo cancelado durante o commit; execução não será repetida nesta sessão.")
            raise
        except MemoryStoreError:
            self._recovery_required = True
            logger.error("Falha de commit após ação; sessão bloqueada para evitar repetição.")
            raise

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
            })
        else:
            self._publish("action.completed", final, {
                "cycle_id": str(cycle_id), "action_id": str(action_id),
                "kind": final.action_kind, "status": final.result_status,
                "result_perception": (final.result_perception.model_dump(mode="json")
                                      if final.result_perception else None),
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
                raise ValueError(
                    "Current perception and available-action context exceed "
                    "cognition_context_max_chars; refusing to send truncated JSON."
                )
