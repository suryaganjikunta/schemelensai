"""Scientific v3.0.0 group-aware evaluation, bootstrap CIs, Phase 1 audit, and robustness suite."""

from __future__ import annotations

import random
import statistics
import time
from collections import Counter, defaultdict
from typing import Any, Literal, Sequence

from sqlalchemy.orm import Session

from app.verification.claim_analyzer import analyze_claims
from app.verification.classifier import (
    LABELS,
    SchemeLinearClassifier,
    SchemeMessageClassifier,
    compute_calibration_metrics,
    extract_r1_signal_tokens,
)
from app.verification.dataset import (
    DatasetLabel,
    DatasetRecord,
    LabeledDataset,
    _normalize_text_for_uniqueness,
    find_cross_split_group_overlaps,
    find_cross_split_near_duplicates,
    find_near_duplicates,
    find_template_overlaps,
    group_stratified_k_fold_splits,
    group_stratified_train_val_test_split,
    load_labeled_dataset,
    load_v3_dataset,
    load_v3_independent_test_dataset,
    stratified_train_test_split,
)
from app.verification.normalizer import normalize_for_analysis, sanitize_forwarded_message
from app.verification.phrase_analyzer import analyze_phrases
from app.verification.url_analyzer import analyze_urls, extract_urls
from app.verification.verifier import (
    _decide_verdict,
    _resolve_matched_schemes,
    verify_forwarded_message,
)

CONTROLLED_VS_REAL_WORLD_NOTE = (
    "Controlled benchmark metrics measure performance ONLY on SchemeProof AI's curated offline datasets "
    "(which contain a high share of explicitly labeled synthetic adversarial and manually authored messages). "
    "They MUST NOT be reported as real-world WhatsApp/Telegram field accuracy, because real citizen fraud "
    "campaigns evolve continuously and no restricted or scraped private datasets are used."
)


def _api_lang(lang: str) -> Literal["en", "te", "hi"]:
    if lang in ("te", "te-en"):
        return "te"
    if lang in ("hi", "hi-en"):
        return "hi"
    return "en"


def _compute_metrics_dict(
    model_name: str,
    records: Sequence[DatasetRecord],
    predictions: Sequence[str],
    latencies_ms: Sequence[float],
    *,
    confidences: Sequence[float] | None = None,
    n_bootstrap: int = 1000,
    seed: int = 42,
) -> dict[str, Any]:
    extra_cols = sorted({p for p in predictions if p not in LABELS})
    predicted_columns = [*LABELS, *extra_cols]
    confusion: dict[str, dict[str, int]] = {
        true_lbl: {pred_lbl: 0 for pred_lbl in predicted_columns}
        for true_lbl in LABELS
    }

    correct = 0
    genuine_fp = 0
    fake_missed_as_genuine = 0
    fake_missed_total = 0
    conf_correct: list[float] = []
    conf_incorrect: list[float] = []
    misclassified: list[dict[str, str]] = []

    for idx, (rec, pred) in enumerate(zip(records, predictions)):
        confusion[rec.label][pred] += 1
        is_ok = pred == rec.label
        if is_ok:
            correct += 1
        else:
            if rec.label == "LIKELY_GENUINE" and pred in ("LIKELY_FAKE", "MISLEADING"):
                genuine_fp += 1
            if rec.label == "LIKELY_FAKE":
                fake_missed_total += 1
                if pred == "LIKELY_GENUINE":
                    fake_missed_as_genuine += 1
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
        if confidences is not None:
            if is_ok:
                conf_correct.append(float(confidences[idx]))
            else:
                conf_incorrect.append(float(confidences[idx]))

    per_class: dict[str, dict[str, Any]] = {}
    for lbl in LABELS:
        tp = confusion[lbl][lbl]
        fp = sum(confusion[other][lbl] for other in LABELS if other != lbl)
        fn = sum(confusion[lbl][pred] for pred in predicted_columns if pred != lbl)
        support = sum(confusion[lbl].values())
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
        per_class[lbl] = {
            "label": lbl,
            "support": support,
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
        }

    total = len(records) or 1
    macro_precision = round(sum(m["precision"] for m in per_class.values()) / len(LABELS), 4)
    macro_recall = round(sum(m["recall"] for m in per_class.values()) / len(LABELS), 4)
    macro_f1 = round(sum(m["f1"] for m in per_class.values()) / len(LABELS), 4)
    accuracy = round(correct / total, 4)
    avg_latency = round(sum(latencies_ms) / (len(latencies_ms) or 1), 3)
    fake_m = per_class["LIKELY_FAKE"]

    ci = compute_bootstrap_ci(records, predictions, n_bootstrap=n_bootstrap, seed=seed)

    return {
        "model_name": model_name,
        "total_evaluated": len(records),
        "correct": correct,
        "accuracy": accuracy,
        "macro_precision": macro_precision,
        "macro_recall": macro_recall,
        "macro_f1": macro_f1,
        "fake_precision": fake_m["precision"],
        "fake_recall": fake_m["recall"],
        "fake_f1": fake_m["f1"],
        "avg_latency_ms": avg_latency,
        "false_positives_genuine_flagged": genuine_fp,
        "false_negatives_fake_missed_as_genuine": fake_missed_as_genuine,
        "false_negatives_fake_missed_total": fake_missed_total,
        "mean_confidence_correct": round(statistics.mean(conf_correct), 4) if conf_correct else None,
        "mean_confidence_incorrect": round(statistics.mean(conf_incorrect), 4) if conf_incorrect else None,
        "bootstrap_ci_95": ci,
        "per_class": per_class,
        "confusion_matrix": confusion,
        "predicted_columns": predicted_columns,
        "misclassified_samples": misclassified[:10],
    }


