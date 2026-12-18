"""Reproducible 80/20 held-out evaluator and Markdown report generator for R2."""

from __future__ import annotations

import argparse
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.seed import seed_database
from app.models import Base
from app.verification.claim_analyzer import analyze_claims
from app.verification.classifier import LABELS, SchemeMessageClassifier
from app.verification.dataset import (
    DatasetLabel,
    DatasetRecord,
    LabeledDataset,
    load_labeled_dataset,
    stratified_train_test_split,
)
from app.verification.phrase_analyzer import analyze_phrases
from app.verification.url_analyzer import analyze_urls, extract_urls
from app.verification.verifier import (
    _decide_verdict,
    _load_active_scheme_contexts,
    _resolve_matched_schemes,
    verify_forwarded_message,
)

DEFAULT_REPORT_PATH = Path(__file__).resolve().parents[2] / "docs" / "r2_evaluation_report.md"


@dataclass(frozen=True)
class ClassMetrics:
    label: DatasetLabel
    support: int
    tp: int
    fp: int
    fn: int
    precision: float
    recall: float
    f1: float


@dataclass(frozen=True)
class EvaluationSuiteMetrics:
    model_name: str
    total_evaluated: int
    correct: int
    accuracy: float
    macro_precision: float
    macro_recall: float
    macro_f1: float
    avg_latency_ms: float
    per_class: dict[DatasetLabel, ClassMetrics]
    confusion_matrix: dict[str, dict[str, int]]
    predicted_columns: tuple[str, ...]
    misclassified_samples: tuple[dict[str, str], ...]


@dataclass(frozen=True)
class R2EvaluationSummary:
    dataset_version: str
    total_records: int
    train_count: int
    test_count: int
    seed: int
    test_ratio: float
    label_distribution: dict[str, int]
    provenance_distribution: dict[str, int]
    language_distribution: dict[str, int]
    r1_rules_only: EvaluationSuiteMetrics
    r2_classifier_only: EvaluationSuiteMetrics
    r2_hybrid: EvaluationSuiteMetrics


def compute_classification_metrics(
    model_name: str,
    records: Sequence[DatasetRecord],
    predictions: Sequence[str],
    latencies_ms: Sequence[float],
) -> EvaluationSuiteMetrics:
    """Compute per-class Precision/Recall/F1, Macro F1, Accuracy, and Confusion Matrix."""
    if len(records) != len(predictions):
        raise ValueError("records and predictions must have the same length.")

    extra_cols = sorted({p for p in predictions if p not in LABELS})
    predicted_columns = (*LABELS, *extra_cols)

    confusion: dict[str, dict[str, int]] = {
        true_lbl: {pred_lbl: 0 for pred_lbl in predicted_columns}
        for true_lbl in LABELS
    }

    misclassified: list[dict[str, str]] = []
    correct = 0
    for rec, pred in zip(records, predictions):
        confusion[rec.label][pred] += 1
        if pred == rec.label:
            correct += 1
        else:
            misclassified.append(
                {
                    "id": rec.id,
                    "true_label": rec.label,
                    "predicted_label": pred,
                    "provenance": rec.provenance,
                    "language": rec.language,
                    "text_preview": rec.text[:140] + ("..." if len(rec.text) > 140 else ""),
                }
            )

    per_class: dict[DatasetLabel, ClassMetrics] = {}
    for lbl in LABELS:
        tp = confusion[lbl][lbl]
        fp = sum(confusion[other][lbl] for other in LABELS if other != lbl)
        fn = sum(confusion[lbl][pred] for pred in predicted_columns if pred != lbl)
        support = sum(confusion[lbl].values())

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

        per_class[lbl] = ClassMetrics(
            label=lbl,
            support=support,
            tp=tp,
            fp=fp,
            fn=fn,
            precision=round(precision, 4),
            recall=round(recall, 4),
            f1=round(f1, 4),
        )

    total = len(records) or 1
    macro_precision = round(sum(m.precision for m in per_class.values()) / len(LABELS), 4)
    macro_recall = round(sum(m.recall for m in per_class.values()) / len(LABELS), 4)
    macro_f1 = round(sum(m.f1 for m in per_class.values()) / len(LABELS), 4)
    accuracy = round(correct / total, 4)
    avg_latency = round(sum(latencies_ms) / (len(latencies_ms) or 1), 3)

    return EvaluationSuiteMetrics(
        model_name=model_name,
        total_evaluated=len(records),
        correct=correct,
        accuracy=accuracy,
        macro_precision=macro_precision,
        macro_recall=macro_recall,
        macro_f1=macro_f1,
        avg_latency_ms=avg_latency,
        per_class=per_class,
        confusion_matrix=confusion,
        predicted_columns=predicted_columns,
        misclassified_samples=tuple(misclassified[:10]),
    )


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


