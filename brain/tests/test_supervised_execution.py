from __future__ import annotations

import asyncio
import builtins
import json
import os
import sys
from datetime import timedelta
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr, ValidationError

from app.api.routes import router
from app.cognition.controller import ExperimentController
from app.config import Settings
from app.experiments.supervised import SupervisedExecutionService
from app.live.events import LiveEventHub
from app.memory.sqlite_store import MemoryStoreError, SQLiteMemoryStore
from app.providers.base import RealExecutionBlocked
from app.providers.budget import BudgetedAIProvider
from app.providers.nvidia_nim import NvidiaNimProvider, ProviderRequestError
from app.providers.mock import ScriptedMockProvider
from app.schemas.contracts import ModelFinalResponse
from app.security.local_authorization import AuthorizationScope, LocalOperatorApproval
from app.security import local_authorization


CountingProvider = ScriptedMockProvider


def _nvidia_test_provider(settings, contents: list[str], requests: list[httpx.Request]):
    outcomes = iter(contents)

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        content = next(outcomes)
        return httpx.Response(200, json={
            "id": "supervised-sentinel", "object": "chat.completion", "created": 1,
            "model": settings.nvidia_model,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        })

    return NvidiaNimProvider(settings, transport=httpx.MockTransport(handler))


async def _authorize_locally(service, monkeypatch, *, operator_id="local-test-operator"):
    scope = service.authorization_scope()
    monkeypatch.setattr(sys, "stdin", type("TTY", (), {"isatty": lambda self: True})())
    monkeypatch.setattr(sys, "stdout", type("TTY", (), {"isatty": lambda self: True})())
    monkeypatch.setattr(local_authorization.os, "getlogin", lambda: operator_id)
    monkeypatch.setattr(builtins, "print", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        builtins, "input", lambda _prompt: LocalOperatorApproval.confirmation_phrase(scope)
    )
    approval = service.request_local_authorization()
    return await service.authorize(approval)


def decision(kind: str = "wait", parameters: dict | None = None) -> str:
    return json.dumps({
        "objective": "Explorar sob supervisão",
        "action": {"kind": kind, "parameters": parameters or {}},
        "operational_rationale": "Decisão simulada para validar a supervisão.",
        "hypothesis": None,
    })