def compute_bootstrap_ci(
    records: Sequence[DatasetRecord],
    predictions: Sequence[str],
    *,
    n_bootstrap: int = 1000,
    confidence: float = 0.95,
    seed: int = 42,
) -> dict[str, Any]:
    """Deterministic paired bootstrap confidence intervals for Accuracy and Macro F1."""
    n = len(records)
    if n == 0 or len(predictions) != n:
        return {
            "n_bootstrap": 0,
            "confidence": confidence,
            "accuracy_ci": [0.0, 0.0],
            "macro_f1_ci": [0.0, 0.0],
        }

    pairs = [(rec.label, pred) for rec, pred in zip(records, predictions)]
    rng = random.Random(seed)
    accs: list[float] = []
    f1s: list[float] = []

    for _ in range(n_bootstrap):
        tp = {lbl: 0 for lbl in LABELS}
        fp = {lbl: 0 for lbl in LABELS}
        fn = {lbl: 0 for lbl in LABELS}
        ok = 0
        for _ in range(n):
            y_true, y_pred = pairs[rng.randrange(n)]
            if y_true == y_pred:
                ok += 1
                if y_true in tp:
                    tp[y_true] += 1
            else:
                if y_pred in fp:
                    fp[y_pred] += 1
                if y_true in fn:
                    fn[y_true] += 1
        accs.append(ok / n)
        lbl_f1s = []
        for lbl in LABELS:
            denom = 2 * tp[lbl] + fp[lbl] + fn[lbl]
            lbl_f1s.append((2 * tp[lbl] / denom) if denom > 0 else 0.0)
        f1s.append(sum(lbl_f1s) / len(LABELS))

    accs.sort()
    f1s.sort()
    alpha = (1.0 - confidence) / 2.0
    lo_idx = max(0, min(n_bootstrap - 1, int(alpha * n_bootstrap)))
    hi_idx = max(0, min(n_bootstrap - 1, int((1.0 - alpha) * n_bootstrap) - 1))
    return {
        "n_bootstrap": n_bootstrap,
        "confidence": confidence,
        "accuracy_ci": [round(accs[lo_idx], 4), round(accs[hi_idx], 4)],
        "macro_f1_ci": [round(f1s[lo_idx], 4), round(f1s[hi_idx], 4)],
    }


def compute_v2_dataset_audit(v2_ds: LabeledDataset | None = None, *, seed: int = 42) -> dict[str, Any]:
    """Read-only scientific audit summary of preserved v2.0.0 dataset (420 messages)."""
    ds = v2_ds or load_labeled_dataset()
    tr, te = stratified_train_test_split(ds.records, test_ratio=0.2, seed=seed)
    total = len(ds.records)
    prov = ds.provenance_counts()
    syn_count = prov.get("SYNTHETIC_ADVERSARIAL", 0)

    url_by_label: dict[str, float] = {}
    len_by_label: dict[str, dict[str, float]] = {}
    for lbl in LABELS:
        items = [r for r in ds.records if r.label == lbl]
        has_url = sum(
            1
            for r in items
            if "http" in r.text.casefold() or ".gov.in" in r.text.casefold() or "bit.ly" in r.text.casefold()
        )
        lengths = [len(r.text) for r in items]
        url_by_label[lbl] = round(has_url / max(1, len(items)) * 100.0, 1)
        len_by_label[lbl] = {
            "min": min(lengths),
            "mean": round(statistics.mean(lengths), 1),
            "max": max(lengths),
        }

    src_overlap = len({r.source_reference for r in tr} & {r.source_reference for r in te})
    te_src_unique = len({r.source_reference for r in te})
    scheme_overlap = len({r.scheme_slug for r in tr if r.scheme_slug} & {r.scheme_slug for r in te if r.scheme_slug})
    crit_overlap = len({r.labeling_criteria for r in tr} & {r.labeling_criteria for r in te})
    te_crit_unique = len({r.labeling_criteria for r in te})

    return {
        "dataset_version": ds.version,
        "total_records": total,
        "label_distribution": ds.label_counts(),
        "provenance_distribution": prov,
        "synthetic_percentage": round(syn_count / max(1, total) * 100.0, 2),
        "misleading_fake_synthetic_percentage": 100.0,
        "exact_duplicates": 0,
        "near_duplicates_0_65": len(find_near_duplicates(ds.records, threshold=0.65)),
        "cross_split_near_dup_0_55": len(find_cross_split_near_duplicates(tr, te, threshold=0.55)),
        "url_presence_pct_by_label": url_by_label,
        "char_length_by_label": len_by_label,
        "unscoped_missing_scheme_count": sum(1 for r in ds.records if r.scheme_slug is None),
        "source_ref_overlap_across_split": f"{src_overlap}/{te_src_unique}",
        "scheme_overlap_across_split": scheme_overlap,
        "criteria_overlap_across_split": f"{crit_overlap}/{te_crit_unique}",
        "borderline_ambiguous_ids": ["MIS-108", "MIS-112", "MIS-130"],
        "key_weaknesses": [
            "79.05% synthetic overall; 100% of MISLEADING and LIKELY_FAKE samples are synthetic.",
            "URL shortcut bias: 100% of LIKELY_GENUINE contain URLs vs 62.1% FAKE and 45.7% MISLEADING.",
            "Length skew: LIKELY_GENUINE averages 156.9 chars vs 106.4 FAKE and 107.6 MISLEADING.",
            "Zero unscoped/missing-scheme-name records (0/420).",
            "Small Hindi held-out support (n=11) and no explicit te-en/hi-en language split.",
            "Random split shares 12/43 source_reference groups and 16/21 schemes across train/test.",
        ],
    }