def run_r2_evaluation(
    *,
    dataset: LabeledDataset | None = None,
    test_ratio: float = 0.2,
    seed: int = 42,
) -> R2EvaluationSummary:
    """Train strictly on 80% split and evaluate R1, Classifier, and Hybrid on held-out 20%."""
    loaded = dataset or load_labeled_dataset()
    train_records, test_records = stratified_train_test_split(
        loaded.records,
        test_ratio=test_ratio,
        seed=seed,
    )

    train_ids = {r.id for r in train_records}
    test_ids = {r.id for r in test_records}
    if not train_ids.isdisjoint(test_ids):
        raise RuntimeError("Data leakage detected between train and test splits.")

    engine, session = _create_isolated_seeded_session()
    try:
        all_contexts = _load_active_scheme_contexts(session)
        clf = SchemeMessageClassifier(alpha=0.8).fit(train_records, all_contexts=all_contexts)

        # 1. R1 Rules-Only baseline
        r1_preds: list[str] = []
        r1_latencies: list[float] = []
        for rec in test_records:
            t0 = time.perf_counter()
            raw_urls = extract_urls(rec.text)
            matched = _resolve_matched_schemes(rec.text, raw_urls, all_contexts)
            url_findings = analyze_urls(raw_urls, matched, all_contexts)
            phrase_findings = analyze_phrases(rec.text)
            claim_findings = analyze_claims(rec.text, matched)
            verdict = _decide_verdict(
                matched_schemes=matched,
                url_findings=url_findings,
                phrase_findings=phrase_findings,
                claim_findings=claim_findings,
            )
            r1_latencies.append((time.perf_counter() - t0) * 1000.0)
            r1_preds.append(verdict.value)

        # 2. R2 Classifier-Only (Naive Bayes trained on 80% split)
        clf_preds: list[str] = []
        clf_latencies: list[float] = []
        for rec in test_records:
            t0 = time.perf_counter()
            raw_urls = extract_urls(rec.text)
            matched = _resolve_matched_schemes(rec.text, raw_urls, all_contexts)
            pred = clf.predict(rec.text, matched_contexts=matched, all_contexts=all_contexts)
            clf_latencies.append((time.perf_counter() - t0) * 1000.0)
            clf_preds.append(pred.predicted_label)

        # 3. R2 Hybrid Pipeline (`verify_forwarded_message` end-to-end)
        hyb_preds: list[str] = []
        hyb_latencies: list[float] = []
        for rec in test_records:
            t0 = time.perf_counter()
            result = verify_forwarded_message(
                session,
                rec.text,
                channel=rec.channel,
                language=rec.language,
            )
            hyb_latencies.append((time.perf_counter() - t0) * 1000.0)
            hyb_preds.append(result.verdict.value)

        lang_counts = dict(sorted(Counter(r.language for r in loaded.records).items()))
        return R2EvaluationSummary(
            dataset_version=loaded.version,
            total_records=len(loaded.records),
            train_count=len(train_records),
            test_count=len(test_records),
            seed=seed,
            test_ratio=test_ratio,
            label_distribution=loaded.label_counts(),
            provenance_distribution=loaded.provenance_counts(),
            language_distribution=lang_counts,
            r1_rules_only=compute_classification_metrics(
                "R1 Deterministic Rules Only",
                test_records,
                r1_preds,
                r1_latencies,
            ),
            r2_classifier_only=compute_classification_metrics(
                "R2 Naive Bayes Classifier (80%-trained)",
                test_records,
                clf_preds,
                clf_latencies,
            ),
            r2_hybrid=compute_classification_metrics(
                "R2 Hybrid Verifier (R1 + Naive Bayes)",
                test_records,
                hyb_preds,
                hyb_latencies,
            ),
        )
    finally:
        session.close()
        engine.dispose()


