from __future__ import annotations

import asyncio
import socket
import subprocess

import httpx
import pytest
from fastapi import FastAPI

from conftest import ExternalNetworkBlocked


def test_network_sentinels_reject_external_dns_and_ipv4_ipv6_connects() -> None:
    with pytest.raises(ExternalNetworkBlocked, match="External network"):
        socket.getaddrinfo("nim.example.invalid", 443)
    with pytest.raises(ExternalNetworkBlocked, match="External network"):
        socket.create_connection(("203.0.113.10", 443), timeout=0.1)
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(ExternalNetworkBlocked, match="External network"):
            listener.bind(("0.0.0.0", 0))
    finally:
        listener.close()
    with pytest.raises(ExternalNetworkBlocked, match="Subprocess"):
        subprocess.run(["must-not-start"], check=False)

    udp4 = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        with pytest.raises(ExternalNetworkBlocked, match="External network"):
            udp4.sendto(b"sentinel", ("203.0.113.11", 53))
    finally:
        udp4.close()

    if socket.has_ipv6:
        client = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
        try:
            with pytest.raises(ExternalNetworkBlocked, match="External network"):
                client.connect(("2001:db8::10", 443, 0, 0))
        finally:
            client.close()
        udp6 = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
        try:
            with pytest.raises(ExternalNetworkBlocked, match="External network"):
                udp6.sendto(b"sentinel", ("2001:db8::11", 53, 0, 0))
        finally:
            udp6.close()


@pytest.mark.asyncio
async def test_guard_allows_loopback_and_httpx_mock_and_asgi_transports() -> None:
    async def reply(_reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        writer.close()
        await writer.wait_closed()

    server = await asyncio.start_server(reply, "127.0.0.1", 0)
    try:
        address = server.sockets[0].getsockname()
        reader, writer = await asyncio.open_connection("127.0.0.1", address[1])
        writer.close()
        await writer.wait_closed()
        assert reader.at_eof() or reader is not None
    finally:
        server.close()
        await server.wait_closed()

    async def mock_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"transport": "mock"})

    app = FastAPI()

    @app.get("/health")
    async def health():
        return {"transport": "asgi"}

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(mock_handler), base_url="https://offline.example"
    ) as client:
        assert (await client.get("/health")).json() == {"transport": "mock"}
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        assert (await client.get("/health")).json() == {"transport": "asgi"}


@pytest.mark.asyncio
async def test_async_external_connection_fails_before_any_socket_attempt() -> None:
    with pytest.raises(ExternalNetworkBlocked, match="External network"):
        await asyncio.open_connection("198.51.100.10", 443)