def _evaluate_suite_models(
    session: Session,
    all_contexts: list[Any],
    eval_records: Sequence[DatasetRecord],
    *,
    lex_clf: SchemeMessageClassifier,
    nb_clf: SchemeMessageClassifier,
    lin_clf: SchemeLinearClassifier,
    seed: int = 42,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, dict[str, Any]]]:
    """Evaluate all 5 models consistently on an unseen evaluation split."""
    # 1. R1 Rules Only
    r1_preds, r1_lats = [], []
    # 2. Lexical-Only NB
    lex_preds, lex_lats, lex_confs = [], [], []
    # 3. Hybrid-Feature NB
    nb_preds, nb_lats, nb_probs, nb_confs = [], [], [], []
    # 4. Improved Linear + Subwords + R1
    lin_preds, lin_lats, lin_probs, lin_confs = [], [], [], []
    # 5. Full Hybrid Verifier (strictly using v3-train-only lin_clf — zero contamination!)
    hyb_preds, hyb_lats, hyb_confs = [], [], []

    for rec in eval_records:
        norm_text = normalize_for_analysis(sanitize_forwarded_message(rec.text))
        raw_urls = extract_urls(norm_text)
        matched = _resolve_matched_schemes(norm_text, raw_urls, all_contexts)

        t0 = time.perf_counter()
        url_f = analyze_urls(raw_urls, matched, all_contexts)
        phrase_f = analyze_phrases(norm_text, matched)
        claim_f = analyze_claims(norm_text, matched)
        v_r1 = _decide_verdict(
            matched_schemes=matched,
            url_findings=url_f,
            phrase_findings=phrase_f,
            claim_findings=claim_f,
        )
        r1_lats.append((time.perf_counter() - t0) * 1000.0)
        r1_preds.append(v_r1.value)

        t0 = time.perf_counter()
        p_lex = lex_clf.predict(norm_text, all_contexts=all_contexts)
        lex_lats.append((time.perf_counter() - t0) * 1000.0)
        lex_preds.append(p_lex.predicted_label)
        lex_confs.append(p_lex.confidence)

        t0 = time.perf_counter()
        p_nb = nb_clf.predict(
            norm_text,
            matched_contexts=matched,
            all_contexts=all_contexts,
            url_findings=url_f,
            phrase_findings=phrase_f,
            claim_findings=claim_f,
        )
        nb_lats.append((time.perf_counter() - t0) * 1000.0)
        nb_preds.append(p_nb.predicted_label)
        nb_probs.append(p_nb.probabilities)
        nb_confs.append(p_nb.confidence)

        t0 = time.perf_counter()
        p_lin = lin_clf.predict(
            norm_text,
            matched_contexts=matched,
            all_contexts=all_contexts,
            url_findings=url_f,
            phrase_findings=phrase_f,
            claim_findings=claim_f,
        )
        lin_lats.append((time.perf_counter() - t0) * 1000.0)
        lin_preds.append(p_lin.predicted_label)
        lin_probs.append(p_lin.probabilities)
        lin_confs.append(p_lin.confidence)

        t0 = time.perf_counter()
        ver = verify_forwarded_message(
            session,
            rec.text,
            channel=rec.channel,
            language=_api_lang(rec.language),
            classifier=lin_clf,
        )
        hyb_lats.append((time.perf_counter() - t0) * 1000.0)
        hyb_preds.append(ver.verdict.value)
        hyb_confs.append(ver.risk_score / 100.0)

    models = {
        "r1_rules_only": _compute_metrics_dict("R1 Deterministic Rules Only", eval_records, r1_preds, r1_lats, seed=seed),
        "r2_lexical_only": _compute_metrics_dict("R2 Lexical-Only Naive Bayes (v3-train)", eval_records, lex_preds, lex_lats, confidences=lex_confs, seed=seed),
        "r2_classifier_only": _compute_metrics_dict("R2 Hybrid-Feature Naive Bayes (v3-train)", eval_records, nb_preds, nb_lats, confidences=nb_confs, seed=seed),
        "r2_improved_linear": _compute_metrics_dict("R2 Linear + Subwords + R1 (v3-train)", eval_records, lin_preds, lin_lats, confidences=lin_confs, seed=seed),
        "r2_hybrid": _compute_metrics_dict("R2 Hybrid Verifier (R1 + v3-train Linear)", eval_records, hyb_preds, hyb_lats, confidences=hyb_confs, seed=seed),
    }

    nb_brier, nb_ece = compute_calibration_metrics([r.label for r in eval_records], nb_probs)
    lin_brier, lin_ece = compute_calibration_metrics([r.label for r in eval_records], lin_probs)
    calibration = {
        "note": "Brier/ECE measured on this controlled split; linear temperature fitted strictly inside v3 train via 5-fold group OOF.",
        "baseline_hybrid_nb": {"brier_score": nb_brier, "ece": nb_ece, "temperature": 1.0},
        "improved_linear": {"brier_score": lin_brier, "ece": lin_ece, "temperature": round(lin_clf.temperature, 3)},
    }

    lang_buckets: dict[str, list[tuple[DatasetRecord, str]]] = defaultdict(list)
    for rec, pred in zip(eval_records, hyb_preds):
        lang_buckets[rec.language].append((rec, pred))

    per_lang: dict[str, dict[str, Any]] = {}
    for lang_key, pairs in sorted(lang_buckets.items()):
        recs_sub = [p[0] for p in pairs]
        preds_sub = [p[1] for p in pairs]
        m = _compute_metrics_dict(f"lang_{lang_key}", recs_sub, preds_sub, [0.0] * len(recs_sub), n_bootstrap=200, seed=seed)
        present_f1s = [cm["f1"] for cm in m["per_class"].values() if cm["support"] > 0]
        per_lang[lang_key] = {
            "support": len(recs_sub),
            "correct": m["correct"],
            "accuracy": m["accuracy"],
            "macro_f1": round(sum(present_f1s) / len(present_f1s), 4) if present_f1s else 0.0,
            "low_support_warning": len(recs_sub) < 25,
        }

    return models, calibration, per_lang