@pytest.mark.asyncio
async def test_real_execution_is_blocked_by_default(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "blocked.sqlite3")
    settings = Settings(
        _env_file=None,
        nvidia_api_key=SecretStr("mock-key-present-but-insufficient"),
    )
    requests: list[httpx.Request] = []
    provider = _nvidia_test_provider(settings, [decision()], requests)
    service = SupervisedExecutionService(
        store,
        settings,
        experiment_id="RAP-007B2A-blocked",
        max_cycles=1,
        max_calls=1,
        provider=provider,
    )
    try:
        await service.prepare()
        with pytest.raises(RealExecutionBlocked):
            await service.run()

        assert requests == []
        assert await store.list_cognitive_cycles() == []
        assert (await service.status())["authorization_state"] == "blocked"
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_mock_execution_stops_at_the_cycle_limit(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "cycle-limit.sqlite3")
    provider = CountingProvider([decision(), decision(), decision()])
    service = SupervisedExecutionService(
        store,
        Settings(_env_file=None, cognition_max_cycles=3),
        experiment_id="RAP-007B2A-cycle-limit",
        max_cycles=2,
        max_calls=3,
        provider=provider,
        mode="mock",
    )
    try:
        await service.prepare()
        result = await service.run()

        assert result.status == "completed"
        assert result.stop_reason == "cycle_limit"
        assert len(result.cycles) == provider.calls == 2
        assert result.budget["calls_reserved"] == 2
        assert result.budget["remaining"] == 1
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_mock_execution_stops_before_exceeding_the_call_budget(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "call-limit.sqlite3")
    provider = CountingProvider([decision(), decision(), decision()])
    service = SupervisedExecutionService(
        store,
        Settings(_env_file=None, cognition_max_cycles=3),
        experiment_id="RAP-007B2A-call-limit",
        max_cycles=3,
        max_calls=2,
        provider=provider,
        mode="mock",
    )
    try:
        await service.prepare()
        result = await service.run()

        assert result.status == "completed"
        assert result.stop_reason == "call_budget_exhausted"
        assert len(result.cycles) == provider.calls == 2
        assert result.budget["calls_reserved"] == 2
        assert result.budget["remaining"] == 0
        assert len(result.budget["attempts"]) == 2
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_explicit_authorization_enables_only_the_matching_real_scope(tmp_path, monkeypatch):
    store = await SQLiteMemoryStore.open(tmp_path / "authorized.sqlite3")
    settings = Settings(_env_file=None, cognition_max_cycles=1, nvidia_api_key="test-only-key")
    requests: list[httpx.Request] = []
    provider = _nvidia_test_provider(settings, [decision()], requests)
    service = SupervisedExecutionService(
        store,
        settings,
        experiment_id="RAP-007B2A-authorized",
        max_cycles=1,
        max_calls=1,
        provider=provider,
    )
    try:
        await service.prepare()
        await _authorize_locally(service, monkeypatch)
        result = await service.run()

        assert len(requests) == 1
        assert result.status == "completed"
        assert result.budget["authorization_state"] == "authorized"
        assert result.budget["authorized_by"] == "local-test-operator"
        assert result.budget["authorization_id"]
        assert result.budget["authorized_model"] == settings.nvidia_model
        assert result.budget["authorized_base_url"] == provider.base_url
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_real_admission_requires_matching_grant_at_authorization_and_execution(
    tmp_path, monkeypatch
):
    store = await SQLiteMemoryStore.open(tmp_path / "scope-recheck.sqlite3")
    settings = Settings(_env_file=None, cognition_max_cycles=1, nvidia_api_key="test-only-key")
    requests: list[httpx.Request] = []
    provider = _nvidia_test_provider(settings, [decision()], requests)
    service = SupervisedExecutionService(
        store,
        settings,
        experiment_id="RAP-007B2A-scope-recheck",
        max_cycles=1,
        max_calls=1,
        provider=provider,
    )
    try:
        await service.prepare()
        await _authorize_locally(service, monkeypatch)
        settings.nvidia_model = "nvidia/modelo-nao-autorizado"

        with pytest.raises(RealExecutionBlocked):
            await service.run()

        assert requests == []
        assert (await service.status())["calls_reserved"] == 0
        assert await store.list_cognitive_cycles() == []
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_budget_and_terminal_state_survive_restart_and_prevent_duplicate_operation(tmp_path):
    path = tmp_path / "persistent.sqlite3"
    store = await SQLiteMemoryStore.open(path)
    provider = CountingProvider([decision()])
    service = SupervisedExecutionService(
        store,
        Settings(_env_file=None, cognition_max_cycles=1),
        experiment_id="RAP-007B2A-persistent",
        max_cycles=1,
        max_calls=1,
        provider=provider,
        mode="mock",
    )
    await service.prepare()
    await service.run()
    await store.close()

    reopened = await SQLiteMemoryStore.open(path)
    try:
        state = await reopened.call_budget_state(service.experiment_id)
        assert state["status"] == "finished"
        assert state["execution_state"] == "completed"
        assert state["stop_reason"] == "cycle_limit"
        assert state["execution_mode"] == "mock"
        assert state["max_cycles"] == 1
        assert state["calls_reserved"] == 1
        assert state["remaining"] == 0
        assert len(state["attempts"]) == 1

        duplicate = SupervisedExecutionService(
            reopened,
            Settings(_env_file=None, cognition_max_cycles=1),
            experiment_id=service.experiment_id,
            max_cycles=1,
            max_calls=1,
            provider=CountingProvider([decision()]),
            mode="mock",
        )
        with pytest.raises(MemoryStoreError):
            await duplicate.prepare()
        assert duplicate.provider.calls == 0
    finally:
        await reopened.close()


@pytest.mark.asyncio
async def test_concurrent_duplicate_runs_share_one_persistent_result(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "idempotent.sqlite3")
    provider = CountingProvider([decision(), decision()])
    service = SupervisedExecutionService(
        store,
        Settings(_env_file=None, cognition_max_cycles=1),
        experiment_id="RAP-007B2A-idempotent",
        max_cycles=1,
        max_calls=1,
        provider=provider,
        mode="mock",
    )
    try:
        await service.prepare()
        first, second = await asyncio.gather(service.run(), service.run())

        assert first.model_dump(mode="json") == second.model_dump(mode="json")
        assert provider.calls == 1
        assert len(first.cycles) == 1
        assert first.budget["calls_reserved"] == 1
        assert len(first.budget["attempts"]) == 1
        assert len(await store.list_cognitive_cycles()) == 1
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_close_requests_stop_and_waits_at_the_cycle_boundary(tmp_path):
    started = asyncio.Event()
    release = asyncio.Event()

    store = await SQLiteMemoryStore.open(tmp_path / "safe-close.sqlite3")
    provider = CountingProvider([decision(), decision()], started=started, release=release)
    service = SupervisedExecutionService(
        store,
        Settings(_env_file=None, cognition_max_cycles=3),
        experiment_id="RAP-007B2A-safe-close",
        max_cycles=3,
        max_calls=3,
        provider=provider,
        mode="mock",
    )
    try:
        await service.prepare()
        run_task = asyncio.create_task(service.run())
        await started.wait()
        close_task = asyncio.create_task(service.close())
        await asyncio.sleep(0)
        assert (await service.status())["execution_state"] == "running"

        release.set()
        result = await run_task
        await close_task

        assert result.status == "stopped"
        assert result.stop_reason == "operator_stop"
        assert len(result.cycles) == provider.calls == 1
        assert result.budget["execution_state"] == "stopped"
    finally:
        release.set()
        await store.close()


