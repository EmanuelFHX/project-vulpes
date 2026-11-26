"""Ponto de entrada da API FastAPI."""

from contextlib import asynccontextmanager
from logging import getLogger
from ipaddress import ip_address

from fastapi import FastAPI

from app.api.routes import router
from app.config import get_settings
from app.logging_config import configure_logging
from app.cognition.controller import ExperimentController
from app.live.events import LiveEventHub
from app.experiments.live_demo import LiveDemoService
from pathlib import Path

settings = get_settings()
configure_logging(settings.log_level)
logger = getLogger(__name__)


@asynccontextmanager
async def lifespan(application: FastAPI):
    event_hub = LiveEventHub()
    controller = await ExperimentController.open(settings, event_publisher=event_hub.publish)
    demo_database = Path(__file__).resolve().parents[2] / "data" / "experiments" / "RAP-007B1-live-demo.sqlite3"
    live_demo = LiveDemoService(settings, event_hub, demo_database)
    application.state.experiments = controller
    application.state.live_events = event_hub
    application.state.live_demo = live_demo
    logger.info("API iniciada no ambiente %s.", settings.environment)
    yield
    await live_demo.close()
    await controller.close()
    logger.info("API encerrada.")


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
app.include_router(router)


@app.middleware("http")
async def restrict_experiment_routes_to_loopback(request, call_next):
    """Control, cognition and observatory endpoints are local-only."""
    if request.url.path.startswith(("/experiments", "/cognition", "/observatory", "/live-demo")):
        host = request.client.host if request.client else ""
        try:
            if not ip_address(host).is_loopback:
                from fastapi.responses import JSONResponse

                return JSONResponse(status_code=403, content={"detail": "Local access only."})
        except ValueError:
            from fastapi.responses import JSONResponse

            return JSONResponse(status_code=403, content={"detail": "Local access only."})
    return await call_next(request)