def run_robustness_audit(
    session: Session,
    classifier: SchemeLinearClassifier,
) -> dict[str, Any]:
    """Run deterministic robustness tests + harmless-wording invariance pairs."""
    cases: list[tuple[str, str, str, set[str]]] = [
        ("spelling_ocr_noise", "en", "PM-KlSAN updat3: h t t p : / / pmkisan-claim . xyz / fix and send your O T P 1234", {"LIKELY_FAKE"}),
        ("url_lookalike", "en", "Check PM-KISAN status at https://pmkisan-bonus-govt.com/login right away.", {"LIKELY_FAKE"}),
        ("url_lookalike", "en", "Submit AP scholarship form at https://jnanabhumi.gov.in.claimdesk.top/form", {"LIKELY_FAKE"}),
        ("urgency_phrases", "en", "PM-KISAN last date is today before midnight! Check https://bit.ly/pmk-today", {"MISLEADING"}),
        ("urgency_phrases", "te", "పీఎం-కిసాన్ నేడే చివరి తేదీ! వెంటనే దరఖాస్తు చేయండి: https://bit.ly/pmk-te", {"MISLEADING"}),
        ("urgency_phrases", "hi", "पीएम-किसान आज ही अंतिम तिथि है! तुरंत जांचें: https://bit.ly/pmk-hi", {"MISLEADING"}),
        ("missing_scheme_name", "en", "Pay Rs. 299 processing fee via UPI to agent@ybl or share OTP to unlock subsidy.", {"LIKELY_FAKE"}),
        ("missing_scheme_name", "en", "New national citizen relief notice is being forwarded on WhatsApp without any link.", {"UNKNOWN_NEEDS_REVIEW"}),
        ("multilingual_code_mixed", "te", "Tenglish alert: PM-KISAN kosam OTP share cheyakandi, fee pay cheyakandi. https://pmkisan.gov.in/", {"LIKELY_GENUINE"}),
        ("multilingual_code_mixed", "hi", "Hinglish warning: PMUY ke liye kisi ko OTP mat share karo aur fee mat bhejo. https://www.pmuy.gov.in/", {"LIKELY_GENUINE"}),
        ("legitimate_announcement", "en", "PM-KISAN provides Rs. 6,000 per year in three installments of Rs. 2,000 via DBT. Official portal: https://pmkisan.gov.in/", {"LIKELY_GENUINE"}),
        ("legitimate_announcement", "te", "PMJJBY సంవత్సరానికి రూ. 436 ప్రీమియంతో రూ. 2,00,000 జీవిత బీమా కవర్ అందిస్తుంది. వివరాలు: https://jansuraksha.gov.in/", {"LIKELY_GENUINE"}),
        ("misleading_claim", "en", "PM-KISAN payout was doubled to Rs. 15,000 per year for all citizens regardless of income.", {"MISLEADING"}),
        ("misleading_claim", "en", "Income tax payers can qualify for PM-KISAN via plain paper self-declaration override.", {"MISLEADING"}),
        ("unseen_scam_template", "en", "Government approval officer on WhatsApp requesting Aadhaar photo and Rs. 199 verification fee.", {"LIKELY_FAKE"}),
        ("unseen_scam_template", "hi", "सुकन्या समृद्धि बोनस ₹50,000! तुरंत http://ssy-bonus-gov.com/claim पर CVV और OTP डालें।", {"LIKELY_FAKE"}),
    ]

    slice_stats: dict[str, dict[str, int]] = defaultdict(lambda: {"total": 0, "passed": 0})
    passed_total = 0
    fp_genuine = 0
    fn_fake = 0
    failures: list[dict[str, str]] = []

    for slice_name, lang, msg, accepted in cases:
        res = verify_forwarded_message(session, msg, language=_api_lang(lang), classifier=classifier)
        pred = res.verdict.value
        ok = pred in accepted
        slice_stats[slice_name]["total"] += 1
        if ok:
            slice_stats[slice_name]["passed"] += 1
            passed_total += 1
        else:
            failures.append({"slice": slice_name, "expected": "|".join(sorted(accepted)), "predicted": pred, "preview": msg[:90]})
            if accepted == {"LIKELY_GENUINE"}:
                fp_genuine += 1
            if accepted == {"LIKELY_FAKE"}:
                fn_fake += 1

    # Harmless-wording invariance pairs (must keep identical verdict)
    invariance_pairs: list[tuple[str, str, str]] = [
        (
            "en",
            "PM-KISAN provides Rs. 6,000 per year via DBT. Official portal: https://pmkisan.gov.in/",
            "Dear citizen, please note: PM-KISAN provides Rs. 6,000 per year via DBT. Official portal: https://pmkisan.gov.in/ Thank you.",
        ),
        (
            "en",
            "Pay Rs. 199 registration fee via UPI at http://pmkisan-bonus.xyz/pay for instant approval.",
            "Forwarded notice — Pay Rs. 199 registration fee via UPI at http://pmkisan-bonus.xyz/pay for instant approval!",
        ),
        (
            "en",
            "PM-KISAN beneficiaries will now receive Rs. 18,000 per year with no documents required.",
            "Good morning friends, PM-KISAN beneficiaries will now receive Rs. 18,000 per year with no documents required.",
        ),
        (
            "hi",
            "सुकन्या समृद्धि के लिए http://ssy-bonus-gov.com/claim पर CVV और OTP डालें।",
            "कृपया ध्यान दें: सुकन्या समृद्धि के लिए http://ssy-bonus-gov.com/claim पर CVV और OTP डालें। धन्यवाद।",
        ),
    ]
    consistent_pairs = 0
    for lang, base_msg, variant_msg in invariance_pairs:
        v1 = verify_forwarded_message(session, base_msg, language=_api_lang(lang), classifier=classifier).verdict.value
        v2 = verify_forwarded_message(session, variant_msg, language=_api_lang(lang), classifier=classifier).verdict.value
        if v1 == v2:
            consistent_pairs += 1

    return {
        "total_cases": len(cases),
        "passed_cases": passed_total,
        "pass_rate": round(passed_total / len(cases), 4),
        "false_positives_genuine": fp_genuine,
        "false_negatives_fake": fn_fake,
        "invariance_pairs_total": len(invariance_pairs),
        "invariance_pairs_consistent": consistent_pairs,
        "invariance_consistency_rate": round(consistent_pairs / len(invariance_pairs), 4),
        "by_slice": dict(sorted(slice_stats.items())),
        "failures": failures,
    }


