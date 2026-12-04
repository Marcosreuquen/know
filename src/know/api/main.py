from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from know.api.routes import router
from know.context import build_context
from know.core.config import Config


def create_app(config: Config) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.context = build_context(config)
        try:
            yield
        finally:
            app.state.context.close()

    app = FastAPI(
        title="know",
        description="Local-first knowledge retrieval API — MVP over the markdown indexer.",
        version="0.1.0",
        lifespan=lifespan,
        # FastAPI 0.165 passes positional arguments removed by OpenTelemetry
        # 1.46. Disable its native log integration; regular server logs remain.
        telemetry={"logs": False},
    )
    app.include_router(router)
    return app
