"""Deterministic, evidence-grounded learning from completed environment cycles."""

from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import Field

from app.cognition.models import CycleRecord
from app.schemas.contracts import ContractModel


class LearningObservation(ContractModel):
    """One machine-derived claim supported by a persisted successful cycle."""

    fingerprint: str = Field(min_length=1, max_length=240)
    knowledge_type: Literal["semantic", "procedural"]
    topic: Literal["hydration", "feeding", "rest", "access"]
    subject: str = Field(min_length=1, max_length=80)
    predicate: str = Field(min_length=1, max_length=80)
    object_value: str = Field(min_length=1, max_length=80)
    statement: str = Field(min_length=1, max_length=240)
    applicability: dict[str, Any]
    expected_result: dict[str, Any]
    polarity: Literal["support", "contradiction"]
    cycle_id: str
    action_id: str | None = None
    source_cycle_ids: list[str]
    state_before: dict[str, Any]
    action_effects: dict[str, float]
    metabolic_effects: dict[str, float]
    state_after: dict[str, Any]


def classify_cycle(cycle: CycleRecord) -> str:
    """Classify outcomes without treating rejected preconditions as counter-evidence."""
    if cycle.status not in {"completed", "rejected"}:
        return "no_result"
    if cycle.result_status is None:
        return "no_result"
    if cycle.result_status != "succeeded":
        code = (cycle.result_error_code or "").lower()
        if code in {"out_of_reach", "not_visible", "object_not_found", "action_not_available"}:
            return "precondition_failed"
        return "action_failed"
    if cycle.action_kind in {"drink", "eat", "rest"}:
        return "insufficient_evidence"
    return "not_applicable"


def derive_semantic_observation(cycle: CycleRecord) -> LearningObservation | None:
    """Derive only a direct measured effect from an accepted, persisted action result."""
    if cycle.status != "completed" or cycle.result_status != "succeeded":
        return None
    action = cycle.action_kind
    if action not in {"drink", "eat", "rest"} or not cycle.biological_transition:
        return None
    if cycle.action_id is None or cycle.result_status != "succeeded":
        return None
    transition = cycle.biological_transition
    units = float(transition.get("resource_units_consumed", 0.0))
    if action in {"drink", "eat"} and units <= 0:
        return None
    target = (cycle.action_parameters.get("target") or {}).get("object_id")
    if action in {"drink", "eat"} and not isinstance(target, str):
        return None
    resource = next((item for item in cycle.perception.resources
                     if item.get("object_id") == target), None)
    if action in {"drink", "eat"} and (
        not isinstance(resource, dict) or not resource.get("available")
        or float(resource.get("quantity", 0.0)) <= 0
        or cycle.action_available_at_decision is not True
    ):
        return None

    relations: dict[str, tuple[str, str, str, str, str, str, int]] = {
        "drink": ("hydration", "drinking water reduces thirst", "drink", "reduces",
                  "biology.thirst", "thirst", -1),
        "eat": ("feeding", "eating food reduces hunger", "eat", "reduces",
                "biology.hunger", "hunger", -1),
        "rest": ("rest", "rest increases available energy", "rest", "increases",
                 "biology.energy", "energy", 1),
    }
    topic, statement, subject, predicate, object_value, measure, direction = relations[action]
    if action == "drink" and resource.get("type") != "water":
        return None
    if action == "eat" and resource.get("type") != "food":
        return None
    action_effects = transition.get("action_delta", {})
    effect = float(action_effects.get(measure, 0.0))
    if effect == 0:
        return None
    polarity = "support" if effect * direction > 0 else "contradiction"
    applicability = {
        "action": action,
        "resource_type": resource.get("type") if isinstance(resource, dict) else None,
        "resource_available": True if action in {"drink", "eat"} else None,
        "resource_units_consumed": units if action in {"drink", "eat"} else None,
    }
    return LearningObservation(
        fingerprint=f"semantic:{action}:{predicate}:{object_value}",
        knowledge_type="semantic", topic=topic, subject=subject, predicate=predicate,
        object_value=object_value, statement=statement, applicability=applicability,
        expected_result={object_value: "decreases" if direction < 0 else "increases"},
        polarity=polarity, cycle_id=str(cycle.cycle_id),
        action_id=str(cycle.action_id) if cycle.action_id else None,
        source_cycle_ids=[str(cycle.cycle_id)],
        state_before=transition.get("state_before", {}),
        action_effects=action_effects,
        metabolic_effects=transition.get("metabolic_delta", {}),
        state_after=transition.get("state_after", {}),
    )


