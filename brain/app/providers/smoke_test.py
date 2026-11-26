"""Smoke test manual: uma chamada, sem streaming e sem retries automáticos."""

import asyncio
import json
import sys

from app.config import get_settings
from app.providers.base import RealExecutionBlocked
from app.providers.nvidia_nim import NvidiaNimProvider


async def main() -> int:
    raise RealExecutionBlocked("The standalone NVIDIA smoke test is disabled in this security phase.")
    provider = NvidiaNimProvider(get_settings())
    prompt = (
        "A raposa está em uma clareira desconhecida. Há uma trilha que segue até um córrego "
        "e uma moita que pode ocultar algo. Escolha uma única ação inicial: (A) observar a "
        "moita à distância; (B) aproximar-se do córrego pela trilha; (C) entrar na moita. "
        "Forneça a ação escolhida e uma justificativa operacional curta."
    )
    try:
        result = await provider.complete(prompt)
    except Exception as exc:
        print(
            json.dumps(
                {
                    "status": "error",
                    "error_type": type(exc).__name__,
                    "message": "Smoke test failed; no retry was attempted.",
                    "latency_ms": provider.last_latency_ms,
                    "token_usage": provider.last_token_usage,
                },
                ensure_ascii=False,
            )
        )
        return 1

    print(
        json.dumps(
            {
                "status": "ok",
                "final_response": result.final_response,
                "used_fallback": provider.used_fallback,
                "latency_ms": round(provider.last_latency_ms, 2)
                if provider.last_latency_ms is not None
                else None,
                "token_usage": provider.last_token_usage,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
