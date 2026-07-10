from fastapi import APIRouter, Depends
from nats.aio.client import Client

from HighwayView.services.nats.dependencies import get_nats
from HighwayView.web.api.nats.schema import NatsMessage

router = APIRouter()


@router.post("/")
async def publish_nats_message(
    nats_message: NatsMessage,
    nats: Client = Depends(get_nats),
) -> None:
    """
    Sends message to nats.

    :param nats: nats instance.
    :param nats_message: message to publish.
    """
    await nats.publish(nats_message.subject, nats_message.message.encode())
