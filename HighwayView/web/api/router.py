from fastapi.routing import APIRouter

from HighwayView.web.api import docs, dummy, echo, iot, monitoring, users, ws
from HighwayView.web.api.iot import discovery

api_router = APIRouter()
api_router.include_router(monitoring.router)
api_router.include_router(users.router)
api_router.include_router(docs.router)
api_router.include_router(echo.router, prefix="/echo", tags=["echo"])
api_router.include_router(dummy.router, prefix="/dummy", tags=["dummy"])
api_router.include_router(iot.router, prefix="/iot", tags=["iot"])
api_router.include_router(discovery.router, prefix="/iot", tags=["device-discovery"])
api_router.include_router(ws.router)
