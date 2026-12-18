"""FastAPI endpoint for verifying forwarded WhatsApp/Telegram/OCR scheme messages."""

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.responses import envelope
from app.schemas.api import MessageVerifyRequest
from app.services import verify_message
from app.verification import SchemeNotFoundError

router = APIRouter(tags=["verification"])


@router.post("/verify")
def verify_forwarded_scheme_message(
    payload: MessageVerifyRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    try:
        result = verify_message(db, payload)
    except SchemeNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail=f"Scheme '{payload.scheme_slug}' not found",
        ) from exc
    return envelope(result.model_dump(mode="json"))
