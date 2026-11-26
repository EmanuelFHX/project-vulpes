"""In-process capability for a call reserved by the supervised budget path."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from collections.abc import Iterator

from app.providers.base import RealExecutionBlocked


@dataclass(frozen=True)
class _ReservedProviderCall:
    experiment_id: str
    session_id: str
    execution_owner: str
    ordinal: int
    model: str
    base_url: str


_active_call: ContextVar[_ReservedProviderCall | None] = ContextVar(
    "raposa_reserved_provider_call", default=None
)


@contextmanager
def _reserved_provider_call(
    *,
    experiment_id: str,
    session_id: str,
    execution_owner: str,
    ordinal: int,
    model: str,
    base_url: str,
) -> Iterator[None]:
    if not execution_owner or ordinal < 1:
        raise RealExecutionBlocked("External provider admission requires a durable reservation.")
    permit = _ReservedProviderCall(
        experiment_id, session_id, execution_owner, ordinal, model, base_url
    )
    token = _active_call.set(permit)
    try:
        yield
    finally:
        _active_call.reset(token)


def require_provider_admission(*, model: str, base_url: str) -> None:
    permit = _active_call.get()
    if permit is None or permit.model != model or permit.base_url != base_url:
        raise RealExecutionBlocked(
            "NVIDIA NIM calls require a matching supervised authorization and reserved budget."
        )
