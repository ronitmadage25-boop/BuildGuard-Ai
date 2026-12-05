from fastapi import FastAPI

from app.api.v1.router import api_v1_router
from app.core.config import get_settings
from app.core.cors import configure_cors


def create_application() -> FastAPI:
    """Construct and configure the modular FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )
    configure_cors(app, settings)
    app.include_router(api_v1_router, prefix=settings.api_v1_prefix)
    return app


app = create_application()
