"""FastAPI routes for the grounded AI Assistant and plain-language scheme explanations."""

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response
from sqlalchemy.orm import Session

from app.core.config import Settings, settings
from app.core.database import get_db
from app.core.responses import envelope
from app.schemas.api import AssistantAskRequest, SchemeExplainRequest
from app.services import ask_assistant, explain_scheme, get_assistant_status

router = APIRouter(tags=["assistant"])


def _get_app_settings(request: Request) -> Settings:
    return getattr(request.app.state, "settings", settings)


@router.get("/assistant/status")
def assistant_status(request: Request):
    data = get_assistant_status(_get_app_settings(request))
    return envelope(data.model_dump(mode="json"))


@router.post("/assistant/ask")
def assistant_ask(
    payload: AssistantAskRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    try:
        result = ask_assistant(db, payload, app_settings=_get_app_settings(request))
    except LookupError as exc:
        raise HTTPException(
            status_code=404,
            detail=f"Scheme '{payload.scheme_slug}' not found",
        ) from exc
    return envelope(result.model_dump(mode="json"))


@router.post("/schemes/{slug}/explain")
def scheme_explain(
    payload: SchemeExplainRequest,
    request: Request,
    response: Response,
    slug: str = Path(min_length=1, max_length=150),
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    result = explain_scheme(db, slug, payload, app_settings=_get_app_settings(request))
    if result is None:
        raise HTTPException(status_code=404, detail=f"Scheme '{slug}' not found")
    return envelope(result.model_dump(mode="json"))
