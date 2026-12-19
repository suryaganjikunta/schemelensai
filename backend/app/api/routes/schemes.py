from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.responses import envelope
from app.models import GovernmentLevel, VerificationStatus
from app.security.dependencies import enforce_verify_rate_limit
from app.services import get_scheme_detail, list_schemes
from app.services.recommendation_service import (
    SchemeRecommendRequest,
    recommend_schemes_for_profile,
)
from app.services.source_registry_service import get_source_registry

router = APIRouter(tags=["schemes"])


@router.get("/sources/registry")
def get_official_source_registry(
    response: Response,
    government_level: GovernmentLevel | None = Query(default=None),
    verification_status: VerificationStatus | None = Query(default=None),
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    data = get_source_registry(
        db,
        government_level=government_level,
        verification_status=verification_status,
    )
    return envelope(data)


@router.post("/schemes/recommend", dependencies=[Depends(enforce_verify_rate_limit)])
def recommend_schemes(
    payload: SchemeRecommendRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    data = recommend_schemes_for_profile(db, payload)
    return envelope(data)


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
