from fastapi import Request
from nats.aio.client import Client
from taskiq import TaskiqDepends


def get_nats(request: Request = TaskiqDepends()) -> Client:  # pragma: no cover
    """
    Returns nats instance.

    :param request: current request.
    :return: nats from the state.
    """
    return request.app.state.nats
