"""Reproducible 80/20 held-out evaluator and Markdown report generator for R2."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import statistics
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import Base
from app.verification.claim_analyzer import analyze_claims
from app.verification.classifier import (
    LABELS,
    SchemeLinearClassifier,
    SchemeMessageClassifier,
    compute_calibration_metrics,
    extract_r1_signal_tokens,
    get_classifier_for_contexts,
)
from app.verification.dataset import (
    DatasetLabel,
    DatasetRecord,
    LabeledDataset,
    _normalize_text_for_uniqueness,
    find_cross_split_near_duplicates,
    find_near_duplicates,
    find_template_overlaps,
    load_labeled_dataset,
    stratified_k_fold_splits,
    stratified_train_test_split,
)
from app.verification.normalizer import normalize_for_analysis, sanitize_forwarded_message
from app.verification.phrase_analyzer import analyze_phrases
from app.verification.url_analyzer import analyze_urls, extract_urls
from app.verification.verifier import (
    _decide_verdict,
    _load_active_scheme_contexts,
    _resolve_matched_schemes,
    verify_forwarded_message,
)

DEFAULT_REPORT_PATH = Path(__file__).resolve().parents[2] / "docs" / "r2_evaluation_report.md"
DEFAULT_METRICS_JSON_PATH = Path(__file__).resolve().parents[2] / "docs" / "r2_evaluation_metrics.json"
HONESTY_DISCLOSURE = (
    "Only VERIFIED_OFFICIAL_EXCERPT records are adapted directly from official government scheme sources "
    "seeded in SchemeProof AI. MANUALLY_AUTHORED records are manually written citizen advisories/reminders "
    "citing official portals. All SYNTHETIC_ADVERSARIAL records are constructed test cases modeling scam, "
    "misleading, OCR-noise, zero-width, and code-mixed patterns. Real-world field precision and recall "
    "cannot be claimed solely from synthetic or manually authored evaluation splits."
)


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
class CrossValidationModelSummary:
    model_name: str
    k_folds: int
    fold_accuracies: tuple[float, ...]
    fold_macro_f1s: tuple[float, ...]
    mean_accuracy: float
    std_accuracy: float
    mean_macro_f1: float
    std_macro_f1: float


@dataclass(frozen=True)
class CrossValidationSummary:
    k_folds: int
    seed: int
    lexical_only: CrossValidationModelSummary
    hybrid_feature: CrossValidationModelSummary
    improved_linear: CrossValidationModelSummary | None = None


@dataclass(frozen=True)
class R2EvaluationSummary:
    evaluated_at: str
    dataset_version: str
    total_records: int
    train_count: int
    test_count: int
    seed: int
    test_ratio: float
    label_distribution: dict[str, int]
    train_label_distribution: dict[str, int]
    test_label_distribution: dict[str, int]
    provenance_distribution: dict[str, int]
    language_distribution: dict[str, int]
    language_label_distribution: dict[str, dict[str, int]]
    near_duplicate_count: int
    cross_split_near_duplicate_count: int
    cross_split_template_overlap_count: int
    error_analysis_by_language: dict[str, dict[str, int]]
    schemes_covered_count: int
    r1_rules_only: EvaluationSuiteMetrics
    r2_lexical_only: EvaluationSuiteMetrics
    r2_classifier_only: EvaluationSuiteMetrics
    r2_hybrid: EvaluationSuiteMetrics
    cross_validation: CrossValidationSummary
    r2_improved_linear: EvaluationSuiteMetrics | None = None
    calibration_comparison: dict[str, Any] | None = None
    per_language_metrics: dict[str, dict[str, Any]] | None = None
    baseline_vs_improved: dict[str, Any] | None = None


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

    from app.db.seed import seed_database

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
        raise RuntimeError("Data leakage detected: overlapping record IDs between train and test splits.")
    train_texts = {_normalize_text_for_uniqueness(r.text) for r in train_records}
    test_texts = {_normalize_text_for_uniqueness(r.text) for r in test_records}
    if not train_texts.isdisjoint(test_texts):
        raise RuntimeError("Data leakage detected: overlapping normalized texts between train and test splits.")
    near_dups = find_near_duplicates(loaded.records, threshold=0.92)
    cross_split_near_dups = find_cross_split_near_duplicates(train_records, test_records, threshold=0.80)
    template_overlaps = find_template_overlaps(train_records, test_records)
    train_label_dist = dict(sorted(Counter(r.label for r in train_records).items()))
    test_label_dist = dict(sorted(Counter(r.label for r in test_records).items()))
    evaluated_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()

    engine, session = _create_isolated_seeded_session()
    try:
        all_contexts = _load_active_scheme_contexts(session)
        clf = SchemeMessageClassifier(alpha=0.8).fit(train_records, all_contexts=all_contexts)

        # 1. R1 Rules-Only baseline (uses exact production normalization + matched_schemes)
        r1_preds: list[str] = []
        r1_latencies: list[float] = []
        for rec in test_records:
            t0 = time.perf_counter()
            norm_text = normalize_for_analysis(sanitize_forwarded_message(rec.text))
            raw_urls = extract_urls(norm_text)
            matched = _resolve_matched_schemes(norm_text, raw_urls, all_contexts)
            url_findings = analyze_urls(raw_urls, matched, all_contexts)
            phrase_findings = analyze_phrases(norm_text, matched)
            claim_findings = analyze_claims(norm_text, matched)
            verdict = _decide_verdict(
                matched_schemes=matched,
                url_findings=url_findings,
                phrase_findings=phrase_findings,
                claim_findings=claim_findings,
            )
            r1_latencies.append((time.perf_counter() - t0) * 1000.0)
            r1_preds.append(verdict.value)

        # 2. R2 Lexical-Only Naive Bayes (no R1 structural signal tokens)
        lex_clf = SchemeMessageClassifier(alpha=0.8, use_r1_signals=False).fit(
            train_records,
            all_contexts=all_contexts,
        )
        lex_preds: list[str] = []
        lex_latencies: list[float] = []
        for rec in test_records:
            t0 = time.perf_counter()
            norm_text = normalize_for_analysis(sanitize_forwarded_message(rec.text))
            pred = lex_clf.predict(norm_text, all_contexts=all_contexts)
            lex_latencies.append((time.perf_counter() - t0) * 1000.0)
            lex_preds.append(pred.predicted_label)

        # 3. R2 Hybrid-Feature Naive Bayes (lexical + R1 structural signals, trained on 80% split)
        clf_preds: list[str] = []
        clf_probs: list[dict[DatasetLabel, float]] = []
        clf_latencies: list[float] = []
        for rec in test_records:
            t0 = time.perf_counter()
            norm_text = normalize_for_analysis(sanitize_forwarded_message(rec.text))
            raw_urls = extract_urls(norm_text)
            matched = _resolve_matched_schemes(norm_text, raw_urls, all_contexts)
            url_findings = analyze_urls(raw_urls, matched, all_contexts)
            phrase_findings = analyze_phrases(norm_text, matched)
            claim_findings = analyze_claims(norm_text, matched)
            pred = clf.predict(
                norm_text,
                matched_contexts=matched,
                all_contexts=all_contexts,
                url_findings=url_findings,
                phrase_findings=phrase_findings,
                claim_findings=claim_findings,
            )
            clf_latencies.append((time.perf_counter() - t0) * 1000.0)
            clf_preds.append(pred.predicted_label)
            clf_probs.append(pred.probabilities)

        # 3b. R2 Improved Linear Classifier (TF-IDF + char 3-5g + R1 + train-only OOF temperature scaling)
        lin_clf = SchemeLinearClassifier().fit(train_records, all_contexts=all_contexts)
        lin_preds: list[str] = []
        lin_probs: list[dict[DatasetLabel, float]] = []
        lin_latencies: list[float] = []
        for rec in test_records:
            t0 = time.perf_counter()
            norm_text = normalize_for_analysis(sanitize_forwarded_message(rec.text))
            raw_urls = extract_urls(norm_text)
            matched = _resolve_matched_schemes(norm_text, raw_urls, all_contexts)
            url_findings = analyze_urls(raw_urls, matched, all_contexts)
            phrase_findings = analyze_phrases(norm_text, matched)
            claim_findings = analyze_claims(norm_text, matched)
            pred = lin_clf.predict(
                norm_text,
                matched_contexts=matched,
                all_contexts=all_contexts,
                url_findings=url_findings,
                phrase_findings=phrase_findings,
                claim_findings=claim_findings,
            )
            lin_latencies.append((time.perf_counter() - t0) * 1000.0)
            lin_preds.append(pred.predicted_label)
            lin_probs.append(pred.probabilities)

        nb_brier, nb_ece = compute_calibration_metrics([r.label for r in test_records], clf_probs)
        lin_brier, lin_ece = compute_calibration_metrics([r.label for r in test_records], lin_probs)
        calibration_comparison: dict[str, Any] = {
            "note": (
                "Measured on the held-out 84-sample synthetic-heavy test split. "
                "Linear classifier temperature is fitted strictly via 5-fold OOF inside the 336-sample train split. "
                "Lower Brier/ECE means closer alignment on this split, NOT guaranteed real-world calibration."
            ),
            "baseline_hybrid_nb": {
                "brier_score": nb_brier,
                "ece": nb_ece,
                "temperature": 1.0,
            },
            "improved_linear": {
                "brier_score": lin_brier,
                "ece": lin_ece,
                "temperature": round(lin_clf.temperature, 3),
            },
        }

        # 4. R2 Full Hybrid Pipeline (`verify_forwarded_message` end-to-end)
        # Prewarm cached context classifier outside the timing loop for steady-state latency.
        get_classifier_for_contexts(all_contexts)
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

        # 5. Stratified 5-fold CV comparing Lexical-Only NB, Hybrid NB, and Improved Linear Classifier
        norm_by_id = {r.id: normalize_for_analysis(sanitize_forwarded_message(r.text)) for r in loaded.records}
        by_slug = {c.slug: c for c in all_contexts}
        rec_idx_map = {r.id: idx for idx, r in enumerate(loaded.records)}
        pre_train_sigs = [
            extract_r1_signal_tokens(
                norm_by_id[r.id],
                matched_contexts=((by_slug[r.scheme_slug],) if r.scheme_slug and r.scheme_slug in by_slug else ()),
                all_contexts=all_contexts,
            )
            for r in loaded.records
        ]
        pre_eval_sigs = [
            extract_r1_signal_tokens(
                norm_by_id[r.id],
                matched_contexts=_resolve_matched_schemes(
                    norm_by_id[r.id], extract_urls(norm_by_id[r.id]), all_contexts
                ),
                all_contexts=all_contexts,
            )
            for r in loaded.records
        ]

        cv_folds = stratified_k_fold_splits(loaded.records, k=5, seed=seed)
        lex_fold_accs: list[float] = []
        lex_fold_f1s: list[float] = []
        hyb_fold_accs: list[float] = []
        hyb_fold_f1s: list[float] = []
        lin_fold_accs: list[float] = []
        lin_fold_f1s: list[float] = []
        for fold_train, fold_val in cv_folds:
            f_lex = SchemeMessageClassifier(alpha=0.8, use_r1_signals=False).fit(
                fold_train, all_contexts=all_contexts
            )
            f_lex_preds = [
                f_lex.predict(norm_by_id[r.id], all_contexts=all_contexts).predicted_label for r in fold_val
            ]
            f_lex_m = compute_classification_metrics("cv_lex", fold_val, f_lex_preds, [0.0] * len(fold_val))
            lex_fold_accs.append(f_lex_m.accuracy)
            lex_fold_f1s.append(f_lex_m.macro_f1)

            f_hyb = SchemeMessageClassifier(alpha=0.8, use_r1_signals=True).fit(
                fold_train, all_contexts=all_contexts
            )
            f_hyb_preds = []
            for r in fold_val:
                nt = norm_by_id[r.id]
                r_urls = extract_urls(nt)
                r_matched = _resolve_matched_schemes(nt, r_urls, all_contexts)
                f_hyb_preds.append(
                    f_hyb.predict(nt, matched_contexts=r_matched, all_contexts=all_contexts).predicted_label
                )
            f_hyb_m = compute_classification_metrics("cv_hyb", fold_val, f_hyb_preds, [0.0] * len(fold_val))
            hyb_fold_accs.append(f_hyb_m.accuracy)
            hyb_fold_f1s.append(f_hyb_m.macro_f1)

            f_lin = SchemeLinearClassifier(calibrate_temperature=False).fit(
                fold_train,
                precomputed_signals=[pre_train_sigs[rec_idx_map[r.id]] for r in fold_train],
            )
            f_lin_preds = [
                f_lin.predict(norm_by_id[r.id], precomputed_signals=pre_eval_sigs[rec_idx_map[r.id]]).predicted_label
                for r in fold_val
            ]
            f_lin_m = compute_classification_metrics("cv_lin", fold_val, f_lin_preds, [0.0] * len(fold_val))
            lin_fold_accs.append(f_lin_m.accuracy)
            lin_fold_f1s.append(f_lin_m.macro_f1)

        cv_summary = CrossValidationSummary(
            k_folds=5,
            seed=seed,
            lexical_only=CrossValidationModelSummary(
                model_name="R2 Lexical-Only Naive Bayes",
                k_folds=5,
                fold_accuracies=tuple(lex_fold_accs),
                fold_macro_f1s=tuple(lex_fold_f1s),
                mean_accuracy=round(statistics.mean(lex_fold_accs), 4),
                std_accuracy=round(statistics.pstdev(lex_fold_accs), 4),
                mean_macro_f1=round(statistics.mean(lex_fold_f1s), 4),
                std_macro_f1=round(statistics.pstdev(lex_fold_f1s), 4),
            ),
            hybrid_feature=CrossValidationModelSummary(
                model_name="R2 Hybrid-Feature Naive Bayes (Lexical + R1 Signals)",
                k_folds=5,
                fold_accuracies=tuple(hyb_fold_accs),
                fold_macro_f1s=tuple(hyb_fold_f1s),
                mean_accuracy=round(statistics.mean(hyb_fold_accs), 4),
                std_accuracy=round(statistics.pstdev(hyb_fold_accs), 4),
                mean_macro_f1=round(statistics.mean(hyb_fold_f1s), 4),
                std_macro_f1=round(statistics.pstdev(hyb_fold_f1s), 4),
            ),
            improved_linear=CrossValidationModelSummary(
                model_name="R2 Linear + Subwords + R1 (TF-IDF Logistic)",
                k_folds=5,
                fold_accuracies=tuple(lin_fold_accs),
                fold_macro_f1s=tuple(lin_fold_f1s),
                mean_accuracy=round(statistics.mean(lin_fold_accs), 4),
                std_accuracy=round(statistics.pstdev(lin_fold_accs), 4),
                mean_macro_f1=round(statistics.mean(lin_fold_f1s), 4),
                std_macro_f1=round(statistics.pstdev(lin_fold_f1s), 4),
            ),
        )

        lang_counts = dict(sorted(Counter(r.language for r in loaded.records).items()))
        schemes_covered = len({r.scheme_slug for r in loaded.records if r.scheme_slug})
        error_by_lang: dict[str, dict[str, int]] = {}
        for rec, pred in zip(test_records, hyb_preds):
            bucket = error_by_lang.setdefault(rec.language, {"evaluated": 0, "correct": 0, "errors": 0})
            bucket["evaluated"] += 1
            if pred == rec.label:
                bucket["correct"] += 1
            else:
                bucket["errors"] += 1
        hyb_suite = compute_classification_metrics(
            "R2 Hybrid Verifier (R1 + Offline Classifier)",
            test_records,
            hyb_preds,
            hyb_latencies,
        )
        lin_suite = compute_classification_metrics(
            "R2 Linear + Subwords + R1 (TF-IDF Logistic, 80%-trained)",
            test_records,
            lin_preds,
            lin_latencies,
        )

        # Per-language held-out metrics (plus code-mixed Hinglish/Tenglish subset if present)
        lang_groups: dict[str, list[tuple[DatasetRecord, str]]] = {}
        for rec, pred in zip(test_records, hyb_preds):
            lang_groups.setdefault(rec.language, []).append((rec, pred))
            lowered = rec.text.casefold()
            if any(k in lowered for k in ("hinglish", "tenglish", "mat share", "cheyakandi", "ivvakandi", "bhejo", "karo")):
                lang_groups.setdefault("code_mixed", []).append((rec, pred))

        per_language_metrics: dict[str, dict[str, Any]] = {}
        for lang_key, pairs in sorted(lang_groups.items()):
            recs_sub = [p[0] for p in pairs]
            preds_sub = [p[1] for p in pairs]
            sub_m = compute_classification_metrics(f"lang_{lang_key}", recs_sub, preds_sub, [0.0] * len(recs_sub))
            present_f1s = [m.f1 for m in sub_m.per_class.values() if m.support > 0]
            present_macro_f1 = round(sum(present_f1s) / len(present_f1s), 4) if present_f1s else 0.0
            per_language_metrics[lang_key] = {
                "support": len(recs_sub),
                "correct": sub_m.correct,
                "accuracy": sub_m.accuracy,
                "macro_f1": present_macro_f1,
                "low_support_warning": len(recs_sub) < 15,
            }

        # Pre-upgrade held-out reference recorded before R1/R2 intelligence fixes (same n=84, seed=42 split)
        base_f1 = 0.8859
        base_acc = 0.8810
        base_fake_p = 0.7778
        base_fake_r = 1.0000
        hyb_fake = hyb_suite.per_class["LIKELY_FAKE"]
        baseline_vs_improved: dict[str, Any] = {
            "reference_label": "Pre-upgrade v2.0.0 held-out reference (n=84, seed=42)",
            "baseline_hybrid_verifier_f1": base_f1,
            "baseline_hybrid_verifier_acc": base_acc,
            "baseline_hybrid_verifier_fake_precision": base_fake_p,
            "baseline_hybrid_verifier_fake_recall": base_fake_r,
            "improved_hybrid_verifier_f1": hyb_suite.macro_f1,
            "improved_hybrid_verifier_acc": hyb_suite.accuracy,
            "improved_hybrid_verifier_fake_precision": hyb_fake.precision,
            "improved_hybrid_verifier_fake_recall": hyb_fake.recall,
            "delta_f1": round(hyb_suite.macro_f1 - base_f1, 4),
            "delta_acc": round(hyb_suite.accuracy - base_acc, 4),
            "delta_fake_precision": round(hyb_fake.precision - base_fake_p, 4),
        }

        return R2EvaluationSummary(
            evaluated_at=evaluated_at,
            dataset_version=loaded.version,
            total_records=len(loaded.records),
            train_count=len(train_records),
            test_count=len(test_records),
            seed=seed,
            test_ratio=test_ratio,
            label_distribution=loaded.label_counts(),
            train_label_distribution=train_label_dist,
            test_label_distribution=test_label_dist,
            provenance_distribution=loaded.provenance_counts(),
            language_distribution=lang_counts,
            language_label_distribution=loaded.language_label_counts(),
            near_duplicate_count=len(near_dups),
            cross_split_near_duplicate_count=len(cross_split_near_dups),
            cross_split_template_overlap_count=len(template_overlaps),
            error_analysis_by_language=dict(sorted(error_by_lang.items())),
            schemes_covered_count=schemes_covered,
            r1_rules_only=compute_classification_metrics(
                "R1 Deterministic Rules Only",
                test_records,
                r1_preds,
                r1_latencies,
            ),
            r2_lexical_only=compute_classification_metrics(
                "R2 Lexical-Only Naive Bayes (80%-trained)",
                test_records,
                lex_preds,
                lex_latencies,
            ),
            r2_classifier_only=compute_classification_metrics(
                "R2 Hybrid-Feature Naive Bayes (80%-trained)",
                test_records,
                clf_preds,
                clf_latencies,
            ),
            r2_hybrid=hyb_suite,
            cross_validation=cv_summary,
            r2_improved_linear=lin_suite,
            calibration_comparison=calibration_comparison,
            per_language_metrics=per_language_metrics,
            baseline_vs_improved=baseline_vs_improved,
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


def _suite_metrics_to_dict(suite: EvaluationSuiteMetrics) -> dict[str, Any]:
    fake_metrics = suite.per_class["LIKELY_FAKE"]
    return {
        "model_name": suite.model_name,
        "total_evaluated": suite.total_evaluated,
        "correct": suite.correct,
        "accuracy": suite.accuracy,
        "macro_precision": suite.macro_precision,
        "macro_recall": suite.macro_recall,
        "macro_f1": suite.macro_f1,
        "fake_precision": fake_metrics.precision,
        "fake_recall": fake_metrics.recall,
        "fake_f1": fake_metrics.f1,
        "avg_latency_ms": suite.avg_latency_ms,
        "per_class": {
            lbl: {
                "label": m.label,
                "support": m.support,
                "tp": m.tp,
                "fp": m.fp,
                "fn": m.fn,
                "precision": m.precision,
                "recall": m.recall,
                "f1": m.f1,
            }
            for lbl, m in suite.per_class.items()
        },
        "confusion_matrix": suite.confusion_matrix,
        "predicted_columns": list(suite.predicted_columns),
        "misclassified_samples": list(suite.misclassified_samples),
    }


def evaluation_summary_to_dict(summary: R2EvaluationSummary) -> dict[str, Any]:
    """Serialize an R2EvaluationSummary to JSON-safe dictionary preserving all observed metrics."""
    cv = summary.cross_validation
    return {
        "evaluated_at": summary.evaluated_at,
        "dataset_version": summary.dataset_version,
        "seed": summary.seed,
        "test_ratio": summary.test_ratio,
        "total_records": summary.total_records,
        "train_count": summary.train_count,
        "test_count": summary.test_count,
        "schemes_covered_count": summary.schemes_covered_count,
        "label_distribution": summary.label_distribution,
        "train_label_distribution": summary.train_label_distribution,
        "test_label_distribution": summary.test_label_distribution,
        "provenance_distribution": summary.provenance_distribution,
        "language_distribution": summary.language_distribution,
        "language_label_distribution": summary.language_label_distribution,
        "leakage_checks": {
            "exact_id_overlap": 0,
            "exact_text_overlap": 0,
            "near_duplicate_count_0_92": summary.near_duplicate_count,
            "cross_split_near_duplicate_count_0_80": summary.cross_split_near_duplicate_count,
            "cross_split_template_overlap_count": summary.cross_split_template_overlap_count,
        },
        "honesty_disclosure": HONESTY_DISCLOSURE,
        "production_runtime_metadata": {
            "active_pipeline": "R2 Hybrid Verifier (R1 deterministic rules + advisory SchemeLinearClassifier)",
            "active_classifier_class": "SchemeLinearClassifier",
            "active_training_split": "v2.0.0 80% stratified train split (n=336, seed=42)",
            "active_calibration_temperature": round(
                summary.calibration_comparison["improved_linear"]["temperature"], 3
            )
            if summary.calibration_comparison
            else 0.35,
            "standalone_nb_deployed": False,
            "escalation_rule": (
                "Advisory ML only escalates UNKNOWN_NEEDS_REVIEW -> LIKELY_FAKE when "
                "predicted_label=LIKELY_FAKE, confidence>=0.90, >=2 risk terms, and not a negated "
                "cyber-safety advisory; ML can never grant LIKELY_GENUINE."
            ),
            "offline_vs_live_note": (
                "Standalone Hybrid-Feature NB (including the v3 independent-test 95.83% score) "
                "and v3-trained models are offline benchmark comparisons only and are NOT deployed "
                "directly in POST /api/v1/verify."
            ),
        },
        "models": {
            "r1_rules_only": _suite_metrics_to_dict(summary.r1_rules_only),
            "r2_lexical_only": _suite_metrics_to_dict(summary.r2_lexical_only),
            "r2_classifier_only": _suite_metrics_to_dict(summary.r2_classifier_only),
            "r2_hybrid": _suite_metrics_to_dict(summary.r2_hybrid),
            **(
                {"r2_improved_linear": _suite_metrics_to_dict(summary.r2_improved_linear)}
                if summary.r2_improved_linear is not None
                else {}
            ),
        },
        "cross_validation": {
            "k_folds": cv.k_folds,
            "seed": cv.seed,
            "lexical_only": {
                "model_name": cv.lexical_only.model_name,
                "k_folds": cv.lexical_only.k_folds,
                "fold_accuracies": list(cv.lexical_only.fold_accuracies),
                "fold_macro_f1s": list(cv.lexical_only.fold_macro_f1s),
                "mean_accuracy": cv.lexical_only.mean_accuracy,
                "std_accuracy": cv.lexical_only.std_accuracy,
                "mean_macro_f1": cv.lexical_only.mean_macro_f1,
                "std_macro_f1": cv.lexical_only.std_macro_f1,
            },
            "hybrid_feature": {
                "model_name": cv.hybrid_feature.model_name,
                "k_folds": cv.hybrid_feature.k_folds,
                "fold_accuracies": list(cv.hybrid_feature.fold_accuracies),
                "fold_macro_f1s": list(cv.hybrid_feature.fold_macro_f1s),
                "mean_accuracy": cv.hybrid_feature.mean_accuracy,
                "std_accuracy": cv.hybrid_feature.std_accuracy,
                "mean_macro_f1": cv.hybrid_feature.mean_macro_f1,
                "std_macro_f1": cv.hybrid_feature.std_macro_f1,
            },
            **(
                {
                    "improved_linear": {
                        "model_name": cv.improved_linear.model_name,
                        "k_folds": cv.improved_linear.k_folds,
                        "fold_accuracies": list(cv.improved_linear.fold_accuracies),
                        "fold_macro_f1s": list(cv.improved_linear.fold_macro_f1s),
                        "mean_accuracy": cv.improved_linear.mean_accuracy,
                        "std_accuracy": cv.improved_linear.std_accuracy,
                        "mean_macro_f1": cv.improved_linear.mean_macro_f1,
                        "std_macro_f1": cv.improved_linear.std_macro_f1,
                    }
                }
                if cv.improved_linear is not None
                else {}
            ),
        },
        **({"calibration_comparison": summary.calibration_comparison} if summary.calibration_comparison else {}),
        **({"per_language_metrics": summary.per_language_metrics} if summary.per_language_metrics else {}),
        **({"baseline_vs_improved": summary.baseline_vs_improved} if summary.baseline_vs_improved else {}),
        "error_analysis_by_language": summary.error_analysis_by_language,
    }


def load_saved_evaluation_metrics(json_path: Path | None = None) -> dict[str, Any] | None:
    """Safely load persisted R2 evaluation metrics JSON; returns None when missing or invalid."""
    target = json_path or DEFAULT_METRICS_JSON_PATH
    if not target.is_file():
        return None
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def render_evaluation_report(summary: R2EvaluationSummary) -> str:
    """Render a transparent Markdown evaluation report from observed evaluation results."""
    lines = [
        "# SchemeProof AI — R2 Fake Detection & Accuracy Evaluation Report",
        "",
        "## 1. Dataset Overview & Provenance Disclosure",
        "",
        f"- **Evaluated At (UTC)**: `{summary.evaluated_at}`",
        f"- **Dataset Version**: `{summary.dataset_version}`",
        f"- **Total Unique Labeled Messages**: {summary.total_records}",
        f"- **Split Strategy**: Stratified {int((1 - summary.test_ratio) * 100)}/{int(summary.test_ratio * 100)} train/test split (`seed={summary.seed}`)",
        f"- **Train Split Size**: {summary.train_count} messages (" + ", ".join(f"`{k}`={v}" for k, v in summary.train_label_distribution.items()) + ")",
        f"- **Held-Out Test Split Size**: {summary.test_count} messages (strictly unseen during training; " + ", ".join(f"`{k}`={v}" for k, v in summary.test_label_distribution.items()) + ")",
        "",
        f"> **Honesty & Provenance Note:** {HONESTY_DISCLOSURE}",
        "",
        "### Distribution Breakdown",
        "",
        f"- **Seeded Schemes Covered**: {summary.schemes_covered_count} / 21",
        "- **Labels**: " + ", ".join(f"`{k}`={v}" for k, v in summary.label_distribution.items()),
        "- **Provenance**: " + ", ".join(f"`{k}`={v}" for k, v in summary.provenance_distribution.items()),
        "- **Languages**: " + ", ".join(f"`{k}`={v}" for k, v in summary.language_distribution.items()),
        f"- **Near-Duplicate Pairs (token Jaccard >= 0.92)**: {summary.near_duplicate_count}",
        f"- **Cross-Split Near-Duplicate Pairs (>= 0.80)**: {summary.cross_split_near_duplicate_count}",
        f"- **Cross-Split Template Overlaps (URL/number-masked)**: {summary.cross_split_template_overlap_count}",
        "",
        "#### Language × Label Balance",
        "",
        "| Language | `LIKELY_GENUINE` | `MISLEADING` | `LIKELY_FAKE` |",
        "| --- | ---: | ---: | ---: |",
        *[
            (
                f"| `{lang}` | {counts.get('LIKELY_GENUINE', 0)} | "
                f"{counts.get('MISLEADING', 0)} | {counts.get('LIKELY_FAKE', 0)} |"
            )
            for lang, counts in summary.language_label_distribution.items()
        ],
        "",
        "#### Held-Out Error Analysis by Language (Full Hybrid Verifier)",
        "",
        "| Language | Evaluated | Correct | Errors / Abstentions |",
        "| --- | ---: | ---: | ---: |",
        *[
            f"| `{lang}` | {stats['evaluated']} | {stats['correct']} | {stats['errors']} |"
            for lang, stats in summary.error_analysis_by_language.items()
        ],
        "",
        "## 2. Methodology",
        "",
        "1. **R1 Deterministic Baseline**: Evaluates extracted URLs (`analyze_urls`), EN/TE/HI scam/urgency phrase rules (`analyze_phrases`), and SQLAlchemy verified claim checks (`analyze_claims`).",
        "2. **R2 Lexical-Only Naive Bayes (`use_r1_signals=False`)**: Pure-Python Multinomial Naive Bayes trained strictly on EN/TE/HI unigrams and bigrams from the 80% training split (no rule signals).",
        "3. **R2 Hybrid-Feature Naive Bayes (`use_r1_signals=True`)**: Combines lexical unigrams/bigrams with R1 structural signal tokens (`__sig:*`).",
        "4. **R2 Full Hybrid Pipeline (`verify_forwarded_message`)**: Preserves R1 deterministic precedence (classifier can never mark an unverified message `LIKELY_GENUINE`), emits explainable `highlight_spans`, `risk_score`, `confidence_level`, and `classifier_assessment`.",
        "5. **5-Fold Stratified Cross-Validation**: Deterministically partitions all records into 5 disjoint stratified folds (`seed=" + str(summary.seed) + "`) comparing Lexical-Only vs Hybrid-Feature Naive Bayes.",
        "",
        "## 3. Held-Out Test Evaluation Results (n = " + str(summary.test_count) + ")",
        "",
        _format_suite_markdown(summary.r1_rules_only),
        _format_suite_markdown(summary.r2_lexical_only),
        _format_suite_markdown(summary.r2_classifier_only),
        *(
            [_format_suite_markdown(summary.r2_improved_linear)]
            if summary.r2_improved_linear is not None
            else []
        ),
        _format_suite_markdown(summary.r2_hybrid),
        "## 4. Stratified 5-Fold Cross-Validation (Lexical-Only vs Hybrid NB vs Linear + Subwords)",
        "",
        "| Model | Folds | Mean Accuracy (± SD) | Mean Macro F1 (± SD) |",
        "| --- | ---: | ---: | ---: |",
        (
            f"| {summary.cross_validation.lexical_only.model_name} | {summary.cross_validation.k_folds} | "
            f"{summary.cross_validation.lexical_only.mean_accuracy:.4f} ± {summary.cross_validation.lexical_only.std_accuracy:.4f} | "
            f"{summary.cross_validation.lexical_only.mean_macro_f1:.4f} ± {summary.cross_validation.lexical_only.std_macro_f1:.4f} |"
        ),
        (
            f"| {summary.cross_validation.hybrid_feature.model_name} | {summary.cross_validation.k_folds} | "
            f"{summary.cross_validation.hybrid_feature.mean_accuracy:.4f} ± {summary.cross_validation.hybrid_feature.std_accuracy:.4f} | "
            f"{summary.cross_validation.hybrid_feature.mean_macro_f1:.4f} ± {summary.cross_validation.hybrid_feature.std_macro_f1:.4f} |"
        ),
        *(
            [
                (
                    f"| {summary.cross_validation.improved_linear.model_name} | {summary.cross_validation.k_folds} | "
                    f"{summary.cross_validation.improved_linear.mean_accuracy:.4f} ± {summary.cross_validation.improved_linear.std_accuracy:.4f} | "
                    f"{summary.cross_validation.improved_linear.mean_macro_f1:.4f} ± {summary.cross_validation.improved_linear.std_macro_f1:.4f} |"
                )
            ]
            if summary.cross_validation.improved_linear is not None
            else []
        ),
        *(
            [
                "",
                "## 4b. Probability Calibration Comparison (Held-Out Test)",
                "",
                "| Model | Brier Score (↓) | ECE (↓) | Temperature |",
                "| --- | ---: | ---: | ---: |",
                (
                    f"| Baseline Hybrid NB | {summary.calibration_comparison['baseline_hybrid_nb']['brier_score']:.4f} | "
                    f"{summary.calibration_comparison['baseline_hybrid_nb']['ece']:.4f} | "
                    f"{summary.calibration_comparison['baseline_hybrid_nb']['temperature']:.2f} |"
                ),
                (
                    f"| Improved Linear + Subwords + R1 | {summary.calibration_comparison['improved_linear']['brier_score']:.4f} | "
                    f"{summary.calibration_comparison['improved_linear']['ece']:.4f} | "
                    f"{summary.calibration_comparison['improved_linear']['temperature']:.2f} |"
                ),
                "",
                f"> {summary.calibration_comparison['note']}",
            ]
            if summary.calibration_comparison
            else []
        ),
        *(
            [
                "",
                "## 4c. Pre-Upgrade Baseline vs Post-Upgrade Held-Out Comparison",
                "",
                f"- **Reference**: {summary.baseline_vs_improved['reference_label']}",
                f"- **Macro F1**: `{summary.baseline_vs_improved['baseline_hybrid_verifier_f1']:.4f}` → `{summary.baseline_vs_improved['improved_hybrid_verifier_f1']:.4f}` (`{summary.baseline_vs_improved['delta_f1']:+.4f}`)",
                f"- **Accuracy**: `{summary.baseline_vs_improved['baseline_hybrid_verifier_acc']:.4f}` → `{summary.baseline_vs_improved['improved_hybrid_verifier_acc']:.4f}` (`{summary.baseline_vs_improved['delta_acc']:+.4f}`)",
                f"- **FAKE Precision**: `{summary.baseline_vs_improved['baseline_hybrid_verifier_fake_precision']:.4f}` → `{summary.baseline_vs_improved['improved_hybrid_verifier_fake_precision']:.4f}` (`{summary.baseline_vs_improved['delta_fake_precision']:+.4f}`)",
                f"- **FAKE Recall**: `{summary.baseline_vs_improved['baseline_hybrid_verifier_fake_recall']:.4f}` → `{summary.baseline_vs_improved['improved_hybrid_verifier_fake_recall']:.4f}`",
            ]
            if summary.baseline_vs_improved
            else []
        ),
        *(
            [
                "",
                "## 4d. Per-Language Held-Out Performance (Full Hybrid Verifier)",
                "",
                "| Language / Subset | Support | Correct | Accuracy | Macro F1 | Sample Caveat |",
                "| --- | ---: | ---: | ---: | ---: | --- |",
                *[
                    f"| `{k}` | {v['support']} | {v['correct']} | {v['accuracy']:.4f} | {v['macro_f1']:.4f} | "
                    f"{'Small sample — interpret cautiously' if v['low_support_warning'] else 'OK'} |"
                    for k, v in summary.per_language_metrics.items()
                ],
            ]
            if summary.per_language_metrics
            else []
        ),
        "",
        "## 5. Known Limitations",
        "",
        "- **Synthetic Test Coverage**: All misleading/fake records are synthetic adversarial examples; real-world WhatsApp/Telegram fraud campaigns evolve continuously, so real-world accuracy cannot be inferred from these metrics alone.",
        "- **PARTIALLY_VERIFIED AP Schemes**: Official AP state schemes in the DB carry `PARTIALLY_VERIFIED` status with pending Government Orders flagged `NEEDS_REVIEW`, so claim verification stays conservative.",
        "- **Code-Mixed & Regional Variations**: Romanized Tenglish/Hinglish spellings outside current lexical/pattern coverage may reduce recall on unseen field forwards.",
        "",
    ]
    return "\n".join(lines)


def write_evaluation_report(
    path: Path | None = None,
    *,
    json_path: Path | None = None,
    include_v3: bool = True,
) -> tuple[Path, R2EvaluationSummary]:
    from app.verification.v3_evaluator import (
        render_v3_markdown_section,
        run_v3_benchmark_evaluation,
    )

    target = path or DEFAULT_REPORT_PATH
    metrics_target = json_path or DEFAULT_METRICS_JSON_PATH
    summary = run_r2_evaluation()
    payload = evaluation_summary_to_dict(summary)
    report = render_evaluation_report(summary)

    if include_v3:
        engine, session = _create_isolated_seeded_session()
        try:
            all_contexts = _load_active_scheme_contexts(session)
            v3_benchmark = run_v3_benchmark_evaluation(session, all_contexts, seed=summary.seed)
        finally:
            session.close()
            engine.dispose()
        payload["v3_benchmark"] = v3_benchmark
        report = report + "\n" + render_v3_markdown_section(v3_benchmark)

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(report, encoding="utf-8")
    metrics_target.parent.mkdir(parents=True, exist_ok=True)
    metrics_target.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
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

    for suite in (
        summary.r1_rules_only,
        summary.r2_lexical_only,
        summary.r2_classifier_only,
        *( [summary.r2_improved_linear] if summary.r2_improved_linear is not None else [] ),
        summary.r2_hybrid,
    ):
        print(
            f"{suite.model_name}: accuracy={suite.accuracy:.4f}, "
            f"macro_precision={suite.macro_precision:.4f}, "
            f"macro_recall={suite.macro_recall:.4f}, "
            f"macro_f1={suite.macro_f1:.4f}, "
            f"avg_latency_ms={suite.avg_latency_ms:.3f}"
        )
    cv = summary.cross_validation
    print(
        f"5-Fold CV Lexical-Only: accuracy={cv.lexical_only.mean_accuracy:.4f}±{cv.lexical_only.std_accuracy:.4f}, "
        f"macro_f1={cv.lexical_only.mean_macro_f1:.4f}±{cv.lexical_only.std_macro_f1:.4f}"
    )
    print(
        f"5-Fold CV Hybrid-Feature: accuracy={cv.hybrid_feature.mean_accuracy:.4f}±{cv.hybrid_feature.std_accuracy:.4f}, "
        f"macro_f1={cv.hybrid_feature.mean_macro_f1:.4f}±{cv.hybrid_feature.std_macro_f1:.4f}"
    )
    if cv.improved_linear is not None:
        print(
            f"5-Fold CV Improved Linear: accuracy={cv.improved_linear.mean_accuracy:.4f}±{cv.improved_linear.std_accuracy:.4f}, "
            f"macro_f1={cv.improved_linear.mean_macro_f1:.4f}±{cv.improved_linear.std_macro_f1:.4f}"
        )


if __name__ == "__main__":
    main()
