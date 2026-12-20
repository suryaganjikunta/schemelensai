"""Authenticated citizen-only endpoints for bookmarks, saved eligibility checks, and data deletion."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.responses import envelope
from app.models import User
from app.schemas.api import (
    CitizenBookmarkCreateRequest,
    CitizenEligibilityRecordCreateRequest,
)
from app.security import enforce_protected_rate_limit, get_current_user
from app.services.citizen_service import (
    CitizenOwnershipError,
    CitizenResourceNotFoundError,
    add_bookmark,
    delete_all_citizen_data,
    delete_eligibility_record_owned,
    get_eligibility_record_owned,
    list_bookmarks,
    list_eligibility_records,
    remove_bookmark,
    save_eligibility_record,
)

router = APIRouter(
    prefix="/citizen",
    tags=["citizen"],
    dependencies=[Depends(enforce_protected_rate_limit), Depends(get_current_user)],
)


@router.get("/bookmarks")
def get_my_bookmarks(
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    return envelope(list_bookmarks(session, current_user).model_dump(mode="json"))


@router.post("/bookmarks", status_code=status.HTTP_201_CREATED)
def create_my_bookmark(
    payload: CitizenBookmarkCreateRequest,
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    try:
        item = add_bookmark(session, current_user, payload)
    except CitizenResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return envelope(item.model_dump(mode="json"))


@router.delete("/bookmarks/{scheme_slug}")
def delete_my_bookmark(
    scheme_slug: str,
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    try:
        remove_bookmark(session, current_user, scheme_slug)
    except CitizenResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return envelope({"deleted": True, "scheme_slug": scheme_slug})


@router.get("/eligibility-history")
def get_my_eligibility_history(
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    return envelope(list_eligibility_records(session, current_user).model_dump(mode="json"))


@router.post("/eligibility-history", status_code=status.HTTP_201_CREATED)
def create_my_eligibility_record(
    payload: CitizenEligibilityRecordCreateRequest,
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    try:
        item = save_eligibility_record(session, current_user, payload)
    except CitizenResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return envelope(item.model_dump(mode="json"))


@router.get("/eligibility-history/{record_id}")
def get_my_eligibility_record(
    record_id: uuid.UUID,
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    try:
        item = get_eligibility_record_owned(session, current_user, record_id)
    except CitizenResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except CitizenOwnershipError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return envelope(item.model_dump(mode="json"))


@router.delete("/eligibility-history/{record_id}")
def delete_my_eligibility_record(
    record_id: uuid.UUID,
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    try:
        delete_eligibility_record_owned(session, current_user, record_id)
    except CitizenResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except CitizenOwnershipError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return envelope({"deleted": True, "id": str(record_id)})


@router.delete("/data")
def erase_my_citizen_data(
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    return envelope(delete_all_citizen_data(session, current_user).model_dump(mode="json"))
