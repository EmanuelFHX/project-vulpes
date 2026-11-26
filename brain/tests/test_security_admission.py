import asyncio

import httpx
import pytest

from app.config import Settings
from app.providers.base import RealExecutionBlocked
from app.providers.endpoints import InvalidProviderEndpoint, canonicalize_nvidia_endpoint
from app.providers.nvidia_nim import NvidiaNimProvider
from app.providers.mock import ScriptedMockProvider
from app.experiments.supervised import SupervisedExecutionService
from app.memory.sqlite_store import SQLiteMemoryStore


@pytest.mark.parametrize("url", [
    "http://integrate.api.nvidia.com/v1",
    "https://integrate.api.nvidia.com.attacker.test/v1",
    "https://user@integrate.api.nvidia.com/v1",
    "https://integrate.api.nvidia.com:444/v1",
    "https://integrate.api.nvidia.com/v2",
    "https://integrate.api.nvidia.com/v1?redirect=1",
    "https://integrate.api.nvidia.com/v1#x",
    "https://[invalid/v1",
])
def test_untrusted_or_ambiguous_endpoints_are_rejected(url):
    with pytest.raises(InvalidProviderEndpoint):
        canonicalize_nvidia_endpoint(url)


def test_only_official_endpoint_is_trusted_by_default():
    assert canonicalize_nvidia_endpoint("https://integrate.api.nvidia.com/v1/") == (
        "https://integrate.api.nvidia.com/v1"
    )
    with pytest.raises(InvalidProviderEndpoint):
        canonicalize_nvidia_endpoint("https://mock.test/v1")


def test_redirect_is_not_followed_and_test_endpoint_has_no_network():
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(302, headers={"Location": "https://attacker.test/steal"})

    settings = Settings(
        _env_file=None, nvidia_api_key="sentinel-key", nvidia_model="mock/model",
        nvidia_base_url="https://local.test/v1",
    )
    provider = NvidiaNimProvider(settings, transport=httpx.MockTransport(handler))

    async def run():
        with pytest.raises(Exception):
            await provider.complete("offline")

    asyncio.run(run())
    assert len(requests) == 1
    assert str(requests[0].url) == "https://local.test/v1/chat/completions"


@pytest.mark.asyncio
async def test_direct_production_provider_requires_admission_before_network(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "direct-call.sqlite3")
    settings = Settings(_env_file=None, nvidia_api_key="sentinel-key")
    provider = NvidiaNimProvider(settings)
    try:
        with pytest.raises(RealExecutionBlocked):
            await provider.complete("must not send")
    finally:
        await store.close()
