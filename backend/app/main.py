"""FastAPI entrypoint for SITEGUARD AI backend."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.core.config import get_settings
from app.database.db import init_db


def create_app() -> FastAPI:
    settings = get_settings()
    settings.ensure_directories()
    init_db()

    app = FastAPI(
        title="SITEGUARD AI — Synthetic Industrial Visual Intelligence Benchmark",
        version=settings.app_version,
        description="Automated synthetic benchmark factory and blinded multimodal evaluation API.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(router)
    app.mount(
        "/static/datasets",
        StaticFiles(directory=str(settings.data_dir)),
        name="datasets_static",
    )
    return app


app = create_app()
