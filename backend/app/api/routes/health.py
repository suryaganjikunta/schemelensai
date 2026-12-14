from fastapi import APIRouter, Response

from app.core import database
from app.core.responses import envelope

router = APIRouter()


@router.get("/health")
def health(response: Response):
    up = database.database_is_up()
    if not up:
        response.status_code = 503
    return envelope({"api": "up", "database": "up" if up else "down"}, success=up)
