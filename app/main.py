from fastapi import FastAPI

from app.core.config import Settings
from app.core.logging import configure_logging
from app.api.routes_health import router as health_router
from app.api.routes_schema import router as schema_router
from app.api.routes_query import router as query_router


def create_app(settings: Settings | None = None) -> FastAPI:
    """
    App factory for production usage and test isolation.
    """
    settings = settings or Settings()
    configure_logging(settings=settings)

    app = FastAPI(
        title="Traffic Validated Agent API",
        version="0.1.0",
    )

    # Attach settings to app state for DI-like access
    app.state.settings = settings

    app.include_router(health_router)
    app.include_router(schema_router)
    app.include_router(query_router)

    return app


app = create_app()