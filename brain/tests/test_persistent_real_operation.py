from __future__ import annotations

import asyncio
import builtins
import io
import json
import sys
import time
from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.experiments.persistent_world3d import PersistentWorld3DRuntime
from app.memory.sqlite_store import MemoryStoreError
from app.persistent_v1_app import NIM_ENDPOINT, NIM_MODEL, create_app
from app.providers.nvidia_nim import NvidiaNimProvider
from app.providers.persistent_real_operation import (
    PersistentRealNimProvider, PersistentRealOperationScope,
)
from app.security import local_authorization
from app.security.local_authorization import LocalOperatorApproval
from app.security.single_real_operation_lock import SingleRealOperationLock


def _authorized_client(app, client):
    return TestClient(app, client=client, headers={
        "Authorization": f"Bearer {app.state.observatory_token}",
    })


def scope_for(runtime: PersistentWorld3DRuntime, operation_id: str = "real-op-1") -> PersistentRealOperationScope:
    return PersistentRealOperationScope(
        operation_id=operation_id, session_id=runtime.session_id, agent_id=runtime.memory.agent_id,
        environment_id=runtime.world.environment_id, provider="nvidia-nim", model=NIM_MODEL,
        endpoint=NIM_ENDPOINT, max_calls=2, max_tokens=100_000, max_real_seconds=30,
        max_output_tokens=32,
        max_simulation_us=3600_000_000, max_actions=2,
    )