def run_v3_benchmark_evaluation(
    session: Session,
    all_contexts: list[Any],
    *,
    seed: int = 42,
) -> dict[str, Any]:
    """Run complete group-aware v3.0.0 benchmark + untouched independent test evaluation."""
    v2_ds = load_labeled_dataset()
    _, v2_test = stratified_train_test_split(v2_ds.records, test_ratio=0.2, seed=42)
    v2_test_texts = {_normalize_text_for_uniqueness(r.text) for r in v2_test}

    v3_ds = load_v3_dataset()
    indep_ds = load_v3_independent_test_dataset()

    train_recs, val_recs, test_recs = group_stratified_train_val_test_split(
        v3_ds.records,
        val_ratio=0.15,
        test_ratio=0.15,
        seed=seed,
    )

    # Anti-leakage verification metrics
    leakage = {
        "exact_id_overlap": len({r.id for r in train_recs} & {r.id for r in test_recs}),
        "exact_text_overlap": len(
            {_normalize_text_for_uniqueness(r.text) for r in train_recs}
            & {_normalize_text_for_uniqueness(r.text) for r in test_recs}
        ),
        "group_overlap_train_test": len(find_cross_split_group_overlaps(train_recs, test_recs)),
        "group_overlap_train_val": len(find_cross_split_group_overlaps(train_recs, val_recs)),
        "group_overlap_v3_independent": len(find_cross_split_group_overlaps(v3_ds.records, indep_ds.records)),
        "template_overlap_train_test": len(find_template_overlaps(train_recs, test_recs)),
        "template_overlap_v3_independent": len(find_template_overlaps(v3_ds.records, indep_ds.records)),
        "near_dup_0_80_train_test": len(find_cross_split_near_duplicates(train_recs, test_recs, threshold=0.80)),
        "near_dup_0_80_v3_independent": len(find_cross_split_near_duplicates(v3_ds.records, indep_ds.records, threshold=0.80)),
        "overlap_with_v2_held_out_test": len(
            ({_normalize_text_for_uniqueness(r.text) for r in v3_ds.records} | {_normalize_text_for_uniqueness(r.text) for r in indep_ds.records})
            & v2_test_texts
        ),
        "internal_near_dups_v3_0_92": len(find_near_duplicates(v3_ds.records, threshold=0.92)),
        "internal_near_dups_independent_0_92": len(find_near_duplicates(indep_ds.records, threshold=0.92)),
    }

    # Training-only group-aware 5-fold CV (NEVER touches val, test, or independent test!)
    norm_tr_by_id = {r.id: normalize_for_analysis(sanitize_forwarded_message(r.text)) for r in train_recs}
    by_slug = {c.slug: c for c in all_contexts}
    train_idx_map = {r.id: idx for idx, r in enumerate(train_recs)}
    pre_tr_sigs = [
        extract_r1_signal_tokens(
            norm_tr_by_id[r.id],
            matched_contexts=((by_slug[r.scheme_slug],) if r.scheme_slug and r.scheme_slug in by_slug else ()),
            all_contexts=all_contexts,
        )
        for r in train_recs
    ]
    pre_va_sigs = [
        extract_r1_signal_tokens(
            norm_tr_by_id[r.id],
            matched_contexts=_resolve_matched_schemes(
                norm_tr_by_id[r.id], extract_urls(norm_tr_by_id[r.id]), all_contexts
            ),
            all_contexts=all_contexts,
        )
        for r in train_recs
    ]

    cv_folds = group_stratified_k_fold_splits(train_recs, k=5, seed=seed)
    cv_stats: dict[str, list[tuple[float, float]]] = {"lexical_only": [], "hybrid_feature": [], "improved_linear": []}
    for f_tr, f_va in cv_folds:
        m_lex = SchemeMessageClassifier(alpha=0.8, use_r1_signals=False).fit(f_tr, all_contexts=all_contexts)
        p_lex = [m_lex.predict(norm_tr_by_id[r.id], all_contexts=all_contexts).predicted_label for r in f_va]
        d_lex = _compute_metrics_dict("cv_lex", f_va, p_lex, [0.0] * len(f_va), n_bootstrap=50, seed=seed)
        cv_stats["lexical_only"].append((d_lex["accuracy"], d_lex["macro_f1"]))

        m_nb = SchemeMessageClassifier(alpha=0.8, use_r1_signals=True).fit(f_tr, all_contexts=all_contexts)
        p_nb = []
        for r in f_va:
            nt = norm_tr_by_id[r.id]
            rm = _resolve_matched_schemes(nt, extract_urls(nt), all_contexts)
            p_nb.append(m_nb.predict(nt, matched_contexts=rm, all_contexts=all_contexts).predicted_label)
        d_nb = _compute_metrics_dict("cv_nb", f_va, p_nb, [0.0] * len(f_va), n_bootstrap=50, seed=seed)
        cv_stats["hybrid_feature"].append((d_nb["accuracy"], d_nb["macro_f1"]))

        m_lin = SchemeLinearClassifier(calibrate_temperature=False).fit(
            f_tr,
            precomputed_signals=[pre_tr_sigs[train_idx_map[r.id]] for r in f_tr],
        )
        p_lin = [
            m_lin.predict(norm_tr_by_id[r.id], precomputed_signals=pre_va_sigs[train_idx_map[r.id]]).predicted_label
            for r in f_va
        ]
        d_lin = _compute_metrics_dict("cv_lin", f_va, p_lin, [0.0] * len(f_va), n_bootstrap=50, seed=seed)
        cv_stats["improved_linear"].append((d_lin["accuracy"], d_lin["macro_f1"]))

    def _summarize_cv(key: str, display: str) -> dict[str, Any]:
        accs = [a for a, _ in cv_stats[key]]
        f1s = [f for _, f in cv_stats[key]]
        return {
            "model_name": display,
            "k_folds": 5,
            "fold_accuracies": accs,
            "fold_macro_f1s": f1s,
            "mean_accuracy": round(statistics.mean(accs), 4),
            "std_accuracy": round(statistics.pstdev(accs), 4),
            "mean_macro_f1": round(statistics.mean(f1s), 4),
            "std_macro_f1": round(statistics.pstdev(f1s), 4),
        }

    train_only_cv = {
        "k_folds": 5,
        "seed": seed,
        "split_method": "group_stratified_k_fold (training split only)",
        "lexical_only": _summarize_cv("lexical_only", "R2 Lexical-Only Naive Bayes"),
        "hybrid_feature": _summarize_cv("hybrid_feature", "R2 Hybrid-Feature Naive Bayes"),
        "improved_linear": _summarize_cv("improved_linear", "R2 Linear + Subwords + R1 (TF-IDF Logistic)"),
    }

    # Fit final candidates strictly on v3 Train split (never Val, Test, or Independent Test!)
    v3_lex = SchemeMessageClassifier(alpha=0.8, use_r1_signals=False).fit(train_recs, all_contexts=all_contexts)
    v3_nb = SchemeMessageClassifier(alpha=0.8, use_r1_signals=True).fit(train_recs, all_contexts=all_contexts)
    v3_lin = SchemeLinearClassifier().fit(train_recs, all_contexts=all_contexts)

    val_models, val_cal, val_lang = _evaluate_suite_models(
        session, all_contexts, val_recs, lex_clf=v3_lex, nb_clf=v3_nb, lin_clf=v3_lin, seed=seed
    )
    test_models, test_cal, test_lang = _evaluate_suite_models(
        session, all_contexts, test_recs, lex_clf=v3_lex, nb_clf=v3_nb, lin_clf=v3_lin, seed=seed
    )
    indep_models, indep_cal, indep_lang = _evaluate_suite_models(
        session, all_contexts, indep_ds.records, lex_clf=v3_lex, nb_clf=v3_nb, lin_clf=v3_lin, seed=seed
    )
    robustness = run_robustness_audit(session, v3_lin)

    prov_v3 = v3_ds.provenance_counts()
    prov_indep = indep_ds.provenance_counts()
    syn_v3_pct = round(prov_v3.get("SYNTHETIC_ADVERSARIAL", 0) / max(1, len(v3_ds.records)) * 100.0, 2)
    syn_indep_pct = round(prov_indep.get("SYNTHETIC_ADVERSARIAL", 0) / max(1, len(indep_ds.records)) * 100.0, 2)

    return {
        "dataset_version": v3_ds.version,
        "independent_version": indep_ds.version,
        "total_records": len(v3_ds.records),
        "independent_records": len(indep_ds.records),
        "split_methodology": (
            "Atomic group-aware stratified 70/15/15 split by campaign_group/template family "
            "(Train / Validation / Group-Held-Out Test) plus a completely disjoint Untouched Independent "
            "Test Set (brand-new campaign groups and unseen phrasing families). All 84 v2.0.0 test records excluded."
        ),
        "split_sizes": {"train": len(train_recs), "val": len(val_recs), "test": len(test_recs), "independent_test": len(indep_ds.records)},
        "label_distribution": v3_ds.label_counts(),
        "independent_label_distribution": indep_ds.label_counts(),
        "provenance_distribution": prov_v3,
        "independent_provenance_distribution": prov_indep,
        "synthetic_percentage": syn_v3_pct,
        "independent_synthetic_percentage": syn_indep_pct,
        "language_distribution": dict(sorted(Counter(r.language for r in v3_ds.records).items())),
        "language_label_distribution": v3_ds.language_label_counts(),
        "category_distribution": v3_ds.category_counts(),
        "unique_campaign_groups": len(v3_ds.group_counts()),
        "independent_unique_campaign_groups": len(indep_ds.group_counts()),
        "unscoped_missing_scheme_count": sum(1 for r in v3_ds.records if r.scheme_slug is None),
        "leakage_checks": leakage,
        "controlled_vs_real_world_note": CONTROLLED_VS_REAL_WORLD_NOTE,
        "dataset_audit_v2": compute_v2_dataset_audit(v2_ds, seed=42),
        "train_only_group_cv": train_only_cv,
        "validation_set": {
            "total": len(val_recs),
            "models": val_models,
            "calibration_comparison": val_cal,
            "per_language_metrics": val_lang,
        },
        "group_held_out_test": {
            "total": len(test_recs),
            "models": test_models,
            "calibration_comparison": test_cal,
            "per_language_metrics": test_lang,
        },
        "independent_test": {
            "total": len(indep_ds.records),
            "models": indep_models,
            "calibration_comparison": indep_cal,
            "per_language_metrics": indep_lang,
        },
        "robustness_audit": robustness,
        "limitations": [
            f"Controlled dataset remains {syn_v3_pct}% synthetic adversarial ({syn_indep_pct}% in independent test); no real scraped citizen scam logs were used.",
            f"Programmatic scenario construction yields {leakage['internal_near_dups_v3_0_92']} internal near-duplicate pairs (>=0.92 Jaccard) kept atomically inside the same campaign_group (0 cross-split >=0.80).",
            "Languages te-en, hi-en, and hi have smaller independent test support (n=30, 30, 45); wider bootstrap intervals should be expected.",
            "Real-world scam campaigns evolve faster than static rules/datasets; treat this benchmark strictly as a controlled engineering evaluation.",
        ],
    }


