import asyncio

import nats
from fastapi import FastAPI

from HighwayView.settings import settings


async def init_nats(app: FastAPI) -> None:  # pragma: no cover
    """
    Initialize nats.

    This function creates nats instance
    and makes initial connection to
    the cluster.

    :param app: current application.
    """
    app.state.nats = await asyncio.wait_for(
        nats.connect(settings.nats_hosts),
        timeout=3.0,
    )


async def shutdown_nats(app: FastAPI) -> None:  # pragma: no cover
    """
    Shutdown nats client.

    This function closes all connections
    and sends all pending data to nats.

    :param app: current application.
    """
    if app.state.nats and not app.state.nats.is_closed:
        await app.state.nats.close()
