from fastapi import APIRouter, Response

from app.core import database

router = APIRouter()


@router.get("/health")
def health(response: Response):
    up = database.database_is_up()
    if not up:
        response.status_code = 503
    return {"success": up, "data": {"api": "up", "database": "up" if up else "down"}}
