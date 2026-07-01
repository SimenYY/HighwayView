from fastapi import APIRouter

from HighwayView import __version__

router = APIRouter()

@router.get('/health')
def health_check() -> dict[str, str]:
    """
    Checks the health of a project.

    It returns 200 if the project is healthy.
    """
    return {"status": "ok", "version": __version__}