def _format_suite_markdown(suite: EvaluationSuiteMetrics) -> str:
    lines = [
        f"### {suite.model_name}",
        "",
        f"- **Evaluated samples**: {suite.total_evaluated} (Correct: {suite.correct})",
        f"- **Accuracy**: {suite.accuracy:.4f}",
        f"- **Macro Precision**: {suite.macro_precision:.4f}",
        f"- **Macro Recall**: {suite.macro_recall:.4f}",
        f"- **Macro F1**: {suite.macro_f1:.4f}",
        f"- **Average Latency**: {suite.avg_latency_ms:.3f} ms / message",
        "",
        "| Class | Support | TP | FP | FN | Precision | Recall | F1 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for lbl in LABELS:
        m = suite.per_class[lbl]
        lines.append(
            f"| `{m.label}` | {m.support} | {m.tp} | {m.fp} | {m.fn} | "
            f"{m.precision:.4f} | {m.recall:.4f} | {m.f1:.4f} |"
        )

    lines.extend(["", "**Confusion Matrix (rows = true label, cols = predicted label):**", ""])
    header = "| True \\ Pred | " + " | ".join(f"`{col}`" for col in suite.predicted_columns) + " |"
    sep = "| --- | " + " | ".join("---:" for _ in suite.predicted_columns) + " |"
    lines.append(header)
    lines.append(sep)
    for true_lbl in LABELS:
        row_cells = " | ".join(
            str(suite.confusion_matrix[true_lbl][col]) for col in suite.predicted_columns
        )
        lines.append(f"| `{true_lbl}` | {row_cells} |")

    if suite.misclassified_samples:
        lines.extend(["", "**Sample Misclassifications / Abstentions:**", ""])
        for sample in suite.misclassified_samples[:5]:
            lines.append(
                f"- `{sample['id']}` ({sample['language']}, {sample['provenance']}): "
                f"true=`{sample['true_label']}`, pred=`{sample['predicted_label']}` — \"{sample['text_preview']}\""
            )

    lines.append("")
    return "\n".join(lines)


def render_evaluation_report(summary: R2EvaluationSummary) -> str:
    """Render a transparent Markdown evaluation report from observed evaluation results."""
    lines = [
        "# SchemeProof AI — R2 Fake Detection & Accuracy Evaluation Report",
        "",
        "## 1. Dataset Overview & Provenance Disclosure",
        "",
        f"- **Dataset Version**: `{summary.dataset_version}`",
        f"- **Total Unique Labeled Messages**: {summary.total_records}",
        f"- **Split Strategy**: Stratified {int((1 - summary.test_ratio) * 100)}/{int(summary.test_ratio * 100)} train/test split (`seed={summary.seed}`)",
        f"- **Train Split Size**: {summary.train_count} messages",
        f"- **Held-Out Test Split Size**: {summary.test_count} messages (strictly unseen during training)",
        "",
        "> **Honesty & Provenance Note:** Only `VERIFIED_OFFICIAL_EXCERPT` records are adapted directly from official government scheme sources seeded in SchemeProof AI (`pm_kisan.json`, `ap_post_matric_scholarship.json`). All `SYNTHETIC_ADVERSARIAL` records are synthetic test constructions modeling scam/misleading/civic patterns. Real-world field precision and recall cannot be claimed solely from synthetic test splits.",
        "",
        "### Distribution Breakdown",
        "",
        "- **Labels**: " + ", ".join(f"`{k}`={v}" for k, v in summary.label_distribution.items()),
        "- **Provenance**: " + ", ".join(f"`{k}`={v}" for k, v in summary.provenance_distribution.items()),
        "- **Languages**: " + ", ".join(f"`{k}`={v}" for k, v in summary.language_distribution.items()),
        "",
        "## 2. Methodology",
        "",
        "1. **R1 Deterministic Baseline**: Evaluates extracted URLs (`analyze_urls`), EN/TE scam/urgency phrase rules (`analyze_phrases`), and SQLAlchemy verified claim checks (`analyze_claims`).",
        "2. **R2 Naive Bayes Risk Classifier (`SchemeMessageClassifier`)**: Pure-Python Multinomial Naive Bayes trained strictly on the 80% training split using case-folded EN/TE unigrams/bigrams and R1 structural signal tokens (`__sig:*`).",
        "3. **R2 Hybrid Pipeline (`verify_forwarded_message`)**: Preserves R1 deterministic precedence (classifier can never mark an unverified message `LIKELY_GENUINE`), surfaces explainable `highlighted_terms` on fake/misleading results, and exposes `classifier_assessment` transparency metrics.",
        "",
        "## 3. Held-Out Test Evaluation Results (n = " + str(summary.test_count) + ")",
        "",
        _format_suite_markdown(summary.r1_rules_only),
        _format_suite_markdown(summary.r2_classifier_only),
        _format_suite_markdown(summary.r2_hybrid),
        "## 4. Known Limitations",
        "",
        "- **Synthetic Test Coverage**: Most misleading/fake records are synthetic adversarial examples; real-world WhatsApp/Telegram fraud tactics evolve continuously.",
        "- **Seeded Scheme Scope**: DB claim verification currently covers active seeded schemes (`pm-kisan`, `ap-post-matric-scholarship-rtf-mtf`); unlisted schemes conservatively yield `UNKNOWN_NEEDS_REVIEW` unless clear scam signals are present.",
        "- **Telugu Script Variations**: Mixed Tanglish / Romanized Telugu transliterations outside current lexical patterns may reduce recall.",
        "",
    ]
    return "\n".join(lines)


def write_evaluation_report(path: Path | None = None) -> tuple[Path, R2EvaluationSummary]:
    target = path or DEFAULT_REPORT_PATH
    summary = run_r2_evaluation()
    report = render_evaluation_report(summary)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(report, encoding="utf-8")
    return target, summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate SchemeProof AI R2 fake detection.")
    parser.add_argument(
        "--write-report",
        action="store_true",
        help="Write Markdown evaluation report to backend/docs/r2_evaluation_report.md",
    )
    args = parser.parse_args()

    if args.write_report:
        out_path, summary = write_evaluation_report()
        print(f"Wrote evaluation report to {out_path}")
    else:
        summary = run_r2_evaluation()

    for suite in (summary.r1_rules_only, summary.r2_classifier_only, summary.r2_hybrid):
        print(
            f"{suite.model_name}: accuracy={suite.accuracy:.4f}, "
            f"macro_precision={suite.macro_precision:.4f}, "
            f"macro_recall={suite.macro_recall:.4f}, "
            f"macro_f1={suite.macro_f1:.4f}, "
            f"avg_latency_ms={suite.avg_latency_ms:.3f}"
        )


if __name__ == "__main__":
    main()