@pytest.mark.asyncio
async def test_rejected_action_stops_without_replanning_or_another_call(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "rejected.sqlite3")
    provider = CountingProvider([
        decision("inspect", {"target": {"object_id": "stone-01"}}),
        decision(),
    ])
    service = SupervisedExecutionService(
        store,
        Settings(_env_file=None, cognition_max_cycles=3),
        experiment_id="RAP-007B2A-rejected",
        max_cycles=3,
        max_calls=3,
        provider=provider,
        mode="mock",
    )
    try:
        await service.prepare()
        result = await service.run()

        assert result.status == "stopped"
        assert result.stop_reason == "action_rejected"
        assert len(result.cycles) == provider.calls == 1
        assert result.cycles[0].status == "rejected"
        assert result.budget["execution_state"] == "stopped"
        assert result.budget["calls_reserved"] == 1
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_provider_failure_aborts_and_preserves_the_consumed_attempt(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "provider-error.sqlite3")
    provider = CountingProvider([ProviderRequestError("mock offline")])
    service = SupervisedExecutionService(
        store,
        Settings(_env_file=None, cognition_max_cycles=1),
        experiment_id="RAP-007B2A-provider-error",
        max_cycles=1,
        max_calls=1,
        provider=provider,
        mode="mock",
    )
    try:
        await service.prepare()
        result = await service.run()

        assert result.status == "aborted"
        assert result.stop_reason == "provider_error"
        assert len(result.cycles) == provider.calls == 1
        assert result.cycles[0].status == "provider_error"
        assert result.cycles[0].action_id is None
        assert result.budget["execution_state"] == "aborted"
        assert result.budget["attempts"][0]["outcome"] == "failed"
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_invalid_model_response_aborts_without_executing_an_action(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "invalid-response.sqlite3")
    provider = CountingProvider(["not cognitive JSON"])
    service = SupervisedExecutionService(
        store,
        Settings(_env_file=None, cognition_max_cycles=1),
        experiment_id="RAP-007B2A-invalid-response",
        max_cycles=1,
        max_calls=1,
        provider=provider,
        mode="mock",
    )
    try:
        await service.prepare()
        result = await service.run()

        assert result.status == "aborted"
        assert result.stop_reason == "invalid_model_response"
        assert result.cycles[0].status == "invalid_response"
        assert result.cycles[0].action_id is None
        assert result.budget["execution_state"] == "aborted"
        assert result.budget["attempts"][0]["outcome"] == "invalid_response"
    finally:
        await store.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(("path", "payload"), [
    ("/cognition/cycle", None),
    ("/cognition/run-limited", {"cycles": 1}),
    ("/experiments/cycles", None),
    ("/experiments/runs", {"cycles": 1}),
])
async def test_control_apis_block_real_provider_by_default(tmp_path, path, payload):
    store = await SQLiteMemoryStore.open(tmp_path / "default-api-block.sqlite3")
    settings = Settings(
        _env_file=None,
        nvidia_api_key=SecretStr("fake-key-does-not-authorize-generic-routes"),
    )
    controller = ExperimentController(settings, store)
    app = FastAPI()
    app.include_router(router)
    app.state.experiments = controller
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://127.0.0.1"
        ) as client:
            kwargs = {"json": payload} if payload is not None else {}
            response = await client.post(path, **kwargs)

        assert response.status_code == 403
        assert "supervis" in response.json()["detail"].lower()
        assert await store.list_cognitive_cycles() == []
        assert controller.runtime.world.tick == 0
        assert controller._job_task is None
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_cycle_integrity_is_checked_before_the_next_provider_call(tmp_path, monkeypatch):
    store = await SQLiteMemoryStore.open(tmp_path / "cycle-integrity.sqlite3")
    provider = CountingProvider([decision(), decision()])
    service = SupervisedExecutionService(
        store,
        Settings(_env_file=None, cognition_max_cycles=2),
        experiment_id="RAP-007B2A-cycle-integrity",
        max_cycles=2,
        max_calls=2,
        provider=provider,
        mode="mock",
    )

    async def missing_record(cycle_id: str):
        return None

    try:
        await service.prepare()
        monkeypatch.setattr(store, "cognitive_cycle", missing_record)
        result = await service.run()

        assert result.status == "aborted"
        assert result.stop_reason == "cycle_integrity_error"
        assert len(result.cycles) == provider.calls == 1
        assert result.budget["execution_state"] == "aborted"
        assert result.budget["calls_reserved"] == 1
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_persistence_failure_is_propagated_and_marks_execution_aborted(
    tmp_path, monkeypatch
):
    store = await SQLiteMemoryStore.open(tmp_path / "persistence-error.sqlite3")
    provider = CountingProvider([decision(), decision()])
    service = SupervisedExecutionService(
        store,
        Settings(_env_file=None, cognition_max_cycles=2),
        experiment_id="RAP-007B2A-persistence-error",
        max_cycles=2,
        max_calls=2,
        provider=provider,
        mode="mock",
    )

    original_read = store.cognitive_cycle

    async def fail_read(cycle_id: str):
        record = await original_read(cycle_id)
        if record is not None:
            raise MemoryStoreError("simulated read failure")

    try:
        await service.prepare()
        monkeypatch.setattr(store, "cognitive_cycle", fail_read)
        with pytest.raises(MemoryStoreError, match="simulated read failure"):
            await service.run()

        state = await service.status()
        assert state["execution_state"] == "aborted"
        assert state["stop_reason"] == "execution_error"
        assert state["status"] == "aborted"
        assert provider.calls == 1
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_supervised_events_are_not_duplicated_when_run_is_repeated(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "supervised-events.sqlite3")
    hub = LiveEventHub()
    provider = CountingProvider([decision(), decision()])
    service = SupervisedExecutionService(
        store,
        Settings(_env_file=None, cognition_max_cycles=1),
        experiment_id="RAP-007B2A-events",
        max_cycles=1,
        max_calls=1,
        provider=provider,
        mode="mock",
        event_publisher=hub.publish,
    )
    try:
        await service.prepare()
        queue = hub.subscribe(store.session_id)
        first = await service.run()
        second = await service.run()

        events = []
        while not queue.empty():
            events.append(queue.get_nowait())
        assert [event.event_type for event in events] == [
            "cycle.started",
            "spatial.observed",
            "cognition.inference.started",
            "cognition.inference.finished",
            "decision.accepted",
            "action.started",
            "action.completed",
            "environment.wait",
            "spatial.updated",
            "learning.experience.recorded",
            "cycle.completed",
        ]
        assert [event.sequence for event in events] == list(range(1, 12))
        assert first.cycles[0].cycle_id == second.cycles[0].cycle_id
        assert provider.calls == 1
        hub.unsubscribe(store.session_id, queue)
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_terminal_result_cannot_be_reused_by_another_session(tmp_path):
    path = tmp_path / "terminal-scope.sqlite3"
    store = await SQLiteMemoryStore.open(path)
    service = SupervisedExecutionService(
        store,
        Settings(_env_file=None, cognition_max_cycles=1),
        experiment_id="RAP-007B2A-terminal-scope",
        max_cycles=1,
        max_calls=1,
        provider=CountingProvider([decision()]),
        mode="mock",
    )
    await service.prepare()
    await service.run()
    await store.close()

    reopened = await SQLiteMemoryStore.open(path)
    try:
        other = SupervisedExecutionService(
            reopened,
            Settings(_env_file=None, cognition_max_cycles=1),
            experiment_id=service.experiment_id,
            max_cycles=1,
            max_calls=1,
            provider=CountingProvider([decision()]),
            mode="mock",
        )
        with pytest.raises(MemoryStoreError, match="session"):
            await other.run()
        assert other.provider.calls == 0
    finally:
        await reopened.close()


