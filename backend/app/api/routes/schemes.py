from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.responses import envelope
from app.models import GovernmentLevel, VerificationStatus
from app.services import get_scheme_detail, list_schemes

router = APIRouter(tags=["schemes"])


@router.get("/schemes")
def get_schemes(
    category: str | None = Query(default=None, min_length=1, max_length=100),
    government_level: GovernmentLevel | None = Query(default=None),
    state_code: str | None = Query(default=None, min_length=1, max_length=10),
    verification_status: VerificationStatus | None = Query(default=None),
    active_only: bool = Query(default=True),
    search: str | None = Query(default=None, min_length=1, max_length=100),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    data = list_schemes(
        db,
        category=category,
        government_level=government_level,
        state_code=state_code,
        verification_status=verification_status,
        active_only=active_only,
        search=search,
        limit=limit,
        offset=offset,
    )
    return envelope(data.model_dump(mode="json"))


@router.get("/schemes/{slug}")
def get_scheme(
    slug: str = Path(min_length=1, max_length=150),
    db: Session = Depends(get_db),
):
    detail = get_scheme_detail(db, slug)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"Scheme '{slug}' not found")
    return envelope(detail.model_dump(mode="json"))
