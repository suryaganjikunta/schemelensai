"""Reproducible NFR performance benchmark for SchemeProof AI FastAPI endpoints.

Runs against an isolated, seeded in-memory SQLite database via FastAPI TestClient
(zero network calls, zero mutation of backend/.local_dev.db) and reports genuine
min, median (p50), p95, and max latency in milliseconds for:
  - GET  /api/v1/schemes
  - POST /api/v1/verify (EN, TE, HI genuine & scam samples)
  - POST /api/v1/schemes/pm-kisan/eligibility
  - POST /api/v1/schemes/recommend
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_REPORT_PATH = BACKEND_DIR / "docs" / "nfr_performance_report.json"

VERIFY_SAMPLES: list[dict[str, Any]] = [
    {
        "label": "en_scam",
        "payload": {
            "message": "PM-KISAN gives Rs 15,000 bonus today! Pay Rs 250 fee at http://pmkisan-free.xyz and share OTP.",
            "channel": "WHATSAPP",
            "language": "en",
        },
    },
    {
        "label": "en_genuine",
        "payload": {
            "message": "Eligible landholding farmer families receive Rs 6,000 per year under PM-KISAN at https://pmkisan.gov.in/.",
            "channel": "WHATSAPP",
            "language": "en",
        },
    },
    {
        "label": "te_scam",
        "payload": {
            "message": "పీఎం కిసాన్ రూ. 10,000 బోనస్! వెంటనే రూ. 199 రిజిస్ట్రేషన్ ఫీజు చెల్లించి http://kisan-bonus.xyz లో OTP పంపండి.",
            "channel": "WHATSAPP",
            "language": "te",
        },
    },
    {
        "label": "hi_scam",
        "payload": {
            "message": "पीएम किसान से ₹15,000 तुरंत पाएं! अभी ₹200 शुल्क भरें और http://pmkisan-claim.xyz पर OTP दर्ज करें।",
            "channel": "WHATSAPP",
            "language": "hi",
        },
    },
]

PM_KISAN_ELIGIBILITY_PAYLOAD: dict[str, Any] = {
    "language": "en",
    "fields": {
        "landholding_farmer_family": True,
        "aadhaar_ekyc_completed": True,
        "aadhaar_seeded_bank_account": True,
        "is_institutional_landholder": False,
        "holds_constitutional_or_elected_post": False,
        "is_government_or_psu_employee": False,
        "monthly_pension_inr": 0,
        "paid_income_tax_last_ay": False,
        "is_registered_practicing_professional": False,
        "is_nri": False,
    },
}

RECOMMEND_PAYLOAD: dict[str, Any] = {
    "language": "te",
    "age": 34,
    "state_code": "AP",
    "occupation": "farmer",
    "is_farmer": True,
    "annual_income_inr": 120000,
    "is_rural": True,
}


def _percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    if len(ordered) == 1:
        return ordered[0]
    rank = (pct / 100.0) * (len(ordered) - 1)
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    frac = rank - low
    return ordered[low] + (ordered[high] - ordered[low]) * frac


def _summarize(name: str, durations_ms: list[float], threshold_ms: float) -> dict[str, Any]:
    return {
        "operation": name,
        "iterations": len(durations_ms),
        "min_ms": round(min(durations_ms), 2),
        "median_ms": round(statistics.median(durations_ms), 2),
        "p95_ms": round(_percentile(durations_ms, 95.0), 2),
        "max_ms": round(max(durations_ms), 2),
        "threshold_ms": threshold_ms,
        "passed": _percentile(durations_ms, 95.0) < threshold_ms,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark SchemeProof AI endpoint latencies.")
    parser.add_argument("--iterations", type=int, default=20, help="Measured requests per benchmark.")
    parser.add_argument("--threshold-ms", type=float, default=5000.0, help="Maximum allowed p95 latency (ms).")
    parser.add_argument("--no-write", action="store_true", help="Do not write JSON report file.")
    args = parser.parse_args()

    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))

    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.core.config import Settings
    from app.core.database import get_db
    from app.db.seed import seed_database
    from app.main import create_app
    from app.models import Base

    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_fks(dbapi_conn: Any, _record: Any) -> None:
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as session:
        seed_database(session)

    app_settings = Settings(
        _env_file=None,
        app_env="development",
        ai_provider="fallback",
        ocr_prewarm_on_startup=False,
        telegram_mode="disabled",
        verify_rate_limit=5000,
        api_protected_rate_limit=5000,
    )
    app = create_app(app_settings)

    def _override_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db

    results: list[dict[str, Any]] = []
    with TestClient(app) as client:
        # Warmup (1 call per route so lazy classifier load is separated from steady-state)
        assert client.get("/api/v1/schemes").status_code == 200
        assert client.post("/api/v1/verify", json=VERIFY_SAMPLES[0]["payload"]).status_code == 200
        assert (
            client.post(
                "/api/v1/schemes/pm-kisan/eligibility",
                json=PM_KISAN_ELIGIBILITY_PAYLOAD,
            ).status_code
            == 200
        )
        assert client.post("/api/v1/schemes/recommend", json=RECOMMEND_PAYLOAD).status_code == 200

        # 1. GET /api/v1/schemes
        list_times: list[float] = []
        for _ in range(args.iterations):
            t0 = time.perf_counter()
            resp = client.get("/api/v1/schemes?limit=25")
            dt_ms = (time.perf_counter() - t0) * 1000.0
            assert resp.status_code == 200, resp.text
            list_times.append(dt_ms)
        results.append(_summarize("GET /api/v1/schemes", list_times, args.threshold_ms))

        # 2. POST /api/v1/verify (rotating EN/TE/HI scam & genuine samples)
        verify_times: list[float] = []
        for idx in range(args.iterations):
            sample = VERIFY_SAMPLES[idx % len(VERIFY_SAMPLES)]
            t0 = time.perf_counter()
            resp = client.post("/api/v1/verify", json=sample["payload"])
            dt_ms = (time.perf_counter() - t0) * 1000.0
            assert resp.status_code == 200, f"{sample['label']} failed: {resp.text}"
            verify_times.append(dt_ms)
        results.append(_summarize("POST /api/v1/verify (EN/TE/HI)", verify_times, args.threshold_ms))

        # 3. POST /api/v1/schemes/pm-kisan/eligibility
        elig_times: list[float] = []
        for _ in range(args.iterations):
            t0 = time.perf_counter()
            resp = client.post(
                "/api/v1/schemes/pm-kisan/eligibility",
                json=PM_KISAN_ELIGIBILITY_PAYLOAD,
            )
            dt_ms = (time.perf_counter() - t0) * 1000.0
            assert resp.status_code == 200, resp.text
            elig_times.append(dt_ms)
        results.append(
            _summarize("POST /api/v1/schemes/pm-kisan/eligibility", elig_times, args.threshold_ms)
        )

        # 4. POST /api/v1/schemes/recommend
        rec_times: list[float] = []
        for _ in range(args.iterations):
            t0 = time.perf_counter()
            resp = client.post("/api/v1/schemes/recommend", json=RECOMMEND_PAYLOAD)
            dt_ms = (time.perf_counter() - t0) * 1000.0
            assert resp.status_code == 200, resp.text
            rec_times.append(dt_ms)
        results.append(_summarize("POST /api/v1/schemes/recommend", rec_times, args.threshold_ms))

    all_passed = all(row["passed"] for row in results)
    report = {
        "measured_at": datetime.now(timezone.utc).isoformat(),
        "environment": "in-process FastAPI TestClient + isolated seeded SQLite (21 schemes)",
        "iterations_per_operation": args.iterations,
        "threshold_ms": args.threshold_ms,
        "all_passed": all_passed,
        "results": results,
    }

    print("\n=== SchemeProof AI NFR Performance Benchmark ===")
    print(f"Environment: {report['environment']}")
    print(f"{'Operation':<42} {'Min':>8} {'Median':>8} {'P95':>8} {'Max':>8}  {'Status'}")
    print("-" * 86)
    for row in results:
        status = "PASS" if row["passed"] else "FAIL"
        print(
            f"{row['operation']:<42} {row['min_ms']:>7.2f} {row['median_ms']:>7.2f} "
            f"{row['p95_ms']:>7.2f} {row['max_ms']:>7.2f}  {status}"
        )

    if not args.no_write:
        DEFAULT_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        DEFAULT_REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"\nSaved report to {DEFAULT_REPORT_PATH}")

    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
