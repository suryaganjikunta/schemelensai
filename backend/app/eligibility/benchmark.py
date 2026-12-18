"""Reproducible citizen-profile accuracy benchmark and Markdown report generator for R3."""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.seed import seed_database
from app.eligibility.engine import EligibilityEngine
from app.eligibility.enums import EligibilityOutcome
from app.eligibility.schemas import ApplicantData
from app.models import Base

DEFAULT_PROFILES_PATH = Path(__file__).resolve().parent / "data" / "citizen_test_profiles.json"
DEFAULT_REPORT_PATH = Path(__file__).resolve().parents[2] / "docs" / "r3_eligibility_evaluation_report.md"

OUTCOME_ORDER: tuple[EligibilityOutcome, ...] = (
    EligibilityOutcome.ELIGIBLE,
    EligibilityOutcome.POTENTIALLY_ELIGIBLE,
    EligibilityOutcome.NOT_ELIGIBLE,
    EligibilityOutcome.INSUFFICIENT_INFORMATION,
    EligibilityOutcome.MANUAL_REVIEW,
)


class CitizenTestProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(..., min_length=3, max_length=32)
    title: str = Field(..., min_length=5, max_length=200)
    provenance: Literal["SYNTHETIC_CITIZEN_PROFILE"]
    scheme_slug: str = Field(..., min_length=2, max_length=150)
    applicant_payload: dict[str, Any]
    expected_outcome: EligibilityOutcome
    expected_is_definitive: bool
    rationale: str = Field(..., min_length=5, max_length=1000)
    limitations_note: str = Field(..., min_length=5, max_length=500)


