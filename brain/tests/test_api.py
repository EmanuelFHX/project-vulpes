from app.api.routes import health
from app.main import app
from app.schemas.contracts import ClientMessage, ServerMessage
import asyncio
from httpx import ASGITransport, AsyncClient


def test_health_returns_ok() -> None:
    assert "get" in app.openapi()["paths"]["/health"]
    assert health() == {"status": "ok"}
    paths = app.openapi()["paths"]
    assert "/observatory/cycles" in paths
    assert "/experiments/runs" in paths
    assert "/observatory/experiments/{experiment_id}" in paths


def test_control_routes_reject_non_loopback_clients() -> None:
    async def request_remote():
        async with AsyncClient(
            transport=ASGITransport(app=app, client=("198.51.100.10", 12345)),
            base_url="http://raposa.test",
        ) as client:
            return await client.get("/observatory/sessions")

    response = asyncio.run(request_remote())
    assert response.status_code == 403


def test_observatory_serves_local_page() -> None:
    async def request_page():
        async with AsyncClient(
            transport=ASGITransport(app=app, client=("127.0.0.1", 12345)),
            base_url="http://127.0.0.1",
        ) as client:
            return await client.get("/observatory")

    response = asyncio.run(request_page())
    assert response.status_code == 200
    assert "Observatório Cognitivo" in response.text
    assert "reasoning_content" not in response.text


def test_websocket_ping_pong_contract() -> None:
    message = ClientMessage(type="ping")
    response = ServerMessage(type="pong", request_id=message.request_id)
    assert response.request_id == message.request_id
    assert response.type == "pong"


def test_websocket_contract_rejects_unimplemented_messages() -> None:
    from pydantic import ValidationError

    try:
        ClientMessage(type="move")
    except ValidationError:
        return
    raise AssertionError("A mensagem não implementada deveria ser rejeitada.")
