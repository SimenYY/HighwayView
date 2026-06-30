import asyncio
import uuid

from fastapi import FastAPI
from httpx import AsyncClient
from starlette import status
from HighwayView.settings import settings
from nats.aio.client import Client


async def test_message_publishing(
    fastapi_app: FastAPI,
    client: AsyncClient,
    test_nats: Client,
) -> None:
    """
    Test that messages are published correctly.

    It sends message to kafka, reads it and
    validates that received message has the same
    value.

    :param fastapi_app: current application.
    :param client: httpx client.
    """
    subject = uuid.uuid4().hex
    payload = uuid.uuid4().hex

    sub = await test_nats.subscribe(subject)
    url = fastapi_app.url_path_for("publish_nats_message")
    response = await client.post(
        url,
        json={
            "subject": subject,
            "message": payload,
        },
    )
    assert response.status_code == status.HTTP_200_OK
    message = await asyncio.wait_for(sub.next_msg(), 1.0)
    assert message.data == payload.encode()
    await sub.unsubscribe()
