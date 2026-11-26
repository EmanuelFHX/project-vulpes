"""Standalone local-only FastAPI app for the mock live viewer; it never loads brain/.env."""

from contextlib import asynccontextmanager
from ipaddress import ip_address
from logging import getLogger
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import SecretStr

from app.api.routes import router
from app.config import Settings
from app.experiments.live_demo import LiveDemoService
from app.live.events import LiveEventHub
from app.logging_config import configure_logging

ROOT = Path(__file__).resolve().parents[2]
# Explicit settings keep this demonstration independent from .env and NVIDIA credentials.
settings = Settings(
    _env_file=None,
    nvidia_api_key=SecretStr("disabled-for-mock-demo"),
)
configure_logging(settings.log_level)
logger = getLogger(__name__)


@asynccontextmanager
async def lifespan(application: FastAPI):
    hub = LiveEventHub()
    with TemporaryDirectory(prefix="raposa-live-demo-") as scratch:
        database_path = Path(scratch) / "live-demo.sqlite3"
        demo = LiveDemoService(settings, hub, database_path)
        application.state.live_events = hub
        application.state.live_demo = demo
        application.state.experiments = None
        logger.info("Live mock demo started; provider=%s", "mock.scripted")
        try:
            yield
        finally:
            await demo.close()
            logger.info("Live mock demo stopped.")


app = FastAPI(title="Raposa Artificial Live Mock Demo", version="1.0.0", lifespan=lifespan)
app.include_router(router)


@app.middleware("http")
async def restrict_demo_to_loopback(request, call_next):
    if request.url.path.startswith("/live-demo"):
        host = request.client.host if request.client else ""
        try:
            if not ip_address(host).is_loopback:
                return JSONResponse(status_code=403, content={"detail": "Local access only."})
        except ValueError:
            return JSONResponse(status_code=403, content={"detail": "Local access only."})
    return await call_next(request)