@pytest.mark.asyncio
async def test_operation_reserves_before_mock_transport_and_never_refunds_failed_attempt(tmp_path):
    runtime = await PersistentWorld3DRuntime.create(tmp_path / "real-op.sqlite3")
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(503, request=request, json={"error": "offline mock"})

    try:
        scope = scope_for(runtime)
        await runtime.memory.prepare_persistent_real_operation(scope.as_record())
        with pytest.raises(MemoryStoreError):
            await runtime.memory.reserve_persistent_real_call(
                scope.operation_id, cycle_id="unauthorized", token_reservation=100,
            )
        with pytest.raises(MemoryStoreError):
            await runtime.memory.authorize_persistent_real_operation(scope.operation_id, "wrong", "operator")
        await runtime.memory.authorize_persistent_real_operation(scope.operation_id, scope.digest(), "operator")
        operation = await runtime.memory.start_persistent_real_operation(scope.operation_id)
        settings = Settings(
            _env_file=None, nvidia_api_key="mock-key", nvidia_model=NIM_MODEL,
            nvidia_base_url=NIM_ENDPOINT, nvidia_max_tokens=32,
        )
        raw = NvidiaNimProvider(settings, transport=httpx.MockTransport(handler))
        provider = PersistentRealNimProvider(
            raw, runtime.memory, scope.operation_id, max_tokens=scope.max_tokens,
            max_output_tokens=settings.nvidia_max_tokens,
        )
        provider.bind_cycle("cycle-1")
        from app.providers.nvidia_nim import ProviderRequestError
        with pytest.raises(ProviderRequestError):
            await provider.complete("decision context")
        state = await runtime.memory.persistent_real_operation(scope.operation_id)
        assert len(requests) == 1
        assert state["calls_reserved"] == 1
        assert state["tokens_reserved"] == len("decision context".encode()) + 64 + 32
        assert (await runtime.memory.persistent_real_operation(scope.operation_id))["status"] == "running"
        from app.providers.base import RealExecutionBlocked
        with pytest.raises(RealExecutionBlocked):
            await provider.complete("decision context")  # duplicate cycle identity fails closed
        assert len(requests) == 1
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_global_deadline_during_transport_is_bounded_and_unknown_usage_is_not_refunded(tmp_path):
    runtime = await PersistentWorld3DRuntime.create(tmp_path / "request-deadline.sqlite3")
    try:
        scope = PersistentRealOperationScope(**{
            **scope_for(runtime).__dict__, "request_timeout_seconds": 5,
            "max_real_seconds": 1,
        })
        await runtime.memory.prepare_persistent_real_operation(scope.as_record())
        await runtime.memory.authorize_persistent_real_operation(scope.operation_id, scope.digest(), "operator")
        await runtime.memory.start_persistent_real_operation(scope.operation_id)

        settings = Settings(
            _env_file=None, nvidia_api_key="mock-key", nvidia_model=NIM_MODEL,
            nvidia_base_url=NIM_ENDPOINT, nvidia_max_tokens=32, nvidia_timeout_seconds=5,
        )
        provider = PersistentRealNimProvider(
            NvidiaNimProvider(settings, transport=httpx.MockTransport(
                lambda request: httpx.Response(200, request=request, json={})
            )),
            runtime.memory, scope.operation_id, max_tokens=scope.max_tokens,
            max_output_tokens=settings.nvidia_max_tokens,
        )
        async def stalled_request(prompt: str):
            await asyncio.sleep(2)
        provider._provider.complete = stalled_request
        provider.bind_cycle("deadline-cycle")
        started = time.monotonic()
        from app.providers.nvidia_nim import ProviderRequestError
        with pytest.raises(ProviderRequestError):
            await provider.complete("small prompt")
        assert time.monotonic() - started < 1.8
        assert provider.last_error_type == "RequestDeadlineExceeded"
        assert provider.last_error_stage == "overall_request"
        operation = await runtime.memory.persistent_real_operation(scope.operation_id)
        assert operation["calls_reserved"] == 1
        assert operation["tokens_reported"] == 0
        assert operation["tokens_reserved"] > 0
        attempt = (await runtime.memory._fetchall(
            "SELECT outcome,reported_tokens FROM persistent_real_attempts WHERE operation_id=?",
            (scope.operation_id,),
        ))[0]
        assert attempt["outcome"] == "failed" and attempt["reported_tokens"] is None
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_persistent_provider_error_stops_before_another_cognitive_cycle(tmp_path):
    runtime = await PersistentWorld3DRuntime.create(tmp_path / "no-provider-retry.sqlite3")
    try:
        initial = await runtime.run(cycles=1, timeout_seconds=10)
        cycle = await runtime.memory.cognitive_cycle(initial["last_cycle_completed"]["cycle_id"])
        scope = scope_for(runtime)
        await runtime.memory.prepare_persistent_real_operation(scope.as_record())
        await runtime.memory.authorize_persistent_real_operation(scope.operation_id, scope.digest(), "operator")
        await runtime.memory.start_persistent_real_operation(scope.operation_id)
        failed = cycle.model_copy(update={
            "cycle_id": uuid4(), "status": "provider_error", "result_status": None,
            "result_error_code": "provider_timeout", "action_kind": None,
        })
        runtime.orchestrator.run_manual = AsyncMock(return_value=failed)

        result = await runtime.run(cycles=5, timeout_seconds=10, real_operation_id=scope.operation_id)

        assert result["stop_reason"] == "provider_timeout"
        assert runtime.orchestrator.run_manual.await_count == 1
        stored = await runtime.memory.persistent_real_operation(scope.operation_id)
        assert stored["calls_reserved"] == 0
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_operator_cancellation_during_request_keeps_unknown_usage_reserved(tmp_path):
    runtime = await PersistentWorld3DRuntime.create(tmp_path / "cancel-provider-request.sqlite3")
    try:
        scope = scope_for(runtime)
        await runtime.memory.prepare_persistent_real_operation(scope.as_record())
        await runtime.memory.authorize_persistent_real_operation(scope.operation_id, scope.digest(), "operator")
        await runtime.memory.start_persistent_real_operation(scope.operation_id)
        settings = Settings(
            _env_file=None, nvidia_api_key="mock-key", nvidia_model=NIM_MODEL,
            nvidia_base_url=NIM_ENDPOINT, nvidia_max_tokens=32,
        )
        provider = PersistentRealNimProvider(
            NvidiaNimProvider(settings, transport=httpx.MockTransport(
                lambda request: httpx.Response(200, request=request, json={})
            )),
            runtime.memory, scope.operation_id, max_tokens=scope.max_tokens,
            max_output_tokens=settings.nvidia_max_tokens,
        )

        async def stalled_request(prompt: str):
            await asyncio.sleep(10)

        provider._provider.complete = stalled_request
        provider.bind_cycle("operator-cancel-cycle")
        pending = asyncio.create_task(provider.complete("small prompt"))
        await asyncio.sleep(0.02)
        pending.cancel()
        with pytest.raises(asyncio.CancelledError):
            await pending

        stored = await runtime.memory.persistent_real_operation(scope.operation_id)
        attempt = (await runtime.memory._fetchall(
            "SELECT outcome,reported_tokens FROM persistent_real_attempts WHERE operation_id=?",
            (scope.operation_id,),
        ))[0]
        assert stored["calls_reserved"] == 1 and stored["tokens_reserved"] > 0
        assert stored["tokens_reported"] == 0
        assert attempt["outcome"] == "failed" and attempt["reported_tokens"] is None
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_reported_usage_over_budget_closes_operation_before_action_response_returns(tmp_path):
    runtime = await PersistentWorld3DRuntime.create(tmp_path / "real-token-overrun.sqlite3")
    requests = []
    try:
        scope = PersistentRealOperationScope(**{
            **scope_for(runtime).__dict__, "max_calls": 1, "max_tokens": 100,
        })
        await runtime.memory.prepare_persistent_real_operation(scope.as_record())
        await runtime.memory.authorize_persistent_real_operation(scope.operation_id, scope.digest(), "operator")
        await runtime.memory.start_persistent_real_operation(scope.operation_id)
        settings = Settings(_env_file=None, nvidia_api_key="mock-key", nvidia_model=NIM_MODEL,
                            nvidia_base_url=NIM_ENDPOINT, nvidia_max_tokens=16)
        content = json.dumps({
            "objective": "Explorar", "action": {"kind": "wait", "parameters": {"ticks": 1}},
            "operational_rationale": "Offline budget test.",
        })
        raw = NvidiaNimProvider(settings, transport=httpx.MockTransport(lambda request: (
            requests.append(request), httpx.Response(200, request=request, json={
                "id": "mock", "object": "chat.completion", "created": 1, "model": NIM_MODEL,
                "choices": [{"index": 0, "finish_reason": "stop", "message": {
                    "role": "assistant", "content": content,
                }}],
                "usage": {"prompt_tokens": 80, "completion_tokens": 40, "total_tokens": 120},
            })
        )[1]))
        provider = PersistentRealNimProvider(
            raw, runtime.memory, scope.operation_id, max_tokens=100, max_output_tokens=16,
        )
        provider.bind_cycle("cycle-overrun")
        from app.providers.base import RealExecutionBlocked
        with pytest.raises(RealExecutionBlocked):
            await provider.complete("x")
        operation = await runtime.memory.persistent_real_operation(scope.operation_id)
        assert len(requests) == 1
        assert operation["status"] == "limit_reached"
        assert operation["tokens_reserved"] == operation["tokens_reported"] == 120
        with pytest.raises((RealExecutionBlocked, MemoryStoreError)):
            await runtime.memory.reserve_persistent_real_call(
                scope.operation_id, cycle_id="cycle-next", token_reservation=1,
            )
        assert len(requests) == 1
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_token_budget_stop_is_not_provider_failure_or_fallback_action(tmp_path, caplog):
    runtime = await PersistentWorld3DRuntime.create(tmp_path / "real-budget-stop.sqlite3")
    sent = []
    try:
        scope = scope_for(runtime)
        scope = PersistentRealOperationScope(**{**scope.__dict__, "max_tokens": 1000})
        await runtime.memory.prepare_persistent_real_operation(scope.as_record())
        await runtime.memory.authorize_persistent_real_operation(
            scope.operation_id, scope.digest(), "offline-test-operator",
        )
        operation = await runtime.memory.persistent_real_operation(scope.operation_id)
        settings = Settings(
            _env_file=None, nvidia_api_key="mock-key", nvidia_model=NIM_MODEL,
            nvidia_base_url=NIM_ENDPOINT, nvidia_max_tokens=32,
        )
        raw = NvidiaNimProvider(settings, transport=httpx.MockTransport(
            lambda request: sent.append(request) or httpx.Response(500, request=request),
        ))
        raw.last_validation_error_type = "InvalidJSON"
        raw.last_token_usage = {"total_tokens": 99}
        provider = PersistentRealNimProvider(
            raw, runtime.memory, scope.operation_id, max_tokens=scope.max_tokens,
            max_output_tokens=settings.nvidia_max_tokens,
        )
        runtime.install_real_provider(provider, operation)
        await runtime.memory.start_persistent_real_operation(scope.operation_id)
        result = await runtime.orchestrator.run_manual()
        assert result.status == "budget_exhausted"
        assert result.result_error_code == "real_provider_budget_exhausted"
        assert result.validation_error_type is None
        assert result.token_usage is None
        assert result.action_kind is None
        assert runtime.world.perceive().tick == 0
        assert sent == []
        assert provider.last_limit_reason == "tokens"
        operation = await runtime.memory.persistent_real_operation(scope.operation_id)
        assert operation["calls_reserved"] == operation["tokens_reserved"] == 0
        assert not any("SQLite transaction rolled back" in record.message for record in caplog.records)
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_new_real_operation_failure_streak_does_not_inherit_closed_operation(tmp_path):
    runtime = await PersistentWorld3DRuntime.create(tmp_path / "operation-failure-scope.sqlite3")
    try:
        first = await runtime.run(cycles=1, timeout_seconds=10)
        prior = await runtime.memory.cognitive_cycle(first["last_cycle_completed"]["cycle_id"])
        for _ in range(5):
            await runtime.memory.save_cognitive_cycle(prior.model_copy(update={
                "cycle_id": uuid4(), "status": "invalid_response",
                "result_status": None, "result_error_code": "MissingRequiredDecisionFields",
            }))
        scope = scope_for(runtime, "new-real-operation")
        await runtime.memory.prepare_persistent_real_operation(scope.as_record())
        await runtime.memory.authorize_persistent_real_operation(
            scope.operation_id, scope.digest(), "offline-test-operator",
        )
        await runtime.memory.start_persistent_real_operation(scope.operation_id)
        assert await runtime.memory.list_persistent_real_operation_cycles(scope.operation_id) == []
        runtime.orchestrator.run_manual = AsyncMock(return_value=SimpleNamespace(
            cycle_id=uuid4(), status="completed", objective="Validação", action_kind="wait",
            result_status="succeeded", result_error_code=None,
        ))
        result = await runtime.run(cycles=1, timeout_seconds=10,
                                   real_operation_id=scope.operation_id)
        assert result["cycles_completed"] == 1
        assert result["stop_reason"] == "cycles"
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_semantically_invalid_decision_is_recorded_without_refund(tmp_path):
    runtime = await PersistentWorld3DRuntime.create(tmp_path / "invalid-decision-ledger.sqlite3")
    request_content = json.dumps({
        "objective": "wait", "action": {"kind": "wait", "parameters": {}},
        "operational_rationale": "mock only",
    })
    try:
        scope = scope_for(runtime)
        await runtime.memory.prepare_persistent_real_operation(scope.as_record())
        await runtime.memory.authorize_persistent_real_operation(
            scope.operation_id, scope.digest(), "offline-test-operator",
        )
        await runtime.memory.start_persistent_real_operation(scope.operation_id)
        settings = Settings(_env_file=None, nvidia_api_key="mock-key", nvidia_model=NIM_MODEL,
                            nvidia_base_url=NIM_ENDPOINT, nvidia_max_tokens=32)
        raw = NvidiaNimProvider(settings, transport=httpx.MockTransport(lambda request: httpx.Response(
            200, request=request, json={
                "id": "mock", "object": "chat.completion", "created": 1, "model": NIM_MODEL,
                "choices": [{"index": 0, "finish_reason": "stop", "message": {
                    "role": "assistant", "content": request_content,
                }}],
                "usage": {"prompt_tokens": 20, "completion_tokens": 15, "total_tokens": 35},
            },
        )))
        provider = PersistentRealNimProvider(
            raw, runtime.memory, scope.operation_id, max_tokens=scope.max_tokens,
            max_output_tokens=settings.nvidia_max_tokens,
        )
        provider.bind_cycle("cycle-invalid")
        await provider.complete("offline mock")
        await provider.mark_decision_invalid(error_type="ActionParametersValidationError")
        attempt = await runtime.memory._fetchone(
            "SELECT outcome,token_reservation,reported_tokens FROM persistent_real_attempts "
            "WHERE operation_id=? AND cycle_id=?", (scope.operation_id, "cycle-invalid"),
        )
        assert tuple(attempt) == ("invalid_response", attempt["token_reservation"], 35)
        state = await runtime.memory.persistent_real_operation(scope.operation_id)
        assert state["calls_reserved"] == 1
        assert state["tokens_reported"] == 35
        assert state["tokens_reserved"] == 35
        await runtime.memory.finish_persistent_real_call(
            scope.operation_id, 1, outcome="invalid_response", reported_tokens=35,
        )
        assert (await runtime.memory.persistent_real_operation(scope.operation_id))["tokens_reported"] == 35
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_real_operation_stops_after_five_invalid_actions_using_mock_transport(tmp_path):
    runtime = await PersistentWorld3DRuntime.create(tmp_path / "five-invalid-decisions.sqlite3")
    sent = []
    invalid_decision = json.dumps({
        "objective": "Observar", "action": {
            "kind": "observe", "parameters": {"target": {"heading_degrees": 0}},
        }, "operational_rationale": "Scan frontal.",
    })

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, request=request, json={
            "id": "mock", "object": "chat.completion", "created": 1, "model": NIM_MODEL,
            "choices": [{"index": 0, "finish_reason": "stop", "message": {
                "role": "assistant", "content": invalid_decision,
            }}],
            "usage": {"prompt_tokens": 20, "completion_tokens": 15, "total_tokens": 35},
        })

    try:
        scope = scope_for(runtime, "five-invalid-operation")
        scope = PersistentRealOperationScope(**{
            **scope.__dict__, "max_calls": 5, "max_actions": 5,
        })
        await runtime.memory.prepare_persistent_real_operation(scope.as_record())
        await runtime.memory.authorize_persistent_real_operation(
            scope.operation_id, scope.digest(), "offline-test-operator",
        )
        operation = await runtime.memory.persistent_real_operation(scope.operation_id)
        settings = Settings(_env_file=None, nvidia_api_key="mock-key", nvidia_model=NIM_MODEL,
                            nvidia_base_url=NIM_ENDPOINT, nvidia_max_tokens=32)
        provider = PersistentRealNimProvider(
            NvidiaNimProvider(settings, transport=httpx.MockTransport(handler)),
            runtime.memory, scope.operation_id, max_tokens=scope.max_tokens,
            max_output_tokens=settings.nvidia_max_tokens,
        )
        runtime.install_real_provider(provider, operation)
        await runtime.memory.start_persistent_real_operation(scope.operation_id)
        result = await runtime.run(cycles=10, timeout_seconds=60,
                                   real_operation_id=scope.operation_id)
        cycles = await runtime.memory.list_persistent_real_operation_cycles(
            scope.operation_id, limit=10,
        )
        state = await runtime.memory.persistent_real_operation(scope.operation_id)
        attempts = await runtime.memory._fetchall(
            "SELECT outcome FROM persistent_real_attempts WHERE operation_id=? ORDER BY ordinal",
            (scope.operation_id,),
        )
        assert result["stop_reason"] == "failure_limit"
        assert len(cycles) == len(sent) == state["calls_reserved"] == state["actions_reserved"] == 5
        assert [row["outcome"] for row in attempts] == ["invalid_response"] * 5
        assert all(cycle.validation_error_type == "ActionParametersValidationError"
                   for cycle in cycles)
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_real_operation_limits_fail_before_any_transport(tmp_path):
    runtime = await PersistentWorld3DRuntime.create(tmp_path / "real-limits.sqlite3")
    requests = []
    try:
        scope = scope_for(runtime)
        scope = PersistentRealOperationScope(**{
            **scope.__dict__, "max_tokens": 10,
        })
        await runtime.memory.prepare_persistent_real_operation(scope.as_record())
        await runtime.memory.authorize_persistent_real_operation(scope.operation_id, scope.digest(), "operator")
        await runtime.memory.start_persistent_real_operation(scope.operation_id)
        settings = Settings(_env_file=None, nvidia_api_key="mock-key", nvidia_model=NIM_MODEL,
                            nvidia_base_url=NIM_ENDPOINT, nvidia_max_tokens=32)
        provider = PersistentRealNimProvider(
            NvidiaNimProvider(settings, transport=httpx.MockTransport(
                lambda request: (requests.append(request), httpx.Response(200, request=request))[1]
            )), runtime.memory, scope.operation_id, max_tokens=scope.max_tokens,
            max_output_tokens=settings.nvidia_max_tokens,
        )
        provider.bind_cycle("cycle-1")
        from app.providers.base import RealExecutionBlocked
        with pytest.raises(RealExecutionBlocked):
            await provider.complete("prompt")
        assert requests == []
        state = await runtime.memory.persistent_real_operation(scope.operation_id)
        assert state["calls_reserved"] == 0
        assert state["tokens_reserved"] == 0
    finally:
        await runtime.close()


