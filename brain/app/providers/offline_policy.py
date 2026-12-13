"""Small reactive policy for the explicitly offline 3D existence runtime."""

from __future__ import annotations

import json
import math

from app.schemas.contracts import ModelFinalResponse


class OfflinePolicyProvider:
    """Select one currently available action using only orchestrator context."""

    provider_id = "offline.context-policy.v1"

    def __init__(self) -> None:
        self._scanned_locations: set[tuple[float, float]] = set()

    async def complete(self, prompt: str) -> ModelFinalResponse:
        marker = "CONTEXTO:\n"
        if marker not in prompt:
            raise ValueError("offline policy requires the orchestrator context")
        context = json.loads(prompt.rsplit(marker, 1)[1])
        perception = context.get("perception")
        actions = context.get("available_actions")
        motivations = context.get("motivations")
        if not isinstance(perception, dict) or not isinstance(actions, list) or not isinstance(motivations, list):
            raise ValueError("offline policy context is incomplete")
        resources = {item.get("object_id"): item for item in perception.get("resources", [])
                     if isinstance(item, dict)}
        candidates = [item for item in actions if isinstance(item, dict) and item.get("available") is True]
        if not candidates:
            raise ValueError("no currently available action")
        action = None
        plan = None
        need_action = {"hydration": "drink", "feeding": "eat", "rest": "rest"}
        ranked = [item for item in motivations if isinstance(item, dict)
                  and item.get("kind") in need_action]
        def number(item: dict, field: str) -> float:
            value = item.get(field)
            return value if type(value) in (int, float) else 0.0

        goal = max(ranked, key=lambda item: (
            item.get("critical") is True,
            number(item, "priority"), number(item, "score"), number(item, "intensity"),
        ), default=None)
        biology = perception.get("biology")
        if not isinstance(biology, dict):
            biology = {}
        if type(biology.get("energy")) in (int, float) and biology["energy"] <= 0:
            recovery = next((item for item in candidates if item["kind"] == "rest"), None)
            if recovery is not None:
                action = recovery
                goal = next((item for item in ranked if item.get("kind") == "rest"), goal)
        if action is None and goal is not None and goal.get("critical") is True:
            critical_goals = sorted((item for item in ranked if item.get("critical") is True), key=lambda item: (
                number(item, "priority"), number(item, "score"), number(item, "intensity"),
            ), reverse=True)
            for candidate_goal in critical_goals:
                kind = need_action[candidate_goal["kind"]]
                selected = next((item for item in candidates if item["kind"] == kind), None)
                candidate_plan = None
                if selected is None and kind in {"drink", "eat"}:
                    target_type = "water" if kind == "drink" else "food"
                    spatial = context.get("spatial_memory")
                    known_places = (spatial.get("remembered_places_outside_current_perception", [])
                                    if isinstance(spatial, dict) else [])
                    remembered_ids = {
                        place.get("object_id") for place in known_places
                        if isinstance(place, dict) and place.get("kind") == target_type
                        and not (place.get("availability_currently_known") is True
                                 and place.get("availability") is False)
                    }
                    remembered_ids.update(
                        item.get("memory_object_id") for item in candidates
                        if item.get("remembered") is True and item.get("memory_kind") == target_type
                    )
                    selected = min((item for item in candidates
                                    if item["kind"] == "approach" and item.get("remembered") is True
                                    and item.get("memory_object_id") in remembered_ids),
                                   key=lambda item: number(item, "distance_m"), default=None)

                    def can_approach_resource(item: dict) -> bool:
                        target_id = (item.get("target") or {}).get("object_id")
                        consume = next((candidate for candidate in actions
                                        if isinstance(candidate, dict) and candidate.get("kind") == kind
                                        and (candidate.get("target") or {}).get("object_id") == target_id), None)
                        return consume is not None and (
                            consume.get("available") is True or consume.get("reason_code") == "out_of_reach"
                        )

                    if selected is None:
                        selected = next((item for item in candidates if item["kind"] == "approach"
                                     and resources.get((item.get("target") or {}).get("object_id"), {}).get("type") == target_type
                                     and resources.get((item.get("target") or {}).get("object_id"), {}).get("available") is True
                                     and can_approach_resource(item)), None)
                    if selected is not None and selected.get("remembered") is not True:
                        target_id = selected["target"]["object_id"]
                        target = {"object_id": target_id}
                        distance = selected.get("distance_m")
                        if distance is None:
                            distance = resources[target_id].get("distance_m")
                        reach = selected.get("required_reach_m", 1.5)
                        step_m = context.get("navigation_step_m", 3.0)
                        if (type(distance) in (int, float) and math.isfinite(distance)
                                and type(reach) in (int, float) and math.isfinite(reach)
                                and type(step_m) in (int, float) and math.isfinite(step_m) and step_m > 0):
                            approach_count = max(1, min(7, math.ceil(max(0.0, distance - reach) / step_m)))
                            candidate_plan = [
                                {"action": {"kind": "approach", "parameters": {"target": target}}}
                                for _ in range(approach_count)
                            ]
                            candidate_plan.append({"action": {"kind": kind, "parameters": {"target": target}}})
                if selected is not None:
                    action, goal, plan = selected, candidate_goal, candidate_plan
                    break
        exploration = [item for item in candidates
                       if item["kind"] == "approach" and item.get("exploration") is True]
        scans = [item for item in candidates
                 if item["kind"] == "observe" and item.get("scan") is True]
        origin = perception.get("fox_position")
        if scans and isinstance(origin, dict):
            prior = context.get("prior_action_results")
            location = (round(number(origin, "x"), 2), round(number(origin, "y"), 2))
            if isinstance(prior, list):
                for item in prior:
                    if not isinstance(item, dict) or item.get("status") != "succeeded":
                        continue
                    action_record = item.get("action")
                    result = item.get("result_perception")
                    params = action_record.get("parameters") if isinstance(action_record, dict) else None
                    result_position = result.get("fox_position") if isinstance(result, dict) else None
                    heading = params.get("heading_degrees") if isinstance(params, dict) else None
                    if (action_record.get("kind") == "observe" and type(heading) in (int, float)
                            and isinstance(result_position, dict)
                            and round(number(result_position, "x"), 2) == location[0]
                            and round(number(result_position, "y"), 2) == location[1]):
                        self._scanned_locations.add(location)
            if location in self._scanned_locations:
                scans = []
        if action is None and scans:
            search_goals = [item for item in ranked if item.get("kind") in {"hydration", "feeding"}]
            search_goal = max(search_goals, key=lambda item: number(item, "score"), default=None)
            may_scan = search_goal is not None and not (
                goal is not None and goal.get("critical") is True and goal.get("kind") == "rest"
            )
            wanted_type = "water" if search_goal and search_goal.get("kind") == "hydration" else "food"
            has_visible_resource = any(item.get("type") == wanted_type for item in resources.values())
            if may_scan and not has_visible_resource:
                action = min(scans, key=lambda item: (
                    number(item, "scan_rank"),
                    abs((number(item, "heading_degrees") - number(perception, "fox_heading_degrees") + 180) % 360 - 180),
                ))
        if action is None and exploration and isinstance(origin, dict):
            heading = math.radians(number(perception, "fox_heading_degrees"))
            action = min(exploration, key=lambda item: (
                number(item, "exploration_rank"),
                -((number(item.get("position", {}), "x") - number(origin, "x")) * math.cos(heading)
                  + (number(item.get("position", {}), "y") - number(origin, "y")) * math.sin(heading)),
            ))
        if action is None and not exploration and scans:
            action = min(scans, key=lambda item: (
                number(item, "scan_rank"),
                abs((number(item, "heading_degrees") - number(perception, "fox_heading_degrees") + 180) % 360 - 180),
            ))
        if action is None and not exploration:
            action = next((item for item in candidates if item.get("remembered_visit") is True), None)
        action = action or next(iter(exploration), None)
        action = action or next((item for item in candidates if item["kind"] == "observe"), candidates[0])
        parameters = {}
        if action.get("target") is not None:
            parameters["target"] = action["target"]
        if action.get("position") is not None:
            parameters["position"] = action["position"]
        if action.get("memory_object_id") is not None:
            parameters["memory_object_id"] = action["memory_object_id"]
        if action.get("heading_degrees") is not None:
            parameters["heading_degrees"] = action["heading_degrees"]
        if plan is None:
            plan = [{"action": {"kind": action["kind"], "parameters": parameters}}]
        active_goal = context.get("active_goal")
        objective = (active_goal.get("objective") if isinstance(active_goal, dict) else None)
        if not isinstance(objective, str) or not objective.strip():
            labels = {"hydration": "hidratação", "feeding": "alimentação", "rest": "descanso"}
            objective = (f"Atender à necessidade de {labels.get(goal['kind'], 'exploração')}"
                         if goal is not None and goal.get("critical") is True
                         else "Explorar a região perceptível")
        if action.get("kind") == "rest" and biology.get("life_contract_version") == 1:
            return ModelFinalResponse(final_response=json.dumps({
                "strategy": "rest", "objective": objective,
                "operational_rationale": "Política offline selecionou repouso disponível para a fisiologia contínua V3.",
            }, ensure_ascii=False, separators=(",", ":")))
        return ModelFinalResponse(final_response=json.dumps({
            "objective": objective,
            "action": {"kind": action["kind"], "parameters": parameters},
            "operational_rationale": "Política offline determinística selecionou uma opção disponível no contexto.",
            "hypothesis": None,
            "plan": plan,
        }, ensure_ascii=False, separators=(",", ":")))
