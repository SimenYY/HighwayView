from fastapi.routing import APIRouter
from HighwayView.web.api import users
from HighwayView.db.models.users import api_users
from HighwayView.web.api import echo
from HighwayView.web.api import dummy
from HighwayView.web.api import redis
from HighwayView.web.api import rabbit
from HighwayView.web.api import nats
from HighwayView.web.api import kafka
from HighwayView.web.api import docs
from HighwayView.web.api import monitoring

api_router = APIRouter()
api_router.include_router(monitoring.router)
api_router.include_router(users.router)
api_router.include_router(docs.router)
api_router.include_router(echo.router, prefix="/echo", tags=["echo"])
api_router.include_router(dummy.router, prefix="/dummy", tags=["dummy"])
api_router.include_router(redis.router, prefix="/redis", tags=["redis"])
api_router.include_router(rabbit.router, prefix="/rabbit", tags=["rabbit"])
api_router.include_router(nats.router, prefix="/nats", tags=["nats"])
api_router.include_router(kafka.router, prefix="/kafka", tags=["kafka"])
