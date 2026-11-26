"""TTY-bound, operation-specific consent for the local single-operator model."""

from __future__ import annotations

import getpass
import hashlib
import hmac
import json
import os
import sys
from dataclasses import asdict, dataclass

from app.providers.base import RealExecutionBlocked


_APPROVAL_SEAL = object()


@dataclass(frozen=True)
class AuthorizationScope:
    experiment_id: str
    session_id: str
    max_cycles: int
    max_calls: int
    model: str
    base_url: str

    def digest(self) -> str:
        payload = json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class LocalOperatorApproval:
    """Opaque, single-use result of an explicit local terminal confirmation."""

    __slots__ = ("_scope_digest", "_operator_id", "_seal", "_consumed")

    def __init__(self, scope_digest: str, operator_id: str, seal: object) -> None:
        if seal is not _APPROVAL_SEAL:
            raise TypeError("LocalOperatorApproval can only be issued by the local TTY flow.")
        self._scope_digest = scope_digest
        self._operator_id = operator_id
        self._seal = seal
        self._consumed = False

    @staticmethod
    def confirmation_phrase(scope: AuthorizationScope) -> str:
        return f"AUTORIZO {scope.experiment_id} {scope.digest()[:12].upper()}"

    @classmethod
    def request(cls, scope: AuthorizationScope) -> LocalOperatorApproval:
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            raise RealExecutionBlocked("Real authorization requires an interactive local terminal.")
        try:
            operator_id = os.getlogin()
        except OSError:
            raise RealExecutionBlocked("The local terminal operator could not be identified.") from None
        if not operator_id or len(operator_id) > 80 or any(ord(char) < 0x20 for char in operator_id):
            raise RealExecutionBlocked("The local terminal operator identity is unavailable.")

        print("Confirme a operação real supervisionada abaixo:")
        print(json.dumps(asdict(scope), ensure_ascii=False, sort_keys=True))
        phrase = cls.confirmation_phrase(scope)
        response = input(f"Digite exatamente {phrase}: ")
        if not hmac.compare_digest(response, phrase):
            raise RealExecutionBlocked("The local operation confirmation did not match.")
        return cls(scope.digest(), operator_id, _APPROVAL_SEAL)

    @property
    def operator_id(self) -> str:
        return self._operator_id

    def matches(self, scope: AuthorizationScope) -> bool:
        return (
            self._seal is _APPROVAL_SEAL
            and not self._consumed
            and hmac.compare_digest(self._scope_digest, scope.digest())
        )

    def consume(self, scope: AuthorizationScope) -> None:
        if not self.matches(scope):
            raise RealExecutionBlocked("The local authorization is invalid, reused, or out of scope.")
        self._consumed = True
