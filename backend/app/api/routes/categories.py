from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.responses import envelope
from app.services import list_categories

router = APIRouter(tags=["categories"])


@router.get("/categories")
def get_categories(db: Session = Depends(get_db)):
    data = list_categories(db)
    return envelope(data.model_dump(mode="json"))