@pytest.mark.asyncio
async def test_budgeted_provider_rechecks_model_and_endpoint_before_a_real_call(
    tmp_path, monkeypatch
):
    store = await SQLiteMemoryStore.open(tmp_path / "provider-scope.sqlite3")
    settings = Settings(_env_file=None, cognition_max_cycles=1, nvidia_api_key="test-only-key")
    requests: list[httpx.Request] = []
    provider = _nvidia_test_provider(settings, [decision()], requests)
    service = SupervisedExecutionService(
        store,
        settings,
        experiment_id="RAP-007B2A-provider-scope",
        max_cycles=1,
        max_calls=1,
        provider=provider,
    )
    try:
        await service.prepare()
        await _authorize_locally(service, monkeypatch)
        await store.start_supervised_execution(
            service.experiment_id, execution_owner=service._execution_owner
        )
        rogue_settings = settings.model_copy(update={
            "nvidia_model": "nvidia/modelo-divergente",
            "nvidia_base_url": "https://attacker.test/v1",
        })
        rogue_requests: list[httpx.Request] = []
        rogue = _nvidia_test_provider(rogue_settings, [decision()], rogue_requests)
        guarded = BudgetedAIProvider(
            rogue, store, service.experiment_id, execution_owner=service._execution_owner
        )

        with pytest.raises(RealExecutionBlocked):
            await guarded.complete("must not reach the provider")

        assert rogue_requests == []
        assert requests == []
        state = await service.status()
        assert state["calls_reserved"] == 0
        assert state["attempts"] == []
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_blank_experiment_id_is_rejected_before_budget_creation(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "invalid-id.sqlite3")
    provider = CountingProvider([decision()])
    try:
        service = SupervisedExecutionService(
            store,
            Settings(_env_file=None, cognition_max_cycles=1),
            experiment_id=" ",
            max_cycles=1,
            max_calls=1,
            provider=provider,
            mode="mock",
        )
        with pytest.raises(ValueError):
            await service.prepare()
        assert provider.calls == 0
        with pytest.raises(MemoryStoreError):
            await store.call_budget_state(" ")
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_unexpected_cleanup_failure_does_not_replace_original_error(tmp_path, monkeypatch):
    import app.experiments.supervised as supervised_module

    store = await SQLiteMemoryStore.open(tmp_path / "cleanup-error.sqlite3")
    provider = CountingProvider([decision()])
    service = SupervisedExecutionService(
        store,
        Settings(_env_file=None, cognition_max_cycles=1),
        experiment_id="RAP-007B2A-cleanup-error",
        max_cycles=1,
        max_calls=1,
        provider=provider,
        mode="mock",
    )
    armed = asyncio.Event()
    original_start = store.start_supervised_execution
    original_status = store.call_budget_state

    async def start_and_arm(*args, **kwargs):
        await original_start(*args, **kwargs)
        armed.set()

    async def fail_status_after_start(experiment_id):
        if armed.is_set():
            raise RuntimeError("cleanup-sentinel")
        return await original_status(experiment_id)

    class ExplodingOrchestrator:
        def __init__(self, *args, **kwargs):
            raise LookupError("original-sentinel")

    try:
        await service.prepare()
        monkeypatch.setattr(store, "start_supervised_execution", start_and_arm)
        monkeypatch.setattr(store, "call_budget_state", fail_status_after_start)
        monkeypatch.setattr(supervised_module, "CognitiveOrchestrator", ExplodingOrchestrator)

        with pytest.raises(LookupError, match="original-sentinel"):
            await service.run()
    finally:
        await store.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "provider_kind", ["omitted", "spoofed", "wrapper", "nvidia", "subclass"]
)
async def test_mock_mode_rejects_arbitrary_markers_wrappers_and_nvidia(tmp_path, provider_kind):
    settings = Settings(
        _env_file=None,
        cognition_max_cycles=1,
        nvidia_api_key=SecretStr("fake-key-does-not-verify-a-mock"),
    )
    provider = None
    nvidia_requests: list[httpx.Request] = []
    nvidia = _nvidia_test_provider(settings, [decision()], nvidia_requests)
    if provider_kind == "spoofed":
        class SpoofedProvider:
            is_mock = True

            async def complete(self, prompt: str) -> ModelFinalResponse:
                raise AssertionError("Arbitrary mock should be rejected before complete().")

        provider = SpoofedProvider()
    elif provider_kind == "wrapper":
        class ProviderWrapper:
            is_mock = True

            def __init__(self):
                self.calls = 0

            async def complete(self, prompt: str) -> ModelFinalResponse:
                self.calls += 1
                return await nvidia.complete(prompt)

        provider = ProviderWrapper()
    elif provider_kind == "nvidia":
        provider = nvidia
        provider.is_mock = True
    elif provider_kind == "subclass":
        class NvidiaSubclass(NvidiaNimProvider):
            pass

        provider = NvidiaSubclass(settings, transport=httpx.MockTransport(
            lambda request: (_ for _ in ()).throw(AssertionError("NIM transport must not run."))
        ))

    store = await SQLiteMemoryStore.open(tmp_path / f"mock-admission-{provider_kind}.sqlite3")
    try:
        with pytest.raises(RealExecutionBlocked):
            service = SupervisedExecutionService(
                store,
                settings,
                experiment_id=f"RAP-007B2A-mock-admission-{provider_kind}",
                max_cycles=1,
                max_calls=1,
                provider=provider,
                mode="mock",
            )
            await service.prepare()
            await service.run()

        assert provider is None or getattr(provider, "calls", 0) == 0
        assert nvidia_requests == []
        assert await store.list_cognitive_cycles() == []
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_cancellation_after_running_persists_aborted_without_replaying(
    tmp_path, monkeypatch
):
    store = await SQLiteMemoryStore.open(tmp_path / "cancel-after-running.sqlite3")
    provider = CountingProvider([decision()])
    service = SupervisedExecutionService(
        store,
        Settings(_env_file=None, cognition_max_cycles=1),
        experiment_id="RAP-007B2A-cancel-after-running",
        max_cycles=1,
        max_calls=1,
        provider=provider,
        mode="mock",
    )
    running = asyncio.Event()
    original_start = store.start_supervised_execution

    async def start_then_wait(experiment_id: str, **kwargs) -> None:
        await original_start(experiment_id, **kwargs)
        running.set()
        await asyncio.Future()

    monkeypatch.setattr(store, "start_supervised_execution", start_then_wait)
    try:
        await service.prepare()
        run_task = asyncio.create_task(service.run())
        await running.wait()
        assert (await service.status())["execution_state"] == "running"

        run_task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await run_task

        state = await service.status()
        assert state["execution_state"] == "aborted"
        assert state["stop_reason"] == "cancelled"
        assert provider.calls == 0
        assert await store.list_cognitive_cycles() == []

        terminal = await service.run()
        assert terminal.status == "aborted"
        assert terminal.stop_reason == "cancelled"
        assert terminal.cycles == []
        assert provider.calls == 0
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_service_run_rejects_provider_scope_mismatch_before_starting(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "service-provider-scope.sqlite3")
    settings = Settings(_env_file=None, cognition_max_cycles=1)
    provider = CountingProvider([decision()])
    provider._settings = settings.model_copy(update={
        "nvidia_model": "nvidia/modelo-divergente",
        "nvidia_base_url": "https://example.invalid/v1",
    })
    with pytest.raises(RealExecutionBlocked):
        SupervisedExecutionService(
            store,
            settings,
            experiment_id="RAP-007B2A-service-provider-scope",
            max_cycles=1,
            max_calls=1,
            provider=provider,
        )
    try:
        with pytest.raises(MemoryStoreError):
            await store.call_budget_state("RAP-007B2A-service-provider-scope")
        assert provider.calls == 0
        assert await store.list_cognitive_cycles() == []
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_cycle_storage_filters_by_experiment_without_changing_session_scope(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "cycle-experiment-filter.sqlite3")
    try:
        completed = {}
        for label in ("alpha", "beta"):
            service = SupervisedExecutionService(
                store,
                Settings(_env_file=None, cognition_max_cycles=1),
                experiment_id=f"RAP-007B2A-storage-{label}",
                max_cycles=1,
                max_calls=1,
                provider=CountingProvider([decision()]),
                mode="mock",
            )
            await service.prepare()
            completed[label] = await service.run()

        alpha = await store.list_cognitive_cycles(
            limit=10,
            session_id=store.session_id,
            experiment_id="RAP-007B2A-storage-alpha",
        )
        session_cycles = await store.list_cognitive_cycles(
            limit=10, session_id=store.session_id
        )

        assert [cycle.cycle_id for cycle in alpha] == [completed["alpha"].cycles[0].cycle_id]
        assert alpha[0].experiment_id == "RAP-007B2A-storage-alpha"
        assert {cycle.cycle_id for cycle in session_cycles} == {
            completed["alpha"].cycles[0].cycle_id,
            completed["beta"].cycles[0].cycle_id,
        }
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_terminal_reconstruction_ignores_more_than_500_unrelated_cycles(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "terminal-large-history.sqlite3")
    provider = CountingProvider([decision()])
    service = SupervisedExecutionService(
        store,
        Settings(_env_file=None, cognition_max_cycles=1),
        experiment_id="RAP-007B2A-terminal-large-history",
        max_cycles=1,
        max_calls=1,
        provider=provider,
        mode="mock",
    )
    try:
        await service.prepare()
        original = await service.run()
        template = original.cycles[0]
        for index in range(501):
            unrelated = template.model_copy(update={
                "cycle_id": uuid4(),
                "experiment_id": None,
                "started_at": template.started_at + timedelta(microseconds=index + 1),
                "completed_at": template.completed_at + timedelta(microseconds=index + 1),
            })
            await store.save_cognitive_cycle(unrelated)

        hub = LiveEventHub()
        queue = hub.subscribe(store.session_id)
        reconstructed_provider = CountingProvider([])
        reconstructed_service = SupervisedExecutionService(
            store,
            Settings(_env_file=None, cognition_max_cycles=1),
            experiment_id=service.experiment_id,
            max_cycles=1,
            max_calls=1,
            provider=reconstructed_provider,
            mode="mock",
            event_publisher=hub.publish,
        )
        reconstructed = await reconstructed_service.run()

        assert [cycle.cycle_id for cycle in reconstructed.cycles] == [template.cycle_id]
        assert reconstructed.cycles[0].model_dump(mode="json") == template.model_dump(mode="json")
        assert reconstructed_provider.calls == 0
        assert provider.calls == 1
        assert queue.empty()
        hub.unsubscribe(store.session_id, queue)
    finally:
        await store.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("field", ["max_cycles", "max_calls"])
