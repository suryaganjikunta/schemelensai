"""Public citizen fraud-alert trends and privacy-safe suspicious-message reporting endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.responses import envelope
from app.security.dependencies import enforce_verify_rate_limit
from app.services.fraud_alert_service import (
    FraudReportCreateRequest,
    get_fraud_alert_trends,
    submit_fraud_report,
)

router = APIRouter(prefix="/fraud-alerts", tags=["fraud-alerts"])


@router.get("/trends")
def fraud_alert_trends(
    response: Response,
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    return envelope(get_fraud_alert_trends(db))


@router.post("/report", dependencies=[Depends(enforce_verify_rate_limit)])
def report_suspicious_message(
    payload: FraudReportCreateRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    return envelope(submit_fraud_report(db, payload))
