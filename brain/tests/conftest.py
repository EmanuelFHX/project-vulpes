"""Process-local network guard for the test suite; operating-system isolation is separate."""

from __future__ import annotations

import ipaddress
import asyncio
import multiprocessing
import os
import socket
import subprocess

import pytest

from app.config import Settings


os.environ.pop("NVIDIA_API_KEY", None)
# Tests never read the operator's dotenv file, even when a test calls Settings().
Settings.model_config["env_file"] = None


class ExternalNetworkBlocked(RuntimeError):
    """Raised when test code attempts DNS or a socket connection off loopback."""


def _ip_address(value: str | bytes):
    host = value.decode("ascii") if isinstance(value, bytes) else value
    if "%" in host:
        host = host.split("%", 1)[0]
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        return None


def _ensure_loopback(host: str | bytes) -> None:
    address = _ip_address(host)
    if address is None or not address.is_loopback:
        raise ExternalNetworkBlocked("External network access is disabled during tests.")


def _normalize_name(host: str | bytes) -> str:
    value = host.decode("ascii") if isinstance(host, bytes) else host
    return value.rstrip(".").lower()


@pytest.fixture(autouse=True)
def block_external_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Allow local TCP, deny external DNS and IPv4/IPv6 connects in this process."""
    original_getaddrinfo = socket.getaddrinfo
    original_gethostbyname = socket.gethostbyname
    original_gethostbyname_ex = socket.gethostbyname_ex
    original_gethostbyaddr = socket.gethostbyaddr
    original_getnameinfo = socket.getnameinfo
    original_connect = socket.socket.connect
    original_connect_ex = socket.socket.connect_ex
    original_bind = socket.socket.bind
    original_sendto = socket.socket.sendto
    original_sendmsg = getattr(socket.socket, "sendmsg", None)
    original_create_connection = asyncio.BaseEventLoop.create_connection
    original_proactor_sock_connect = getattr(
        asyncio.proactor_events.BaseProactorEventLoop, "sock_connect", None
    )
    original_selector_sock_connect = getattr(
        asyncio.selector_events.BaseSelectorEventLoop, "sock_connect", None
    )

    def ensure_local_host(host):
        if host is None:
            return
        if _normalize_name(host) == "localhost":
            results = original_getaddrinfo(host, 0, socket.AF_UNSPEC, socket.SOCK_STREAM)
            for family, _kind, _protocol, _canonical, sockaddr in results:
                if family in (socket.AF_INET, socket.AF_INET6):
                    _ensure_loopback(sockaddr[0])
            return
        _ensure_loopback(host)

    def guarded_getaddrinfo(host, port, *args, **kwargs):
        if host is not None:
            normalized = host.decode("ascii") if isinstance(host, bytes) else host
            if normalized.rstrip(".").lower() != "localhost":
                _ensure_loopback(host)
        results = original_getaddrinfo(host, port, *args, **kwargs)
        if host is not None:
            for family, _kind, _protocol, _canonical, sockaddr in results:
                if family in (socket.AF_INET, socket.AF_INET6):
                    _ensure_loopback(sockaddr[0])
        return results

    def guarded_gethostbyname(host):
        if _normalize_name(host) != "localhost":
            _ensure_loopback(host)
        result = original_gethostbyname(host)
        _ensure_loopback(result)
        return result

    def guarded_gethostbyname_ex(host):
        if _normalize_name(host) != "localhost":
            _ensure_loopback(host)
        name, aliases, addresses = original_gethostbyname_ex(host)
        for address in addresses:
            _ensure_loopback(address)
        return name, aliases, addresses

    def guarded_gethostbyaddr(address):
        _ensure_loopback(address)
        return original_gethostbyaddr(address)

    def guarded_getnameinfo(sockaddr, flags):
        _ensure_loopback(sockaddr[0])
        return original_getnameinfo(sockaddr, flags)

    def checked_sockaddr(sock: socket.socket, address):
        if sock.family not in (socket.AF_INET, socket.AF_INET6):
            return address
        host = address[0]
        parsed = _ip_address(host) if isinstance(host, (str, bytes)) else None
        if parsed is not None:
            if not parsed.is_loopback:
                raise ExternalNetworkBlocked(
                    "External network access is disabled during tests."
                )
            return address
        if _normalize_name(host) != "localhost":
            raise ExternalNetworkBlocked("External network access is disabled during tests.")
        results = original_getaddrinfo(
            host, address[1], sock.family, sock.type, sock.proto
        )
        for family, _kind, _protocol, _canonical, resolved in results:
            if family in (socket.AF_INET, socket.AF_INET6):
                _ensure_loopback(resolved[0])
                if family == sock.family:
                    return resolved
        raise ExternalNetworkBlocked("Localhost did not resolve to a loopback address.")

    def guarded_connect(sock: socket.socket, address) -> None:
        return original_connect(sock, checked_sockaddr(sock, address))

    def guarded_connect_ex(sock: socket.socket, address) -> int:
        return original_connect_ex(sock, checked_sockaddr(sock, address))

    def guarded_bind(sock: socket.socket, address) -> None:
        return original_bind(sock, checked_sockaddr(sock, address))

    def guarded_sendto(sock: socket.socket, data, *args) -> int:
        if args:
            args = (*args[:-1], checked_sockaddr(sock, args[-1]))
        return original_sendto(sock, data, *args)

    def guarded_sendmsg(sock: socket.socket, buffers, ancdata=(), flags=0, address=None):
        if address is not None:
            address = checked_sockaddr(sock, address)
        return original_sendmsg(sock, buffers, ancdata, flags, address)

    async def guarded_create_connection(
        loop, protocol_factory, host=None, port=None, *args, **kwargs
    ):
        ensure_local_host(host)
        return await original_create_connection(
            loop, protocol_factory, host, port, *args, **kwargs
        )

    def wrap_async_sock_connect(original):
        async def guarded_async_sock_connect(loop, sock, address):
            return await original(loop, sock, checked_sockaddr(sock, address))

        return guarded_async_sock_connect

    def block_subprocess(*_args, **_kwargs):
        raise ExternalNetworkBlocked("Subprocess execution is disabled during tests.")

    monkeypatch.setattr(socket, "getaddrinfo", guarded_getaddrinfo)
    monkeypatch.setattr(socket, "gethostbyname", guarded_gethostbyname)
    monkeypatch.setattr(socket, "gethostbyname_ex", guarded_gethostbyname_ex)
    monkeypatch.setattr(socket, "gethostbyaddr", guarded_gethostbyaddr)
    monkeypatch.setattr(socket, "getnameinfo", guarded_getnameinfo)
    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", guarded_connect_ex)
    monkeypatch.setattr(socket.socket, "bind", guarded_bind)
    monkeypatch.setattr(socket.socket, "sendto", guarded_sendto)
    if original_sendmsg is not None:
        monkeypatch.setattr(socket.socket, "sendmsg", guarded_sendmsg)
    monkeypatch.setattr(asyncio.BaseEventLoop, "create_connection", guarded_create_connection)
    if original_proactor_sock_connect is not None:
        monkeypatch.setattr(
            asyncio.proactor_events.BaseProactorEventLoop,
            "sock_connect",
            wrap_async_sock_connect(original_proactor_sock_connect),
        )
    if original_selector_sock_connect is not None:
        monkeypatch.setattr(
            asyncio.selector_events.BaseSelectorEventLoop,
            "sock_connect",
            wrap_async_sock_connect(original_selector_sock_connect),
        )
    monkeypatch.setattr(subprocess, "Popen", block_subprocess)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", block_subprocess)
    monkeypatch.setattr(asyncio, "create_subprocess_shell", block_subprocess)
    monkeypatch.setattr(multiprocessing.process.BaseProcess, "start", block_subprocess)
    monkeypatch.setattr(os, "system", block_subprocess)
    monkeypatch.setattr(os, "popen", block_subprocess)
    if hasattr(os, "startfile"):
        monkeypatch.setattr(os, "startfile", block_subprocess)
