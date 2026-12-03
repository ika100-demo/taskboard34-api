"""FastAPI entry point for taskboard34-api."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel

from . import __version__, tasks
from .db import DatabaseUnavailableError
from .errors import DATABASE_UNAVAILABLE_MESSAGE, error_body, register_error_handlers
from .logging_config import configure_logging
from .metrics import MetricsMiddleware
from .tracing import configure_tracing, tracing_enabled

configure_logging(level=os.environ.get("LOG_LEVEL", "INFO"))
if tracing_enabled():
    configure_tracing()

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    try:
        await run_in_threadpool(application.state.task_store.ensure_schema)
    except DatabaseUnavailableError:
        logger.warning("schema_init_deferred")
    yield


app = FastAPI(title="taskboard34-api", version=__version__, lifespan=lifespan)
app.add_middleware(MetricsMiddleware)
if tracing_enabled():
    FastAPIInstrumentor.instrument_app(app)
app.state.task_store = tasks.TaskStore()
register_error_handlers(app)
app.include_router(tasks.router)


class HealthResponse(BaseModel):
    status: str


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Liveness probe — returns 200 as long as the process is responding."""
    return HealthResponse(status="ok")


@app.get("/ready", response_model=HealthResponse)
def ready(store: tasks.StoreDep) -> HealthResponse | JSONResponse:
    """Readiness probe — 200 when the database answers, else 503."""
    if store.ping():
        return HealthResponse(status="ready")
    return JSONResponse(
        status_code=503,
        content=error_body(None, "database-unavailable", DATABASE_UNAVAILABLE_MESSAGE),
    )


@app.get("/ping")
def ping() -> dict[str, str]:
    """Simple ping endpoint."""
    return {"pong": "taskboard34-api"}


@app.get("/metrics")
def metrics() -> Response:
    """Prometheus scrape endpoint."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
