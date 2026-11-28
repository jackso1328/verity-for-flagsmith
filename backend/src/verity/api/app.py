"""FastAPI application with optional static frontend serving."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from verity import __version__
from verity.api.routes import build_router
from verity.config import Settings, load_settings
from verity.integrations.flagsmith.checks import SourceFactory, default_source_factory


def _default_frontend_dist() -> Path:
    # backend/src/verity/api/app.py -> repo_root/frontend/dist
    return Path(__file__).resolve().parents[4] / "frontend" / "dist"


def create_app(
    settings: Settings | None = None,
    source_factory: SourceFactory = default_source_factory,
    *,
    frontend_dist: Path | None = None,
) -> FastAPI:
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
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    app.include_router(build_router(settings or load_settings(), source_factory))

    dist_dir = frontend_dist if frontend_dist is not None else _default_frontend_dist()
    if (dist_dir / "index.html").is_file():
        app.mount("/", StaticFiles(directory=str(dist_dir), html=True), name="frontend")

    return app
