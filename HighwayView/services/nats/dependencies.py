from fastapi import Request
from natsrpy import Nats
from taskiq import TaskiqDepends


def get_nats(request: Request = TaskiqDepends()) -> Nats:  # pragma: no cover
    """
    Returns nats instance.

    :param request: current request.
    :return: nats from the state.
    """
    return request.app.state.nats
