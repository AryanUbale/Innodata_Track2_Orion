"""FastAPI entrypoint for SITEGUARD AI.

Adds configurable CORS, compression, request tracing, security headers, and
graceful startup recovery for background jobs.
"""

from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.core.config import get_settings
from app.core.logging import get_logger
from app.database.db import init_db
from app.services.jobs import recover_interrupted_jobs

logger = get_logger(__name__)


def create_app() -> FastAPI:
    settings = get_settings()
    settings.ensure_directories()
    init_db()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        recovered = recover_interrupted_jobs()
        if recovered:
            logger.warning("Recovered %s interrupted background job(s)", recovered)
        logger.info(
            "%s v%s starting in %s mode",
            settings.app_name,
            settings.app_version,
            settings.environment,
        )
        yield

    app = FastAPI(
        title="SITEGUARD AI — Synthetic Industrial Visual Intelligence Benchmark",
        version=settings.app_version,
        description=(
            "Automated synthetic benchmark factory and blinded multimodal evaluation API. "
            "Expensive work runs as durable background jobs."
        ),
        lifespan=lifespan,
    )

    origins = settings.cors_origin_list
    allow_credentials = "*" not in origins
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins or ["http://localhost:3000"],
        allow_credentials=allow_credentials,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "X-API-Key", "X-Request-ID"],
        expose_headers=["X-Request-ID", "X-Process-Time-Ms"],
    )
    app.add_middleware(GZipMiddleware, minimum_size=1024)

    @app.middleware("http")
    async def request_context(request: Request, call_next):  # type: ignore[no-untyped-def]
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        started = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - started) * 1000
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.1f}"
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        return response

    @app.exception_handler(ValueError)
    async def value_error_handler(request: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={"detail": str(exc)},
            headers={"X-Request-ID": request.headers.get("X-Request-ID", "")},
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={
                "detail": "Internal server error. Check the server logs for details.",
                "request_id": request.headers.get("X-Request-ID", ""),
            },
        )

    @app.get("/", include_in_schema=False)
    def root() -> dict[str, str]:
        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "docs": "/docs",
            "health": "/api/health",
        }

    app.include_router(router)
    app.mount(
        "/static/datasets",
        StaticFiles(directory=str(settings.data_dir)),
        name="datasets_static",
    )
    return app


app = create_app()