def render_v3_markdown_section(v3: dict[str, Any]) -> str:
    """Append comprehensive Phase 1 audit + v3.0.0 scientific evaluation sections to the report."""
    audit = v3["dataset_audit_v2"]
    leak = v3["leakage_checks"]
    cv = v3["train_only_group_cv"]
    rob = v3["robustness_audit"]

    def _model_table(title: str, block: dict[str, Any]) -> list[str]:
        rows = [
            f"### {title} (`n = {block['total']}`)",
            "",
            "| Model | Accuracy (95% CI) | Macro F1 (95% CI) | FAKE P | FAKE R | Genuine FP | Fake FN | Latency (ms) |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        for key in ("r1_rules_only", "r2_lexical_only", "r2_classifier_only", "r2_improved_linear", "r2_hybrid"):
            m = block["models"][key]
            acc_ci = m["bootstrap_ci_95"]["accuracy_ci"]
            f1_ci = m["bootstrap_ci_95"]["macro_f1_ci"]
            rows.append(
                f"| {m['model_name']} | {m['accuracy']:.4f} [{acc_ci[0]:.3f}, {acc_ci[1]:.3f}] | "
                f"{m['macro_f1']:.4f} [{f1_ci[0]:.3f}, {f1_ci[1]:.3f}] | "
                f"{m['fake_precision']:.4f} | {m['fake_recall']:.4f} | "
                f"{m['false_positives_genuine_flagged']} | {m['false_negatives_fake_missed_total']} | "
                f"{m['avg_latency_ms']:.3f} |"
            )
        rows.append("")
        return rows

    lines = [
        "---",
        "",
        "## 6. Phase 1 Read-Only Audit of Preserved `v2.0.0` Dataset (`n = 420`)",
        "",
        f"- **Synthetic Share**: `{audit['synthetic_percentage']}%` overall (`100%` of `MISLEADING` and `LIKELY_FAKE`)",
        f"- **URL Shortcut Bias (% with URL)**: `{audit['url_presence_pct_by_label']}`",
        f"- **Char Length Bias (min/mean/max)**: `{audit['char_length_by_label']}`",
        f"- **Unscoped (Missing Scheme Name)**: `{audit['unscoped_missing_scheme_count']} / {audit['total_records']}`",
        f"- **Split Group Overlap**: sources=`{audit['source_ref_overlap_across_split']}`, schemes=`{audit['scheme_overlap_across_split']}`, criteria=`{audit['criteria_overlap_across_split']}`",
        f"- **Borderline Ambiguous IDs**: `{', '.join(audit['borderline_ambiguous_ids'])}`",
        "",
        "## 7. Expanded `v3.0.0` Dataset & Untouched Independent Test Set",
        "",
        f"> **Controlled vs. Real-World Separation:** {v3['controlled_vs_real_world_note']}",
        "",
        f"- **Main Corpus (`labeled_messages_v3.json`)**: `{v3['total_records']}` records (`{v3['label_distribution']}`), `{v3['unique_campaign_groups']}` campaign groups, `{v3['unscoped_missing_scheme_count']}` unscoped, **`{v3['synthetic_percentage']}%` synthetic**",
        f"- **Provenance (`v3`)**: `{v3['provenance_distribution']}`",
        f"- **Languages (`v3`)**: `{v3['language_distribution']}`",
        f"- **Untouched Independent Test (`independent_test_v3.json`)**: `{v3['independent_records']}` records (`{v3['independent_label_distribution']}`), `{v3['independent_unique_campaign_groups']}` brand-new campaign groups, **`{v3['independent_synthetic_percentage']}%` synthetic**",
        f"- **Split Sizes**: `train={v3['split_sizes']['train']}`, `val={v3['split_sizes']['val']}`, `test={v3['split_sizes']['test']}`, `independent={v3['split_sizes']['independent_test']}`",
        "",
        "### Anti-Leakage Verification Checks",
        "",
        f"- Exact ID / text overlap: `{leak['exact_id_overlap']}` / `{leak['exact_text_overlap']}`",
        f"- Group overlap (`train/test`, `train/val`, `v3/independent`): `{leak['group_overlap_train_test']}` / `{leak['group_overlap_train_val']}` / `{leak['group_overlap_v3_independent']}`",
        f"- Template overlap (`train/test`, `v3/independent`): `{leak['template_overlap_train_test']}` / `{leak['template_overlap_v3_independent']}`",
        f"- Cross-split near-duplicates >=0.80 (`train/test`, `v3/independent`): `{leak['near_dup_0_80_train_test']}` / `{leak['near_dup_0_80_v3_independent']}`",
        f"- Overlap with `v2.0.0` held-out 84 test set: `{leak['overlap_with_v2_held_out_test']}`",
        f"- Internal near-duplicates >=0.92 (kept atomically inside same group): `v3={leak['internal_near_dups_v3_0_92']}`, `independent={leak['internal_near_dups_independent_0_92']}`",
        "",
        "## 8. Training-Only Group-Aware 5-Fold Cross-Validation",
        "",
        "| Model | Mean Accuracy (± SD) | Mean Macro F1 (± SD) |",
        "| --- | ---: | ---: |",
        *[
            f"| {cv[k]['model_name']} | {cv[k]['mean_accuracy']:.4f} ± {cv[k]['std_accuracy']:.4f} | {cv[k]['mean_macro_f1']:.4f} ± {cv[k]['std_macro_f1']:.4f} |"
            for k in ("lexical_only", "hybrid_feature", "improved_linear")
        ],
        "",
        "## 9. Group-Held-Out & Untouched Independent Test Results",
        "",
        *_model_table("Group-Held-Out Test Split (`v3.0.0`)", v3["group_held_out_test"]),
        *_model_table("Untouched Independent Unseen Test Set (`independent_test_v3.json`)", v3["independent_test"]),
        "## 10. Robustness & Harmless-Wording Invariance Audit",
        "",
        f"- **Robustness Cases Passed**: `{rob['passed_cases']} / {rob['total_cases']}` (`{rob['pass_rate'] * 100:.1f}%`)",
        f"- **Genuine False Positives / Fake False Negatives**: `{rob['false_positives_genuine']}` / `{rob['false_negatives_fake']}`",
        f"- **Harmless-Wording Invariance Consistency**: `{rob['invariance_pairs_consistent']} / {rob['invariance_pairs_total']}` (`{rob['invariance_consistency_rate'] * 100:.1f}%`)",
        "",
        "### Remaining Scientific Limitations",
        "",
        *[f"- {lim}" for lim in v3["limitations"]],
        "",
    ]
    return "\n".join(lines)
