import logging

from fastapi import FastAPI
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
        docs_url=None,
        redoc_url=None,
        
        openapi_url="/api/openapi.json",
    )

    # Main router for the API.
    app.include_router(router=api_router, prefix="/api")
    # Adds static directory.
    # This directory is used to access swagger files.
    app.mount(
        "/static",
        StaticFiles(directory=APP_ROOT / "static"),
        name="static"
    )
    

    return app
