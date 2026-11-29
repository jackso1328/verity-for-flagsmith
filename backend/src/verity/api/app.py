"""FastAPI application with optional static frontend serving."""

from __future__ import annotations

from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from verity import __version__
from verity.api.live_routes import (
    ClientFactory,
    build_live_router,
    default_client_factory,
)
from verity.api.routes import build_router
from verity.config import Settings, load_settings
from verity.integrations.flagsmith.checks import SourceFactory, default_source_factory
from verity.live_session import LiveSessionStore


def _default_frontend_dist() -> Path:
    # backend/src/verity/api/app.py -> repo_root/frontend/dist
    return Path(__file__).resolve().parents[4] / "frontend" / "dist"


def create_app(
    settings: Settings | None = None,
    source_factory: SourceFactory = default_source_factory,
    *,
    frontend_dist: Path | None = None,
    session_store: LiveSessionStore | None = None,
    live_client_factory: ClientFactory = default_client_factory,
    live_ingest_transport: httpx.BaseTransport | None = None,
    live_mgmt_transport: httpx.BaseTransport | None = None,
) -> FastAPI:
    resolved_settings = settings or load_settings()
    resolved_store = session_store or LiveSessionStore()

    app = FastAPI(
        title="Verity",
        version=__version__,
        description="Experimentation integrity and reliability checks for self-hosted Flagsmith.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:8080",
            "http://127.0.0.1:8080",
        ],
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["*"],
    )
    app.include_router(build_router(resolved_settings, source_factory))
    app.include_router(
        build_live_router(
            resolved_settings,
            resolved_store,
            client_factory=live_client_factory,
            ingest_transport=live_ingest_transport,
            mgmt_transport=live_mgmt_transport,
        )
    )

    dist_dir = frontend_dist if frontend_dist is not None else _default_frontend_dist()
    if (dist_dir / "index.html").is_file():
        app.mount("/", StaticFiles(directory=str(dist_dir), html=True), name="frontend")

    return app