@pytest.mark.parametrize("value", [True, 1.0, 1.5])
async def test_supervised_service_requires_actual_integer_limits(tmp_path, field, value):
    store = await SQLiteMemoryStore.open(tmp_path / "service-integer-limits.sqlite3")
    limits = {"max_cycles": 1, "max_calls": 1, field: value}
    try:
        with pytest.raises(ValueError):
            SupervisedExecutionService(
                store,
                Settings(_env_file=None, cognition_max_cycles=3),
                experiment_id="RAP-007B2A-service-integer-limits",
                provider=CountingProvider([decision()]),
                mode="mock",
                **limits,
            )
    finally:
        await store.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("field", ["max_cycles", "max_calls"])
@pytest.mark.parametrize("value", [1.0, 1.5])
async def test_supervised_store_rejects_fractional_limits(tmp_path, field, value):
    store = await SQLiteMemoryStore.open(tmp_path / "store-integer-limits.sqlite3")
    limits = {"max_cycles": 1, "max_calls": 1, field: value}
    experiment_id = f"RAP-007B2A-store-integer-{field}-{value}"
    try:
        with pytest.raises(ValueError):
            await store.create_supervised_execution(
                experiment_id,
                mode="mock",
                **limits,
            )
        with pytest.raises(MemoryStoreError):
            await store.call_budget_state(experiment_id)
    finally:
        await store.close()


