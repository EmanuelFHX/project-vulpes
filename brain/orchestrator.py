"""Bounded cognitive execution with durable intent and cycle/action audit linkage."""

import asyncio
import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from pydantic import ValidationError

from app.cognition.models import CognitiveDecision, CycleRecord
from app.config import Settings
from app.memory.sqlite_store import MemoryStoreError, SQLiteMemoryStore
from app.providers.base import AIProvider
from app.providers.nvidia_nim import ProviderConfigurationError, ProviderRequestError
from app.schemas.contracts import ActionErrorCode, ActionStatus, WaitActionRequest
from app.simulation.world import SimulationWorld

logger = logging.getLogger(__name__)
_ALLOWED_ACTIONS = {"observe", "inspect", "approach", "wait"}


def _decision_action_is_available(
    kind: str, parameters: object, options: list[dict[str, object]]
) -> bool:
    if not isinstance(parameters, dict):
        return False
    target = parameters.get("target")
    target_id = target.get("object_id") if isinstance(target, dict) else None
    return any(
        option.get("available") is True
        and option.get("kind") == kind
        and (option.get("target") or {}).get("object_id") == target_id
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
    ) -> None:
        self.world = world
        self.memory = memory
        self.provider = provider
        self.settings = settings
        self.experiment_id = experiment_id
        self.execute_fallback_on_error = execute_fallback_on_error
        self.event_publisher = event_publisher
        self.persist_provider_context = persist_provider_context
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
        episodes = await self.memory.recent_experiences(self.settings.cognition_recent_memory_limit)
        hypotheses = await self.memory.pending_hypotheses(self.settings.cognition_hypothesis_limit)
        goal = await self.memory.current_goal()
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
        availability_payload = [item.model_dump(mode="json") for item in action_availability]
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
        context = {
            "perception": state.model_dump(mode="json"),
            "goal": goal,
            "recent_experiences": [x.content for x in episodes],
            "related_discoveries": [x.discovery.model_dump(mode="json") for x in discoveries],
            "pending_hypotheses": [x.statement for x in hypotheses],
            "available_actions": availability_payload,
            "previously_rejected_actions": rejected_action_history,
            "prior_action_results": prior_action_results,
            "memory_context": memory_context,
            "memory_summaries": memory_summaries,
        }
        prompt = (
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
            "kind deve ser observe, inspect, approach ou wait. "
            "inspect exige parameters.target.object_id de um objeto visível; approach exige "
            "parameters.target.object_id visível ou parameters.position com x e y numéricos; "
            "observe aceita target.object_id visível ou parâmetros vazios; wait aceita ticks "
            "inteiro de 1 a 100. Escolha um objetivo curto e uma única ação. Não afirme fatos "
            "além da percepção/evidências; hipótese não é fato.\nCONTEXTO:\n"
            + json.dumps(context, ensure_ascii=False, separators=(",", ":"))
        )[: self.settings.cognition_context_max_chars]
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
        )
        # Durable cycle exists before model inference or action execution.
        await self.memory.save_cognitive_cycle(base)
        self._publish("cycle.started", base, {
            "cycle_id": str(cycle_id), "perception": state.model_dump(mode="json"),
            "available_actions": availability_payload, "memories": memory_context,
            "objective": goal,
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
            result = self.world.execute(action_request)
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
            for discovery in final.discoveries:
                self._publish("discovery.recorded", final, {
                    "cycle_id": str(cycle_id), "discovery": discovery,
                })
        self._publish("cycle.completed", final, {
            "cycle_id": str(cycle_id), "status": final.status,
            "provider_latency_ms": final.provider_latency_ms,
            "token_usage": final.token_usage,
            "memories_used": final.memories_used,
        })
        return final
