"""Bounded RAP-WORLD-009F action profiles over the existing offline live app."""

from __future__ import annotations

import json
import os
import hashlib
from ipaddress import ip_address

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

from app.experiments import live_demo
from app.experiments.supervised import SupervisedExecutionService
from app.providers.mock import ScriptedMockProvider
from app.schemas.contracts import ModelFinalResponse


_PROFILES: dict[str, tuple[tuple[str, str | None, dict[str, object]], ...]] = {
    "water": (
        ("approach", "water-river-01", {}),
        ("drink", "water-river-01", {}),
        ("observe", None, {}),
    ),
    "water-river-02": (
        ("approach", "water-river-02", {}),
        ("drink", "water-river-02", {}),
        ("observe", None, {}),
    ),
    "water-lake-01": (
        ("approach", "water-lake-01", {}),
        ("drink", "water-lake-01", {}),
        ("observe", None, {}),
    ),
    "food": (
        ("eat", "food-berries-01", {}),
        ("observe", None, {}),
        ("wait", None, {"ticks": 1}),
    ),
    "inspect": (
        ("inspect", "rock-01", {}),
        ("observe", None, {}),
        ("wait", None, {"ticks": 1}),
    ),
    "inspect-rejected": (
        ("inspect", "rock-02", {}),
        ("observe", None, {}),
        ("wait", None, {"ticks": 1}),
    ),
    "wait-rest": (
        ("approach", None, {"position": {"x": 3.0, "y": 0.0}}),
        ("wait", None, {"ticks": 1}),
        ("rest", None, {"ticks": 1}),
    ),
    "food-exhaust": tuple(("eat", "food-berries-01", {}) for _ in range(6)),
    "water-exhaust": tuple(("drink", "water-river-01", {}) for _ in range(9)),
    "structure-inspect": (
        ("observe", "burrow-01", {}),
        ("inspect", "burrow-01", {}),
        ("observe", "burrow-01", {}),
    ),
}


def scripted_world3d_outcomes(_water_id: str = "", profile: str | None = None) -> list[ModelFinalResponse]:
    """Return a finite fixed plan; the backend still validates each action."""
    profile = profile or os.environ.get("RAPOSA_009F_ACTION_PROFILE", "water")
    if profile not in _PROFILES:
        raise ValueError("Unknown RAP-WORLD-009F mock action profile.")
    outcomes = []
    for kind, target_id, extra in _PROFILES[profile]:
        parameters = dict(extra)
        if target_id is not None:
            parameters["target"] = {"object_id": target_id}
        outcomes.append(ModelFinalResponse(final_response=json.dumps({
            "objective": f"RAP-WORLD-009F mock {profile}",
            "action": {"kind": kind, "parameters": parameters},
            "operational_rationale": "Ação roteirizada finita; validação permanece no backend.",
            "hypothesis": None,
        }, separators=(",", ":"))))
    return outcomes


def _prompt_audit(prompt: str, index: int, operator_ids: set[str]) -> dict[str, object]:
    context_text = prompt.partition("CONTEXTO:\n")[2]
    try:
        context = json.loads(context_text)
    except json.JSONDecodeError:
        return {"index": index, "parsed": False, "sha256": hashlib.sha256(prompt.encode()).hexdigest()}
    visible_ids: set[str] = set()

    def collect(value: object) -> None:
        if isinstance(value, dict):
            object_id = value.get("object_id")
            if isinstance(object_id, str):
                visible_ids.add(object_id)
            for child in value.values():
                collect(child)
        elif isinstance(value, list):
            for child in value:
                collect(child)

    collect(context)
    prompt_ids = {object_id for object_id in operator_ids if object_id in prompt}
    return {
        "index": index,
        "parsed": True,
        "context_keys": sorted(context) if isinstance(context, dict) else [],
        "entity_ids_referenced_in_context": sorted(visible_ids),
        "functional_inventory_key_present": "functional_entities" in context_text,
        "operator_entity_ids_present_in_prompt": sorted(prompt_ids),
        "unperceived_operator_ids_in_prompt": sorted(prompt_ids - visible_ids),
        "sha256": hashlib.sha256(prompt.encode()).hexdigest(),
    }


# Reuse existing routes, temporary SQLite and loopback-only WebSocket without changing imports elsewhere.
from app.live_demo_app import app  # noqa: E402


@app.middleware("http")
async def install_bounded_profile(request, call_next):
    if request.url.path.startswith(("/live-demo/", "/rap-world-009f/")):
        live_demo._scripted_world3d_outcomes = scripted_world3d_outcomes
        host = request.client.host if request.client else ""
        try:
            if not ip_address(host).is_loopback:
                return JSONResponse(status_code=403, content={"detail": "Local access only."})
        except ValueError:
            return JSONResponse(status_code=403, content={"detail": "Local access only."})
    return await call_next(request)


@app.post("/rap-world-009f/sessions/{session_id}/run/{profile}")
async def run_bounded_profile(session_id: str, profile: str, request: Request) -> dict[str, object]:
    """Execute at most nine mock decisions in supervised chunks of three calls."""
    if profile not in _PROFILES:
        raise HTTPException(status_code=404, detail="Unknown finite 009F profile.")
    demo = request.app.state.live_demo
    if session_id != demo.session_id or demo.memory is None or demo.world is None:
        raise HTTPException(status_code=404, detail="Live session not found.")
    if demo.scenario != "world3d" or demo.world.environment_id != "rap-world-001-geography-v2-ecosystem-v1":
        raise HTTPException(status_code=409, detail="Expected the v2 functional ecosystem.")
    outcomes = scripted_world3d_outcomes(profile=profile)
    if len(outcomes) > 9:
        raise HTTPException(status_code=409, detail="Profile exceeds the explicit nine-cycle cap.")

    records: list[dict[str, object]] = []
    prompt_audits: list[dict[str, object]] = []
    operator_ids = {str(item["object_id"]) for item in demo.world.functional_entities_snapshot()}
    run_id = f"009f-{session_id[:8]}-{profile[:12]}"
    for chunk_index, start in enumerate(range(0, len(outcomes), 3), start=1):
        chunk = outcomes[start:start + 3]
        provider = ScriptedMockProvider(chunk)
        execution = SupervisedExecutionService(
            demo.memory,
            demo.settings,
            experiment_id=f"{run_id}-{chunk_index}",
            max_cycles=len(chunk),
            max_calls=len(chunk),
            provider=provider,
            mode="mock",
            event_publisher=demo.events.publish,
            world=demo.world,
        )
        await execution.prepare()
        demo.execution = execution
        result = await execution.run()
        records.extend(cycle.model_dump(mode="json") for cycle in result.cycles)
        prompt_audits.extend(
            _prompt_audit(prompt, start + index, operator_ids)
            for index, prompt in enumerate(provider.prompts)
        )
        if result.status != "completed" or any(cycle.status == "rejected" for cycle in result.cycles):
            break

    return {
        "profile": profile,
        "session_id": session_id,
        "environment_id": demo.world.environment_id,
        "cycle_cap": len(outcomes),
        "cycles_executed": len(records),
        "cycles": records,
        "functional_quantities": demo.world.functional_entities_snapshot(),
        "simulation_time": await demo.memory.simulation_clock_state(),
        "provider_context_audit": prompt_audits,
    }
