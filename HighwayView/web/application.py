import logging

from fastapi import FastAPI
from fastapi.responses import FileResponse
from HighwayView.settings import settings
from HighwayView.web.api.router import api_router

from HighwayView.web.lifespan import lifespan_setup
from HighwayView.log import configure_logging
from pathlib import Path

from fastapi.staticfiles import StaticFiles

APP_ROOT = Path(__file__).parent.parent


def get_app() -> FastAPI:
    """
    Get FastAPI application.

    This is the main constructor of an application.

    :return: application.
    """
    configure_logging()
    app = FastAPI(
        title="HighwayView",
        lifespan=lifespan_setup,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
        swagger_ui_oauth2_redirect_url="/api/docs/oauth2-redirect",
        swagger_ui_init_oauth={},
    )

    # Main router for the API.
    app.include_router(router=api_router, prefix="/api")

    # Serve frontend at root
    @app.get("/")
    async def serve_frontend():
        return FileResponse(APP_ROOT / "static" / "index.html")

    # Adds static directory for frontend assets.
    # NOTE: Do NOT mount at /static as it conflicts with FastAPI's Swagger UI resources.
    app.mount("/assets", StaticFiles(directory=APP_ROOT / "static"), name="static")

    return app