def test_authorization_rejects_forged_proof():
    scope = AuthorizationScope("op", "session", 1, 1, "model", "https://host/v1")
    with pytest.raises(TypeError):
        LocalOperatorApproval(scope.digest(), "arbitrary-caller", object())


@pytest.mark.asyncio
async def test_persisted_running_execution_is_not_automatically_resumed(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "persisted-running.sqlite3")
    settings = Settings(_env_file=None, cognition_max_cycles=1)
    experiment_id = "RAP-007B2A-persisted-running"
    initial = SupervisedExecutionService(
        store,
        settings,
        experiment_id=experiment_id,
        max_cycles=1,
        max_calls=1,
        provider=CountingProvider([decision()]),
        mode="mock",
    )
    provider = CountingProvider([decision()])
    resumed = SupervisedExecutionService(
        store,
        settings,
        experiment_id=experiment_id,
        max_cycles=1,
        max_calls=1,
        provider=provider,
        mode="mock",
    )
    try:
        await initial.prepare()
        await store.start_supervised_execution(experiment_id)

        with pytest.raises(MemoryStoreError):
            await resumed.run()

        assert provider.calls == 0
        assert await store.list_cognitive_cycles() == []
        assert (await resumed.status())["execution_state"] == "running"
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_falsy_verified_mock_is_never_replaced_by_nvidia(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "falsy-mock.sqlite3")
    provider = CountingProvider([decision()], falsy=True)
    service = SupervisedExecutionService(
        store,
        Settings(_env_file=None, cognition_max_cycles=1),
        experiment_id="RAP-007B2A-falsy-mock",
        max_cycles=1,
        max_calls=1,
        provider=provider,
        mode="mock",
    )
    try:
        assert service.provider is provider
        await service.prepare()
        result = await service.run()
        assert result.status == "completed"
        assert provider.calls == 1
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_cancellation_during_terminal_finish_is_also_guarded(tmp_path, monkeypatch):
    store = await SQLiteMemoryStore.open(tmp_path / "cancel-during-finish.sqlite3")
    provider = CountingProvider([decision()])
    service = SupervisedExecutionService(
        store,
        Settings(_env_file=None, cognition_max_cycles=1),
        experiment_id="RAP-007B2A-cancel-during-finish",
        max_cycles=1,
        max_calls=1,
        provider=provider,
        mode="mock",
    )
    finishing = asyncio.Event()
    original_finish = store.finish_supervised_execution

    async def pause_before_success_finish(
        experiment_id: str, *, execution_state: str, stop_reason: str, **kwargs
    ) -> None:
        if execution_state == "completed" and stop_reason == "cycle_limit":
            finishing.set()
            await asyncio.Future()
        await original_finish(
            experiment_id,
            execution_state=execution_state,
            stop_reason=stop_reason,
            **kwargs,
        )

    monkeypatch.setattr(store, "finish_supervised_execution", pause_before_success_finish)
    try:
        await service.prepare()
        run_task = asyncio.create_task(service.run())
        await finishing.wait()
        assert provider.calls == 1
        assert (await service.status())["execution_state"] == "running"

        run_task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await run_task

        state = await service.status()
        assert state["execution_state"] == "aborted"
        assert state["stop_reason"] == "cancelled"
        terminal = await service.run()
        assert terminal.status == "aborted"
        assert terminal.stop_reason == "cancelled"
        assert len(terminal.cycles) == 1
        assert provider.calls == 1
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_cross_service_start_loser_cannot_finish_the_owner(
    tmp_path, monkeypatch
):
    store = await SQLiteMemoryStore.open(tmp_path / "execution-owner.sqlite3")
    provider_started = asyncio.Event()
    release_provider = asyncio.Event()

    settings = Settings(_env_file=None, cognition_max_cycles=1)
    experiment_id = "RAP-007B2A-execution-owner"
    winner = SupervisedExecutionService(
        store,
        settings,
        experiment_id=experiment_id,
        max_cycles=1,
        max_calls=1,
        provider=CountingProvider([decision()], started=provider_started, release=release_provider),
        mode="mock",
    )
    loser = SupervisedExecutionService(
        store,
        settings,
        experiment_id=experiment_id,
        max_cycles=1,
        max_calls=1,
        provider=CountingProvider([decision()]),
        mode="mock",
    )
    both_read_prepared = asyncio.Barrier(2)
    original_start = store.start_supervised_execution
    winner_task = None
    loser_task = None

    async def synchronized_start(experiment_id: str, **kwargs) -> None:
        await both_read_prepared.wait()
        if asyncio.current_task() is loser_task:
            await provider_started.wait()
        await original_start(experiment_id, **kwargs)

    monkeypatch.setattr(store, "start_supervised_execution", synchronized_start)
    try:
        await winner.prepare()
        winner_task = asyncio.create_task(winner.run())
        loser_task = asyncio.create_task(loser.run())

        with pytest.raises(MemoryStoreError):
            await loser_task

        state = await winner.status()
        assert state["status"] == "active"
        assert state["execution_state"] == "running"
        assert state["execution_owner"] == winner._execution_owner
        assert state["execution_owner"] != loser._execution_owner
        assert winner.provider.calls == 1
        assert loser.provider.calls == 0

        release_provider.set()
        result = await winner_task
        assert result.status == "completed"
        assert result.stop_reason == "cycle_limit"
        assert winner.provider.calls + loser.provider.calls == 1
        assert result.budget["execution_owner"] == winner._execution_owner
    finally:
        release_provider.set()
        tasks = [task for task in (winner_task, loser_task) if task is not None]
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        await store.close()


