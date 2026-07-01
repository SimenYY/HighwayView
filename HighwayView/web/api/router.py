from fastapi.routing import APIRouter
from HighwayView.web.api import users
from HighwayView.db.models.users import api_users
from HighwayView.web.api import echo
from HighwayView.web.api import dummy
from HighwayView.web.api import docs
from HighwayView.web.api import monitoring
from HighwayView.web.api import iot
from HighwayView.web.api import plugins
from HighwayView.web.api import ws

api_router = APIRouter()
api_router.include_router(monitoring.router)
api_router.include_router(users.router)
api_router.include_router(docs.router)
api_router.include_router(echo.router, prefix="/echo", tags=["echo"])
api_router.include_router(dummy.router, prefix="/dummy", tags=["dummy"])
api_router.include_router(iot.router, prefix="/iot", tags=["iot"])
api_router.include_router(plugins.router, prefix="/plugins", tags=["plugins"])
api_router.include_router(ws.router)