class CitizenBenchmarkSuite(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: str
    description: str
    profiles: list[CitizenTestProfile] = Field(..., min_length=1)


@dataclass(frozen=True)
class ProfileEvaluationRow:
    profile_id: str
    title: str
    scheme_slug: str
    expected_outcome: EligibilityOutcome
    actual_outcome: EligibilityOutcome
    expected_is_definitive: bool
    actual_is_definitive: bool
    passed: bool
    latency_ms: float
    verified_rules_count: int
    unverified_rules_count: int


@dataclass(frozen=True)
class R3BenchmarkSummary:
    version: str
    total_profiles: int
    passed_profiles: int
    failed_profiles: int
    accuracy: float
    definitive_match_rate: float
    avg_latency_ms: float
    outcome_distribution: dict[str, int]
    confusion_matrix: dict[str, dict[str, int]]
    rows: tuple[ProfileEvaluationRow, ...]


def load_citizen_test_profiles(path: Path | None = None) -> CitizenBenchmarkSuite:
    target = path or DEFAULT_PROFILES_PATH
    raw = json.loads(target.read_text(encoding="utf-8"))
    suite = CitizenBenchmarkSuite.model_validate(raw)
    seen_ids: set[str] = set()
    for profile in suite.profiles:
        if profile.id in seen_ids:
            raise ValueError(f"Duplicate citizen profile id: {profile.id}")
        seen_ids.add(profile.id)
    return suite


def _create_isolated_seeded_session() -> tuple[object, Session]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_fks(dbapi_conn, _record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = factory()
    seed_database(session)
    return engine, session


def run_r3_eligibility_benchmark(path: Path | None = None) -> R3BenchmarkSummary:
    """Evaluate all citizen benchmark profiles against the seeded deterministic engine."""
    suite = load_citizen_test_profiles(path)
    engine_obj = EligibilityEngine()
    db_engine, session = _create_isolated_seeded_session()

    try:
        confusion: dict[str, dict[str, int]] = {
            exp.value: {act.value: 0 for act in OUTCOME_ORDER}
            for exp in OUTCOME_ORDER
        }
        rows: list[ProfileEvaluationRow] = []

        for profile in suite.profiles:
            applicant = ApplicantData.model_validate(profile.applicant_payload)
            t0 = time.perf_counter()
            result = engine_obj.evaluate_from_session(session, profile.scheme_slug, applicant)
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

            passed = (
                result.outcome == profile.expected_outcome
                and result.is_definitive == profile.expected_is_definitive
            )
            confusion[profile.expected_outcome.value][result.outcome.value] += 1
            rows.append(
                ProfileEvaluationRow(
                    profile_id=profile.id,
                    title=profile.title,
                    scheme_slug=profile.scheme_slug,
                    expected_outcome=profile.expected_outcome,
                    actual_outcome=result.outcome,
                    expected_is_definitive=profile.expected_is_definitive,
                    actual_is_definitive=result.is_definitive,
                    passed=passed,
                    latency_ms=elapsed_ms,
                    verified_rules_count=result.verified_rules_count,
                    unverified_rules_count=result.unverified_rules_count,
                )
            )

        total = len(rows) or 1
        passed_count = sum(1 for r in rows if r.passed)
        definitive_matches = sum(
            1 for r in rows if r.expected_is_definitive == r.actual_is_definitive
        )
        avg_latency = round(sum(r.latency_ms for r in rows) / total, 3)
        dist = dict(sorted(Counter(r.expected_outcome.value for r in rows).items()))

        return R3BenchmarkSummary(
            version=suite.version,
            total_profiles=len(rows),
            passed_profiles=passed_count,
            failed_profiles=len(rows) - passed_count,
            accuracy=round(passed_count / total, 4),
            definitive_match_rate=round(definitive_matches / total, 4),
            avg_latency_ms=avg_latency,
            outcome_distribution=dist,
            confusion_matrix=confusion,
            rows=tuple(rows),
        )
    finally:
        session.close()
        db_engine.dispose()


def render_r3_evaluation_report(summary: R3BenchmarkSummary) -> str:
    """Render observed R3 benchmark metrics, profile matrix, and NEEDS_REVIEW limitations."""
    lines = [
        "# SchemeProof AI — R3 Eligibility Assistant Evaluation Report",
        "",
        "## 1. Benchmark Summary & Provenance Disclosure",
        "",
        f"- **Benchmark Version**: `{summary.version}`",
        f"- **Total Citizen Profiles**: {summary.total_profiles} (`SYNTHETIC_CITIZEN_PROFILE`)",
        f"- **Exact Outcome + Definitiveness Matches**: {summary.passed_profiles} / {summary.total_profiles}",
        f"- **Accuracy**: {summary.accuracy:.4f} ({summary.accuracy * 100:.2f}%)",
        f"- **Definitiveness Flag Match Rate**: {summary.definitive_match_rate:.4f}",
        f"- **Average Engine Latency**: {summary.avg_latency_ms:.3f} ms / profile",
        "",
        "> **Provenance & Honesty Note:** All 26 profiles in `citizen_test_profiles.json` are `SYNTHETIC_CITIZEN_PROFILE` test scenarios designed to test deterministic rule execution, verification-status guards, missing-field handling, conflict detection, and exemption safety against the seeded 21-scheme catalog. Official government rules cited inside scheme seed files are tagged explicitly as `VERIFIED` or `NEEDS_REVIEW`.",
        "",
        "### Outcome Coverage",
        "",
        "- " + ", ".join(f"`{k}`={v}" for k, v in summary.outcome_distribution.items()),
        "",
        "## 2. Confusion Matrix (rows = expected outcome, cols = actual outcome)",
        "",
        "| Expected \\ Actual | " + " | ".join(f"`{o.value}`" for o in OUTCOME_ORDER) + " |",
        "| --- | " + " | ".join("---:" for _ in OUTCOME_ORDER) + " |",
    ]
    for exp in OUTCOME_ORDER:
        cells = " | ".join(str(summary.confusion_matrix[exp.value][act.value]) for act in OUTCOME_ORDER)
        lines.append(f"| `{exp.value}` | {cells} |")

    lines.extend(
        [
            "",
            "## 3. Profile-by-Profile Results",
            "",
            "| ID | Scheme | Expected | Actual | Definitive (Exp/Act) | Verified/Unverified Rules | Pass |",
            "| --- | --- | --- | --- | --- | ---: | --- |",
        ]
    )
    for row in summary.rows:
        lines.append(
            f"| `{row.profile_id}` | `{row.scheme_slug}` | `{row.expected_outcome.value}` | "
            f"`{row.actual_outcome.value}` | {row.expected_is_definitive}/{row.actual_is_definitive} | "
            f"{row.verified_rules_count}/{row.unverified_rules_count} | "
            f"{'PASS' if row.passed else 'FAIL'} |"
        )

    lines.extend(
        [
            "",
            "## 4. Limitations Caused by `NEEDS_REVIEW` & Synthetic Data",
            "",
            "- **Partial State G.O. Coverage (`PARTIALLY_VERIFIED`)**: All 8 Andhra Pradesh state schemes (`ap-post-matric-scholarship-rtf-mtf`, `ap-ntr-bharosa-pension`, `ap-deepam-2-free-lpg`, `ap-talliki-vandanam`, `ap-stree-shakti-free-bus`, `ap-annadata-sukhibhava`, `ap-dr-ntr-vaidya-seva`, `ap-epds-rice-card`) and 1 Central scheme (`pm-ujjwala-yojana`) intentionally retain `NEEDS_REVIEW` markers on unverified income, landholding, or G.O.-specific rules. Consequently, qualifying citizens receive non-definitive `POTENTIALLY_ELIGIBLE` (`is_definitive=false`) instead of fabricating unverified `ELIGIBLE` approvals.",
            "- **Synthetic Citizen Inputs**: Profiles are synthetic fixtures verifying deterministic Python behavior rather than real-world citizen field accuracy.",
            "- **Browser Telugu Speech Synthesis**: Telugu spoken summaries rely on Web Speech API (`speechSynthesis`) voices installed in the user's browser/OS and gracefully show an explicit text fallback when unavailable.",
            "",
        ]
    )
    return "\n".join(lines)


def write_r3_evaluation_report(path: Path | None = None) -> tuple[Path, R3BenchmarkSummary]:
    target = path or DEFAULT_REPORT_PATH
    summary = run_r3_eligibility_benchmark()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render_r3_evaluation_report(summary), encoding="utf-8")
    return target, summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Run SchemeProof AI R3 citizen eligibility benchmark.")
    parser.add_argument(
        "--write-report",
        action="store_true",
        help="Write evaluation report to backend/docs/r3_eligibility_evaluation_report.md",
    )
    args = parser.parse_args()

    if args.write_report:
        out_path, summary = write_r3_evaluation_report()
        print(f"Wrote R3 evaluation report to {out_path}")
    else:
        summary = run_r3_eligibility_benchmark()

    print(
        f"R3 Benchmark: passed={summary.passed_profiles}/{summary.total_profiles}, "
        f"accuracy={summary.accuracy:.4f}, avg_latency_ms={summary.avg_latency_ms:.3f}"
    )


if __name__ == "__main__":
    main()