def test_real_operation_api_requires_tty_scope_and_uses_only_mock_transport(tmp_path, monkeypatch):
    sent = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        content = json.dumps({
            "objective": "wait within authorized operation",
            "action": {"kind": "wait", "parameters": {}},
            "operational_rationale": "Bounded offline verification.", "hypothesis": None,
        })
        return httpx.Response(200, request=request, json={
            "id": "offline-test", "object": "chat.completion", "created": 1, "model": NIM_MODEL,
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": content}}],
            "usage": {"prompt_tokens": 44, "completion_tokens": 27, "total_tokens": 71},
        })

    monkeypatch.setenv("NVIDIA_API_KEY", "offline-only-test-key")
    class TestTTY(io.StringIO):
        def isatty(self):
            return True

    monkeypatch.setattr(local_authorization.sys, "stdin", TestTTY())
    monkeypatch.setattr(local_authorization.sys, "stdout", TestTTY())
    monkeypatch.setattr(local_authorization.os, "getlogin", lambda: "offline-test-operator")
    settings = Settings(_env_file=None, nvidia_api_key=None, nvidia_model=NIM_MODEL,
                        nvidia_base_url=NIM_ENDPOINT)
    app = create_app(
        database_path=tmp_path / "real-api.sqlite3", settings=settings,
        real_operation_lock_path=tmp_path / "one-operation.lock",
        real_provider_factory=lambda value: NvidiaNimProvider(
            value, transport=httpx.MockTransport(handler),
        ),
    )
    with _authorized_client(app, ("127.0.0.1", 45110)) as client:
        created = client.post("/v1/existences?max_total_cycles=4&max_total_inferences=4").json()
        session = created["session_id"]
        limits = {"max_calls": 1, "max_tokens": 100_000, "max_real_seconds": 30,
                  "max_simulation_seconds": 3600, "max_actions": 1}
        prepared = client.post(f"/v1/existences/{session}/real-operations", json=limits)
        assert prepared.status_code == 200, prepared.text
        assert prepared.json()["scope"]["request_timeout_seconds"] == 60.0
        op_id = prepared.json()["operation_id"]
        phrase = prepared.json()["confirmation_phrase"]
        monkeypatch.setattr(builtins, "input", lambda _prompt: phrase)
        assert prepared.json()["scope"]["max_concurrent_operations"] == 1
        assert client.post(f"/v1/existences/{session}/real-operations/{op_id}/start").status_code == 403
        authorized = client.post(f"/v1/existences/{session}/real-operations/{op_id}/authorize")
        assert authorized.status_code == 200, authorized.text
        assert authorized.json()["status"] == "authorized"
        started = client.post(f"/v1/existences/{session}/real-operations/{op_id}/start")
        assert started.status_code == 200, started.text
        for _ in range(100):
            state = client.get(f"/v1/existences/{session}/real-operations/{op_id}").json()
            if state["status"] != "running":
                break
            time.sleep(0.02)
        assert state["status"] == "limit_reached"
        assert state["calls_reserved"] == 1
        assert state["tokens_reported"] == 71
        assert len(sent) == 1
        assert "offline-only-test-key" not in json.dumps(state)


