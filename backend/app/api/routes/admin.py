"""Admin-only governance and audit log endpoints protected by backend RBAC."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core import database
from app.core.database import get_db
from app.core.responses import envelope
from app.models import AdminAuditLog, User
from app.schemas.api import (
    AdminSchemeVerificationUpdateRequest,
    AdminUserStatusUpdateRequest,
)
from app.security import enforce_protected_rate_limit, require_admin
from app.services.admin_service import (
    AdminResourceNotFoundError,
    AdminSelfModificationError,
    get_admin_overview,
    list_audit_logs,
    list_users_for_admin,
    update_scheme_verification,
    update_user_status,
)
from app.services.fraud_alert_service import (
    FraudReportModerateRequest,
    FraudReportNotFoundError,
    ModerationStatus,
    get_fraud_alert_trends,
    list_fraud_reports_for_admin,
    moderate_fraud_report,
)
from app.services.source_registry_service import get_source_registry
from app.verification import load_saved_evaluation_metrics

router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(enforce_protected_rate_limit), Depends(require_admin)],
)


@router.get("/overview")
def admin_overview(
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    admin_user: Annotated[User, Depends(require_admin)],
) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    return envelope(get_admin_overview(session, admin_user).model_dump(mode="json"))


@router.get("/users")
def admin_list_users(
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    admin_user: Annotated[User, Depends(require_admin)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    return envelope(
        list_users_for_admin(session, admin_user, limit=limit, offset=offset).model_dump(mode="json")
    )


@router.patch("/users/{user_id}/status")
def admin_update_user_status(
    user_id: uuid.UUID,
    payload: AdminUserStatusUpdateRequest,
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    admin_user: Annotated[User, Depends(require_admin)],
) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    try:
        updated = update_user_status(
            session,
            admin_user,
            user_id,
            is_active=payload.is_active,
        )
    except AdminSelfModificationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except AdminResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return envelope(updated.model_dump(mode="json"))


@router.patch("/schemes/{slug}/verification")
def admin_update_scheme_verification(
    slug: str,
    payload: AdminSchemeVerificationUpdateRequest,
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    admin_user: Annotated[User, Depends(require_admin)],
) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    try:
        updated = update_scheme_verification(session, admin_user, slug, payload)
    except AdminResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return envelope(updated.model_dump(mode="json"))


@router.get("/audit-logs")
def admin_audit_logs(
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    admin_user: Annotated[User, Depends(require_admin)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    return envelope(list_audit_logs(session, admin_user, limit=limit, offset=offset).model_dump(mode="json"))


@router.get("/fraud-reports")
def admin_list_fraud_reports(
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    status_filter: Annotated[ModerationStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    return envelope(
        list_fraud_reports_for_admin(
            session,
            status_filter=status_filter,
            limit=limit,
            offset=offset,
        )
    )


@router.patch("/fraud-reports/{report_id}")
def admin_moderate_fraud_report(
    report_id: uuid.UUID,
    payload: FraudReportModerateRequest,
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    admin_user: Annotated[User, Depends(require_admin)],
) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    try:
        updated = moderate_fraud_report(session, admin_user, report_id, payload)
    except FraudReportNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return envelope(updated)


def _build_monitoring_payload(request: Request, session: Session) -> dict[str, object]:
    app_settings = getattr(request.app.state, "settings", None)
    prewarm = getattr(request.app.state, "ocr_prewarm", None)
    poller = getattr(request.app.state, "telegram_poller", None)
    registry = get_source_registry(session)
    fraud_trends = get_fraud_alert_trends(session)
    saved_r2 = load_saved_evaluation_metrics()

    r2_summary: dict[str, object] | None = None
    if isinstance(saved_r2, dict) and isinstance(saved_r2.get("models"), dict):
        hyb = saved_r2["models"].get("r2_hybrid")
        if isinstance(hyb, dict):
            r2_summary = {
                "evaluated_at": saved_r2.get("evaluated_at"),
                "dataset_version": saved_r2.get("dataset_version"),
                "total_records": saved_r2.get("total_records"),
                "test_count": saved_r2.get("test_count"),
                "accuracy": hyb.get("accuracy"),
                "macro_f1": hyb.get("macro_f1"),
                "fake_precision": hyb.get("fake_precision"),
                "fake_recall": hyb.get("fake_recall"),
            }

    return {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "system": {
            "database_up": database.database_is_up(),
            "ocr_ready": bool(prewarm.ready) if prewarm is not None else False,
            "ocr_engine": prewarm.engine_name if prewarm is not None else "uninitialized",
            "ocr_startup_ms": prewarm.startup_ms if prewarm is not None else None,
            "telegram_mode": getattr(app_settings, "telegram_mode", "disabled"),
            "telegram_polling_active": bool(poller is not None and poller.is_running),
            "ai_provider": getattr(app_settings, "ai_provider", "fallback"),
        },
        "source_registry_summary": registry["summary"],
        "fraud_reports_summary": {
            "total_reports": fraud_trends["total_reports"],
            "confirmed_scam_count": fraud_trends["confirmed_scam_count"],
            "pending_review_count": fraud_trends["pending_review_count"],
            "needs_info_count": fraud_trends["needs_info_count"],
            "dismissed_count": fraud_trends["dismissed_count"],
        },
        "r2_evaluation_summary": r2_summary,
    }


@router.get("/monitoring")
def admin_monitoring(
    request: Request,
    response: Response,
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    return envelope(_build_monitoring_payload(request, session))


@router.get("/export/report")
def admin_export_report(
    request: Request,
    session: Annotated[Session, Depends(get_db)],
    admin_user: Annotated[User, Depends(require_admin)],
) -> Response:
    monitoring = _build_monitoring_payload(request, session)
    overview = get_admin_overview(session, admin_user).model_dump(mode="json")
    registry = get_source_registry(session)
    fraud_trends = get_fraud_alert_trends(session)
    saved_r2 = load_saved_evaluation_metrics()

    session.add(
        AdminAuditLog(
            admin_user_id=admin_user.id,
            action="ADMIN_EXPORT_REPORT",
            target_type="governance_report",
            target_id="json_export",
            summary="Exported anonymized governance, source registry, fraud trends, and R2 evaluation report.",
        )
    )
    session.commit()

    payload = {
        "exported_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "overview": overview,
        "monitoring": monitoring,
        "source_registry": registry,
        "fraud_trends": fraud_trends,
        "r2_evaluation": saved_r2,
    }
    return Response(
        content=json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        media_type="application/json",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": 'attachment; filename="schemeproof-governance-report.json"',
        },
    )