def derive_procedural_observation(
    previous: CycleRecord | None, current: CycleRecord,
) -> LearningObservation | None:
    """Accept only observed approach plus an available, successful later interaction."""
    if (previous is None or previous.status != "completed"
            or previous.result_status != "succeeded" or previous.action_kind != "approach"
            or current.status != "completed" or current.result_status != "succeeded"
            or current.action_kind not in {"drink", "eat", "inspect"}):
        return None
    target = (current.action_parameters.get("target") or {}).get("object_id")
    previous_target = (previous.action_parameters.get("target") or {}).get("object_id")
    if (not target or target != previous_target or previous.session_id != current.session_id
            or previous.agent_id != current.agent_id or previous.experiment_id != current.experiment_id):
        return None
    earlier_option = next((item for item in previous.action_availability
                           if item.get("kind") == current.action_kind
                           and (item.get("target") or {}).get("object_id") == target), None)
    if (not earlier_option or earlier_option.get("available") is not False
            or earlier_option.get("reason_code") != "out_of_reach"):
        return None
    distance, reach = earlier_option.get("distance_m"), earlier_option.get("required_reach_m")
    post_object = next((item for item in (previous.result_perception.visible_objects
                                          if previous.result_perception else [])
                        if item.object_ref.object_id == target), None)
    current_option = next((item for item in current.action_availability
                           if item.get("kind") == current.action_kind
                           and (item.get("target") or {}).get("object_id") == target), None)
    if (distance is None or reach is None or distance <= reach or post_object is None
            or post_object.distance_m > reach or not current_option
            or current_option.get("available") is not True):
        return None
    resource = next((item for item in current.perception.resources
                     if item.get("object_id") == target), None)
    resource_type = resource.get("type") if isinstance(resource, dict) else None
    topic = "hydration" if resource_type == "water" else "feeding" if resource_type == "food" else "access"
    action_name = {"drink": "drink", "eat": "eat", "inspect": "inspect"}[current.action_kind]
    return LearningObservation(
        fingerprint=f"procedural:approach-enables:{current.action_kind}:{resource_type or 'object'}",
        knowledge_type="procedural", topic=topic, subject="approach",
        predicate="can_enable", object_value=current.action_kind,
        statement=(f"Approaching a visible out-of-reach {resource_type or 'object'} can enable "
                   f"a later {action_name} interaction"),
        applicability={"same_target": True, "interaction_was_out_of_reach": True,
                       "interaction_became_available": True, "resource_type": resource_type},
        expected_result={"available_action": current.action_kind}, polarity="support",
        cycle_id=str(current.cycle_id), action_id=str(current.action_id) if current.action_id else None,
        source_cycle_ids=[str(previous.cycle_id), str(current.cycle_id)],
        state_before=(previous.biological_transition or {}).get("state_before", {}),
        action_effects=(current.biological_transition or {}).get("action_delta", {}),
        metabolic_effects=(current.biological_transition or {}).get("metabolic_delta", {}),
        state_after=(current.biological_transition or {}).get("state_after", {}),
    )


def confidence_state(supports: int, contradictions: int) -> tuple[float, str, str]:
    """A smoothed engineering indicator, not a calibrated probability."""
    total = supports + contradictions
    if total == 0:
        return 0.5, "insufficient", "insufficient"
    score = (supports + 1) / (total + 2)
    if total < 2:
        return score, "insufficient", "insufficient"
    label = "high" if score >= 0.8 else "moderate" if score >= 0.65 else "low"
    validity = "supported" if label in {"high", "moderate"} else "uncertain"
    return score, label, validity


def build_learning_context(
    candidates: list[dict[str, Any]], *, semantic_limit: int, procedural_limit: int,
    context_max_chars: int,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, int]]:
    """Bound knowledge and evidence details while preferring the highest-ranked records."""
    semantic_all = [dict(item) for item in candidates if item.get("type") == "semantic"]
    procedural_all = [dict(item) for item in candidates if item.get("type") == "procedural"]
    semantic, procedural = semantic_all[:semantic_limit], procedural_all[:procedural_limit]
    total_evidence = sum(int(item.get("support_count", 0)) + int(item.get("contradiction_count", 0))
                         for item in semantic_all + procedural_all)
    available_evidence_details = sum(len(item.get("evidence_details", []))
                                     for item in semantic + procedural)
    metrics = {
        "semantic_candidates": len(semantic_all), "procedural_candidates": len(procedural_all),
        "semantic_omitted": len(semantic_all) - len(semantic),
        "procedural_omitted": len(procedural_all) - len(procedural),
        "evidence_candidates": total_evidence,
        "evidence_details_omitted": max(0, total_evidence - available_evidence_details),
    }
    payload = {"semantic": semantic, "procedural": procedural}

    def size() -> int:
        return len(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))

    # The lowest-ranked items are last. Drop their verbose provenance before claims.
    while size() > context_max_chars:
        changed = False
        for records in (procedural, semantic):
            for item in reversed(records):
                details = item.get("evidence_details", [])
                if details:
                    item["evidence_details"] = []
                    metrics["evidence_details_omitted"] += len(details)
                    changed = True
                    break
            if changed:
                break
        if changed:
            continue
        if procedural:
            procedural.pop()
            metrics["procedural_omitted"] += 1
        elif semantic:
            semantic.pop()
            metrics["semantic_omitted"] += 1
        else:
            break
    metrics["knowledge_context_chars"] = size()
    metrics["semantic_selected"] = len(semantic)
    metrics["procedural_selected"] = len(procedural)
    metrics["evidence_details_selected"] = sum(len(item.get("evidence_details", []))
                                               for item in semantic + procedural)
    return payload, metrics