@pytest.mark.asyncio
async def test_cancellation_after_terminal_commit_preserves_completion(
    tmp_path, monkeypatch
):
    store = await SQLiteMemoryStore.open(tmp_path / "cancel-after-commit.sqlite3")
    provider = CountingProvider([decision()])
    service = SupervisedExecutionService(
        store,
        Settings(_env_file=None, cognition_max_cycles=1),
        experiment_id="RAP-007B2A-cancel-after-commit",
        max_cycles=1,
        max_calls=1,
        provider=provider,
        mode="mock",
    )
    committed = asyncio.Event()
    finish_attempts = []
    original_finish = store.finish_supervised_execution

    async def finish_then_wait(
        experiment_id: str, *, execution_state: str, stop_reason: str, **kwargs
    ) -> None:
        finish_attempts.append((execution_state, stop_reason))
        await original_finish(
            experiment_id,
            execution_state=execution_state,
            stop_reason=stop_reason,
            **kwargs,
        )
        if execution_state == "completed":
            committed.set()
            await asyncio.Future()

    monkeypatch.setattr(store, "finish_supervised_execution", finish_then_wait)
    try:
        await service.prepare()
        run_task = asyncio.create_task(service.run())
        await committed.wait()
        assert (await service.status())["execution_state"] == "completed"

        run_task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await run_task

        state = await service.status()
        assert state["status"] == "finished"
        assert state["execution_state"] == "completed"
        assert state["stop_reason"] == "cycle_limit"
        assert finish_attempts == [("completed", "cycle_limit")]

        terminal = await service.run()
        assert terminal.status == "completed"
        assert terminal.stop_reason == "cycle_limit"
        assert len(terminal.cycles) == provider.calls == 1
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_controller_accepts_a_falsy_verified_mock_provider(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "controller-falsy-mock.sqlite3")
    provider = CountingProvider([decision()], falsy=True)
    controller = ExperimentController(
        Settings(_env_file=None, cognition_max_cycles=1),
        store,
        provider=provider,
    )
    try:
        cycle = await controller.run_manual("falsy-controller-provider")
        assert cycle.status == "completed"
        assert cycle.action_kind == "wait"
        assert provider.calls == 1
        assert controller._provider is provider
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_terminal_finish_is_idempotent_only_for_the_same_owner(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "finish-owner.sqlite3")
    experiment_id = "RAP-007B2A-finish-owner"
    owner = uuid4().hex
    try:
        await store.create_supervised_execution(
            experiment_id, max_cycles=1, max_calls=1, mode="mock"
        )
        await store.start_supervised_execution(experiment_id, execution_owner=owner)
        await store.finish_supervised_execution(
            experiment_id,
            execution_owner=owner,
            execution_state="completed",
            stop_reason="cycle_limit",
        )

        await store.finish_supervised_execution(
            experiment_id,
            execution_owner=owner,
            execution_state="completed",
            stop_reason="cycle_limit",
        )
        with pytest.raises(MemoryStoreError, match="owner"):
            await store.finish_supervised_execution(
                experiment_id,
                execution_owner=uuid4().hex,
                execution_state="aborted",
                stop_reason="execution_error",
            )

        state = await store.call_budget_state(experiment_id)
        assert state["status"] == "finished"
        assert state["execution_state"] == "completed"
        assert state["stop_reason"] == "cycle_limit"
        assert state["execution_owner"] == owner
    finally:
        await store.close()
