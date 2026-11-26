"""Strict NVIDIA endpoint validation shared by authorization and transport."""

from urllib.parse import urlsplit


NVIDIA_NIM_BASE_URL = "https://integrate.api.nvidia.com/v1"
_NVIDIA_HOST = "integrate.api.nvidia.com"


class InvalidProviderEndpoint(ValueError):
    """The configured endpoint is malformed or outside the trusted endpoint set."""


def canonicalize_nvidia_endpoint(value: str, *, allow_test_transport: bool = False) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise InvalidProviderEndpoint("NVIDIA endpoint must be a non-empty canonical URL.")
    if any(ord(char) < 0x20 or char == "\\" for char in value):
        raise InvalidProviderEndpoint("NVIDIA endpoint contains invalid characters.")
    try:
        parsed = urlsplit(value)
        host = parsed.hostname
        port = parsed.port
    except ValueError:
        raise InvalidProviderEndpoint("NVIDIA endpoint is malformed.") from None

    if (
        parsed.scheme.lower() != "https"
        or not host
        or parsed.username is not None
        or parsed.password is not None
        or port not in (None, 443)
        or parsed.path not in ("/v1", "/v1/")
        or parsed.query
        or parsed.fragment
    ):
        raise InvalidProviderEndpoint("NVIDIA endpoint must use the approved HTTPS /v1 form.")

    host = host.lower()
    trusted = host == _NVIDIA_HOST
    test_only = allow_test_transport and host.endswith(".test")
    if not (trusted or test_only):
        raise InvalidProviderEndpoint("NVIDIA endpoint host is not on the trusted allowlist.")
    return f"https://{host}/v1"
