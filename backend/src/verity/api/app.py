"""FastAPI application."""

from __future__ import annotations

from fastapi import FastAPI

from verity import __version__
from verity.api.routes import build_router
from verity.config import Settings, load_settings
from verity.integrations.flagsmith.checks import SourceFactory, default_source_factory


def create_app(
    settings: Settings | None = None,
    source_factory: SourceFactory = default_source_factory,
) -> FastAPI:
    app = FastAPI(
        title="Verity",
        version=__version__,
        description="Experimentation integrity checks for self-hosted Flagsmith.",
    )
    app.include_router(build_router(settings or load_settings(), source_factory))
    return app