def test_os_lock_limits_real_operations_across_independent_databases(tmp_path):
    path = tmp_path / "real.lock"
    first, second = SingleRealOperationLock(path), SingleRealOperationLock(path)
    assert first.acquire()
    assert not second.acquire()
    first.release()
    assert second.acquire()
    second.release()


@pytest.mark.asyncio
async def test_simulated_time_gate_rejects_action_before_world_commit(tmp_path):
    runtime = await PersistentWorld3DRuntime.create(tmp_path / "real-sim-time.sqlite3")
    try:
        scope = scope_for(runtime)
        scope = PersistentRealOperationScope(**{**scope.__dict__, "max_simulation_us": 1})
        operation = await runtime.memory.prepare_persistent_real_operation(scope.as_record())
        settings = Settings(_env_file=None, nvidia_api_key="mock-key", nvidia_model=NIM_MODEL,
                            nvidia_base_url=NIM_ENDPOINT, nvidia_max_tokens=32)
        provider = PersistentRealNimProvider(
            NvidiaNimProvider(settings, transport=httpx.MockTransport(
                lambda request: httpx.Response(500, request=request),
            )), runtime.memory, scope.operation_id, max_tokens=scope.max_tokens,
            max_output_tokens=settings.nvidia_max_tokens,
        )
        await runtime.memory.authorize_persistent_real_operation(
            scope.operation_id, scope.digest(), "operator",
        )
        operation = await runtime.memory.persistent_real_operation(scope.operation_id)
        runtime.install_real_provider(provider, operation)
        operation = await runtime.memory.start_persistent_real_operation(scope.operation_id)
        before = runtime.world.checkpoint_payload()
        assert not await runtime.orchestrator.action_admission("wait", {})
        assert runtime.world.checkpoint_payload() == before
    finally:
        await runtime.close()


