from fastapi import APIRouter, Depends, HTTPException, Path, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.responses import envelope
from app.schemas.api import EligibilityCheckRequest
from app.security.dependencies import enforce_verify_rate_limit
from app.services import assess_scheme_eligibility

router = APIRouter(tags=["eligibility"])


@router.post("/schemes/{slug}/eligibility", dependencies=[Depends(enforce_verify_rate_limit)])
def check_eligibility(
    payload: EligibilityCheckRequest,
    response: Response,
    slug: str = Path(min_length=1, max_length=150),
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    try:
        assessment = assess_scheme_eligibility(db, slug, payload)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=f"Scheme '{slug}' not found") from exc
    return envelope(assessment.model_dump(mode="json"))