def test_persistent_real_authorization_requires_tty_before_provider_creation(tmp_path, monkeypatch):
    monkeypatch.setattr(local_authorization.sys, "stdin", SimpleNamespace(isatty=lambda: False))
    monkeypatch.setattr(local_authorization.sys, "stdout", SimpleNamespace(isatty=lambda: False))
    factory_calls = []
    app = create_app(
        database_path=tmp_path / "real-no-tty.sqlite3",
        real_operation_lock_path=tmp_path / "no-tty.lock",
        real_provider_factory=lambda settings: factory_calls.append(settings),
    )
    with _authorized_client(app, ("127.0.0.1", 45111)) as client:
        session = client.post("/v1/existences").json()["session_id"]
        prepared = client.post(f"/v1/existences/{session}/real-operations", json={
            "max_calls": 1, "max_tokens": 100_000, "max_real_seconds": 30,
            "max_simulation_seconds": 60, "max_actions": 1,
        }).json()
        denied = client.post(
            f"/v1/existences/{session}/real-operations/{prepared['operation_id']}/authorize",
        )
        assert denied.status_code == 403
        assert factory_calls == []


def test_restart_invalidates_persistent_real_authorization(tmp_path, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "offline-only-test-key")
    monkeypatch.setattr(
        LocalOperatorApproval, "request",
        classmethod(lambda cls, scope: LocalOperatorApproval(
            scope.digest(), "offline-test-operator", local_authorization._APPROVAL_SEAL,
        )),
    )
    app = create_app(
        database_path=tmp_path / "real-restart.sqlite3",
        real_operation_lock_path=tmp_path / "restart.lock",
        real_provider_factory=lambda settings: NvidiaNimProvider(
            settings, transport=httpx.MockTransport(
                lambda request: httpx.Response(500, request=request),
            ),
        ),
    )
    with _authorized_client(app, ("127.0.0.1", 45112)) as first:
        session = first.post("/v1/existences").json()["session_id"]
        prepared = first.post(f"/v1/existences/{session}/real-operations", json={
            "max_calls": 1, "max_tokens": 100_000, "max_real_seconds": 30,
            "max_simulation_seconds": 60, "max_actions": 1,
        }).json()
        operation_id = prepared["operation_id"]
        assert first.post(
            f"/v1/existences/{session}/real-operations/{operation_id}/authorize",
        ).status_code == 200
    with _authorized_client(app, ("127.0.0.1", 45113)) as restarted:
        assert restarted.post(f"/v1/existences/{session}/resume").status_code == 200
        state = restarted.get(
            f"/v1/existences/{session}/real-operations/{operation_id}",
        )
        assert state.json()["status"] == "interrupted"
        assert restarted.post(
            f"/v1/existences/{session}/real-operations/{operation_id}/start",
        ).status_code == 403
