"""Lightweight offline Multinomial Naive Bayes classifier reusing R1 verification signals."""

from __future__ import annotations

import math
import random
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Sequence

from app.verification.claim_analyzer import analyze_claims
from app.verification.dataset import (
    DatasetLabel,
    DatasetRecord,
    load_labeled_dataset,
    stratified_k_fold_splits,
    stratified_train_test_split,
)
from app.verification.enums import ClaimCheckStatus, IndicatorSeverity
from app.verification.phrase_analyzer import analyze_phrases
from app.verification.url_analyzer import analyze_urls, extract_urls

LABELS: tuple[DatasetLabel, ...] = ("LIKELY_GENUINE", "MISLEADING", "LIKELY_FAKE")

_AMOUNT_RE = re.compile(r"(?:₹|rs\.?|inr|रु\.?)\s*([\d,]+(?:\.\d+)?)", re.IGNORECASE)
_TOKEN_RE = re.compile(r"[A-Za-z0-9\u0900-\u097f\u0c00-\u0c7f]+(?:-[A-Za-z0-9\u0900-\u097f\u0c00-\u0c7f]+)*")
_LONG_DIGITS_RE = re.compile(r"\d{10,}")

_STOPWORDS: frozenset[str] = frozenset(
    {
        "the",
        "and",
        "for",
        "that",
        "this",
        "with",
        "your",
        "from",
        "are",
        "was",
        "have",
        "will",
        "has",
        "can",
        "you",
        "our",
        "into",
        "only",
        "all",
        "per",
        "via",
        "here",
        "http",
        "https",
        "www",
        "com",
        "in",
        "on",
        "at",
        "to",
        "of",
        "is",
        "or",
        "by",
        "be",
        "as",
        "an",
        "it",
        "if",
        # Common Hindi postpositions/filler tokens excluded from readable risk terms.
        "के",
        "की",
        "का",
        "को",
        "में",
        "से",
        "पर",
        "है",
        "हैं",
        "और",
        "या",
        "यह",
        "इस",
        "एक",
        "तो",
    }
)


_DEFAULT_NB_CALIBRATION_NOTE = (
    "Uncalibrated Naive Bayes posterior over lexical and R1 structural features; "
    "scores can be overconfident and are NOT calibrated real-world scam probabilities."
)
_LINEAR_CALIBRATION_NOTE_TEMPLATE = (
    "L2-regularized TF-IDF + char 3–5-gram + R1 linear model with train-only 5-fold OOF "
    "temperature scaling (T={temp:.2f}); reflects model confidence on a curated synthetic-heavy split, "
    "NOT a real-world field probability."
)
_GOV_URL_RE = re.compile(r"(?i)\.(?:gov|nic)\.in(?:/|$|\b)")
_NON_GOV_URL_RE = re.compile(r"(?i)(?:https?://|www\.)(?![^\s/]*\.(?:gov|nic)\.in\b)")
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097f]")
_TELUGU_RE = re.compile(r"[\u0c00-\u0c7f]")
_LATIN_RE = re.compile(r"[A-Za-z]")
_CURRENCY_CUE_RE = re.compile(r"(?i)(?:₹|rs\.?|inr|రూ\.?|रु\.?)")


@dataclass(frozen=True)
class ClassifierPrediction:
    predicted_label: DatasetLabel
    confidence: float
    probabilities: dict[DatasetLabel, float]
    top_risk_terms: tuple[str, ...]
    model_name: str = "SchemeMessageClassifier (Hybrid-Feature Naive Bayes)"
    calibration_note: str = _DEFAULT_NB_CALIBRATION_NOTE


def extract_subword_features(text: str, *, max_ngrams: int = 180) -> list[str]:
    """Extract boundary-aware character 3–5-grams and script/structure cues in pure Python."""
    features: list[str] = []

    has_dev = bool(_DEVANAGARI_RE.search(text))
    has_tel = bool(_TELUGU_RE.search(text))
    has_lat = bool(_LATIN_RE.search(text))
    script_count = int(has_dev) + int(has_tel) + int(has_lat)
    if has_dev:
        features.append("__script:devanagari")
    if has_tel:
        features.append("__script:telugu")
    if has_lat:
        features.append("__script:latin")
    if script_count >= 2:
        features.append("__script:mixed")

    if _GOV_URL_RE.search(text):
        features.append("__struct:has_gov_in")
    if _NON_GOV_URL_RE.search(text):
        features.append("__struct:has_non_gov_url")
    if _CURRENCY_CUE_RE.search(text):
        features.append("__struct:has_currency")

    normalized = _AMOUNT_RE.sub(" amt ", text).casefold()
    words = _TOKEN_RE.findall(normalized)
    seen_ngrams: set[str] = set()
    for word in words:
        if _LONG_DIGITS_RE.fullmatch(word) or len(word) < 3:
            continue
        padded = f"<{word[:16]}>"
        for n in (3, 4, 5):
            if len(padded) < n:
                continue
            for i in range(len(padded) - n + 1):
                gram = f"__ch{n}:{padded[i : i + n]}"
                if gram not in seen_ngrams:
                    seen_ngrams.add(gram)
                    features.append(gram)
                    if len(seen_ngrams) >= max_ngrams:
                        return features
    return features


def _softmax_with_temperature(logits: dict[DatasetLabel, float], temperature: float = 1.0) -> dict[DatasetLabel, float]:
    t = max(0.05, temperature)
    scaled = {label: logits[label] / t for label in LABELS}
    max_val = max(scaled.values())
    exps = {label: math.exp(val - max_val) for label, val in scaled.items()}
    total = sum(exps.values()) or 1.0
    return {label: exps[label] / total for label in LABELS}


def compute_calibration_metrics(
    true_labels: Sequence[DatasetLabel],
    prob_dicts: Sequence[dict[DatasetLabel, float]],
    *,
    n_bins: int = 10,
) -> tuple[float, float]:
    """Return (multiclass_brier_score, expected_calibration_error)."""
    if not true_labels or len(true_labels) != len(prob_dicts):
        return 0.0, 0.0

    brier_sum = 0.0
    bins: list[list[tuple[float, float]]] = [[] for _ in range(n_bins)]
    for y_true, probs in zip(true_labels, prob_dicts):
        for label in LABELS:
            p = float(probs.get(label, 0.0))
            target = 1.0 if label == y_true else 0.0
            brier_sum += (p - target) ** 2
        pred_label = max(LABELS, key=lambda lbl: probs.get(lbl, 0.0))
        conf = max(0.0, min(1.0, float(probs.get(pred_label, 0.0))))
        acc = 1.0 if pred_label == y_true else 0.0
        idx = min(n_bins - 1, int(conf * n_bins))
        bins[idx].append((conf, acc))

    n = len(true_labels)
    brier = brier_sum / n
    ece = 0.0
    for bucket in bins:
        if not bucket:
            continue
        avg_conf = sum(c for c, _ in bucket) / len(bucket)
        avg_acc = sum(a for _, a in bucket) / len(bucket)
        ece += (len(bucket) / n) * abs(avg_conf - avg_acc)

    return round(brier, 4), round(ece, 4)


def extract_lexical_tokens(text: str) -> tuple[list[str], list[str]]:
    """Return normalized unigram/bigram classifier tokens and readable candidate terms."""
    normalized = _AMOUNT_RE.sub(lambda m: f" amt_{m.group(1).replace(',', '')} ", text)
    raw_words = _TOKEN_RE.findall(normalized.casefold())

    unigrams: list[str] = []
    readable: list[str] = []
    for word in raw_words:
        if len(word) < 2 and not word.isdigit():
            continue
        if _LONG_DIGITS_RE.fullmatch(word):
            unigrams.append("__long_digits__")
            continue
        unigrams.append(word)
        if word not in _STOPWORDS and not word.startswith("amt_"):
            readable.append(word)

    bigrams = [f"{unigrams[i]} {unigrams[i + 1]}" for i in range(len(unigrams) - 1)]
    readable_bigrams = [
        f"{readable[i]} {readable[i + 1]}"
        for i in range(len(readable) - 1)
        if len(readable[i]) >= 2 and len(readable[i + 1]) >= 2
    ]
    return [*unigrams, *bigrams], [*readable, *readable_bigrams]


def extract_r1_signal_tokens(
    text: str,
    *,
    matched_contexts: Sequence[Any] = (),
    all_contexts: Sequence[Any] = (),
    url_findings: Sequence[Any] | None = None,
    phrase_findings: Sequence[Any] | None = None,
    claim_findings: Sequence[Any] | None = None,
) -> list[str]:
    """Reuse R1 URL, phrase, and claim analyzers to produce explainable structural features."""
    signals: list[str] = []

    if url_findings is None:
        raw_urls = extract_urls(text)
        resolved_urls = analyze_urls(
            raw_urls,
            tuple(matched_contexts),
            list(all_contexts) if all_contexts else list(matched_contexts),
        )
    else:
        resolved_urls = tuple(url_findings)

    if not resolved_urls:
        signals.append("__sig:no_urls")

    for finding in resolved_urls:
        signals.append(f"__sig:url_{finding.status.value.lower()}")
        if finding.is_suspicious:
            signals.append("__sig:url_any_suspicious")

    resolved_phrases = tuple(phrase_findings) if phrase_findings is not None else analyze_phrases(text)
    if not resolved_phrases:
        signals.append("__sig:no_phrases")
    for finding in resolved_phrases:
        signals.append(f"__sig:phrase_{finding.code}")
        if finding.severity == IndicatorSeverity.CRITICAL:
            signals.append("__sig:phrase_critical")
        elif finding.severity == IndicatorSeverity.WARNING:
            signals.append("__sig:phrase_warning")

    if matched_contexts:
        signals.append("__sig:has_matched_scheme")
        for ctx in matched_contexts:
            status = getattr(ctx, "verification_status", None)
            if status:
                signals.append(f"__sig:scheme_status_{str(status).lower()}")
        resolved_claims = (
            tuple(claim_findings)
            if claim_findings is not None
            else analyze_claims(text, tuple(matched_contexts))
        )
        for claim in resolved_claims:
            signals.append(f"__sig:claim_{claim.status.value.lower()}")
            if claim.status == ClaimCheckStatus.CONTRADICTED:
                signals.append("__sig:claim_any_contradicted")

    return signals


class SchemeMessageClassifier:
    """Pure-Python Multinomial Naive Bayes classifier over lexical and R1 structural features."""

    def __init__(self, *, alpha: float = 0.8, use_r1_signals: bool = True) -> None:
        if alpha <= 0:
            raise ValueError("alpha must be positive.")
        self.alpha = alpha
        self.use_r1_signals = use_r1_signals
        self.class_priors: dict[DatasetLabel, float] = {}
        self.token_log_probs: dict[DatasetLabel, dict[str, float]] = {}
        self.unknown_log_prob: dict[DatasetLabel, float] = {}
        self.vocab: set[str] = set()
        self.train_size: int = 0
        self.fitted: bool = False

    def fit(
        self,
        records: Sequence[DatasetRecord],
        *,
        all_contexts: Sequence[Any] = (),
    ) -> SchemeMessageClassifier:
        if not records:
            raise ValueError("Cannot fit SchemeMessageClassifier on an empty record list.")

        by_slug = {getattr(ctx, "slug"): ctx for ctx in all_contexts if getattr(ctx, "slug", None)}
        class_doc_counts: Counter[DatasetLabel] = Counter()
        token_counts: dict[DatasetLabel, Counter[str]] = {label: Counter() for label in LABELS}
        total_tokens: Counter[DatasetLabel] = Counter()
        vocab: set[str] = set()

        for record in records:
            label = record.label
            class_doc_counts[label] += 1
            matched = (
                (by_slug[record.scheme_slug],)
                if record.scheme_slug and record.scheme_slug in by_slug
                else ()
            )
            lex_tokens, _ = extract_lexical_tokens(record.text)
            if self.use_r1_signals:
                sig_tokens = extract_r1_signal_tokens(
                    record.text,
                    matched_contexts=matched,
                    all_contexts=all_contexts,
                )
                features = [*lex_tokens, *sig_tokens]
            else:
                features = lex_tokens
            token_counts[label].update(features)
            total_tokens[label] += len(features)
            vocab.update(features)

        vocab_size = max(1, len(vocab))
        n_docs = len(records)

        self.class_priors = {}
        self.token_log_probs = {}
        self.unknown_log_prob = {}

        for label in LABELS:
            count = class_doc_counts[label]
            self.class_priors[label] = math.log((count + 1.0) / (n_docs + len(LABELS)))
            denom = total_tokens[label] + self.alpha * vocab_size
            self.unknown_log_prob[label] = math.log(self.alpha / denom)
            self.token_log_probs[label] = {
                tok: math.log((token_counts[label][tok] + self.alpha) / denom)
                for tok in vocab
            }

        self.vocab = vocab
        self.train_size = n_docs
        self.fitted = True
        return self

    def predict(
        self,
        text: str,
        *,
        matched_contexts: Sequence[Any] = (),
        all_contexts: Sequence[Any] = (),
        url_findings: Sequence[Any] | None = None,
        phrase_findings: Sequence[Any] | None = None,
        claim_findings: Sequence[Any] | None = None,
        top_k_terms: int = 5,
    ) -> ClassifierPrediction:
        if not self.fitted:
            raise RuntimeError("SchemeMessageClassifier must be fitted before calling predict().")

        lex_tokens, readable_terms = extract_lexical_tokens(text)
        if self.use_r1_signals:
            sig_tokens = extract_r1_signal_tokens(
                text,
                matched_contexts=matched_contexts,
                all_contexts=all_contexts,
                url_findings=url_findings,
                phrase_findings=phrase_findings,
                claim_findings=claim_findings,
            )
            features = [*lex_tokens, *sig_tokens]
        else:
            features = lex_tokens

        log_scores: dict[DatasetLabel, float] = {}
        for label in LABELS:
            score = self.class_priors[label]
            probs = self.token_log_probs[label]
            unk = self.unknown_log_prob[label]
            for feat in features:
                score += probs.get(feat, unk)
            log_scores[label] = score

        max_log = max(log_scores.values())
        exp_scores = {label: math.exp(val - max_log) for label, val in log_scores.items()}
        total_exp = sum(exp_scores.values()) or 1.0
        probabilities: dict[DatasetLabel, float] = {
            label: round(exp_scores[label] / total_exp, 4) for label in LABELS
        }

        predicted_label = max(LABELS, key=lambda lbl: log_scores[lbl])
        confidence = probabilities[predicted_label]

        top_risk_terms: list[str] = []
        if predicted_label in ("LIKELY_FAKE", "MISLEADING") and top_k_terms > 0:
            scored_terms: dict[str, float] = {}
            target_probs = self.token_log_probs[predicted_label]
            target_unk = self.unknown_log_prob[predicted_label]
            gen_probs = self.token_log_probs["LIKELY_GENUINE"]
            gen_unk = self.unknown_log_prob["LIKELY_GENUINE"]

            for term in readable_terms:
                if term not in self.vocab:
                    continue
                delta = target_probs.get(term, target_unk) - gen_probs.get(term, gen_unk)
                if delta > 0.35:
                    best = scored_terms.get(term, 0.0)
                    if delta > best:
                        scored_terms[term] = delta

            ranked = sorted(scored_terms.items(), key=lambda item: (-item[1], -len(item[0]), item[0]))
            for term, _ in ranked:
                if any(term != existing and term in existing for existing in top_risk_terms):
                    continue
                top_risk_terms.append(term)
                if len(top_risk_terms) >= top_k_terms:
                    break

        return ClassifierPrediction(
            predicted_label=predicted_label,
            confidence=confidence,
            probabilities=probabilities,
            top_risk_terms=tuple(top_risk_terms),
            model_name=(
                "SchemeMessageClassifier (Hybrid-Feature Naive Bayes)"
                if self.use_r1_signals
                else "SchemeMessageClassifier (Lexical-Only Naive Bayes)"
            ),
            calibration_note=_DEFAULT_NB_CALIBRATION_NOTE,
        )


def _fit_multiclass_logistic_weights(
    feature_vectors: Sequence[dict[str, float]],
    labels: Sequence[DatasetLabel],
    *,
    l2_reg: float = 0.002,
    learning_rate: float = 0.8,
    epochs: int = 35,
    seed: int = 42,
) -> tuple[dict[DatasetLabel, float], dict[DatasetLabel, dict[str, float]]]:
    """Train deterministic L2-regularized multinomial logistic regression in pure stdlib Python."""
    rng = random.Random(seed)
    n_samples = len(feature_vectors)
    vocab_map: dict[str, int] = {}
    indexed_vecs: list[list[tuple[int, float]]] = []
    for vec in feature_vectors:
        row: list[tuple[int, float]] = []
        for feat, val in vec.items():
            f_idx = vocab_map.get(feat)
            if f_idx is None:
                f_idx = len(vocab_map)
                vocab_map[feat] = f_idx
            row.append((f_idx, val))
        indexed_vecs.append(row)

    n_feats = len(vocab_map)
    label_to_idx = {lbl: i for i, lbl in enumerate(LABELS)}
    y_indices = [label_to_idx[lbl] for lbl in labels]
    b0 = b1 = b2 = 0.0
    w0 = [0.0] * n_feats
    w1 = [0.0] * n_feats
    w2 = [0.0] * n_feats
    exp_fn = math.exp
    indices = list(range(n_samples))

    for epoch in range(epochs):
        lr = learning_rate / (1.0 + 0.06 * epoch)
        lr_reg = lr * l2_reg
        rng.shuffle(indices)
        for idx in indices:
            row = indexed_vecs[idx]
            y_idx = y_indices[idx]
            s0 = b0
            s1 = b1
            s2 = b2
            for f_idx, val in row:
                s0 += w0[f_idx] * val
                s1 += w1[f_idx] * val
                s2 += w2[f_idx] * val
            m = s0 if s0 >= s1 else s1
            if s2 > m:
                m = s2
            e0 = exp_fn(s0 - m)
            e1 = exp_fn(s1 - m)
            e2 = exp_fn(s2 - m)
            inv_sum = 1.0 / ((e0 + e1 + e2) or 1.0)
            g0 = lr * (e0 * inv_sum - (1.0 if y_idx == 0 else 0.0))
            g1 = lr * (e1 * inv_sum - (1.0 if y_idx == 1 else 0.0))
            g2 = lr * (e2 * inv_sum - (1.0 if y_idx == 2 else 0.0))
            b0 -= g0
            b1 -= g1
            b2 -= g2
            decay = 1.0 - lr_reg
            for f_idx, val in row:
                w0[f_idx] = w0[f_idx] * decay - g0 * val
                w1[f_idx] = w1[f_idx] * decay - g1 * val
                w2[f_idx] = w2[f_idx] * decay - g2 * val

    id_to_tok = [None] * n_feats
    for tok, f_idx in vocab_map.items():
        id_to_tok[f_idx] = tok

    bias: dict[DatasetLabel, float] = {LABELS[0]: b0, LABELS[1]: b1, LABELS[2]: b2}
    weights: dict[DatasetLabel, dict[str, float]] = {
        LABELS[0]: {id_to_tok[i]: val for i, val in enumerate(w0) if val != 0.0},  # type: ignore[misc]
        LABELS[1]: {id_to_tok[i]: val for i, val in enumerate(w1) if val != 0.0},  # type: ignore[misc]
        LABELS[2]: {id_to_tok[i]: val for i, val in enumerate(w2) if val != 0.0},  # type: ignore[misc]
    }
    return bias, weights


class SchemeLinearClassifier:
    """Pure-Python TF-IDF + char 3–5-gram + R1 hybrid L2-regularized logistic regression with OOF temperature scaling."""

    def __init__(
        self,
        *,
        l2_reg: float = 0.0002,
        learning_rate: float = 1.5,
        epochs: int = 45,
        seed: int = 42,
        use_r1_signals: bool = True,
        use_subwords: bool = True,
        calibrate_temperature: bool = True,
        min_df: int = 2,
    ) -> None:
        self.l2_reg = l2_reg
        self.learning_rate = learning_rate
        self.epochs = epochs
        self.seed = seed
        self.use_r1_signals = use_r1_signals
        self.use_subwords = use_subwords
        self.calibrate_temperature = calibrate_temperature
        self.min_df = min_df
        self.idf: dict[str, float] = {}
        self.bias: dict[DatasetLabel, float] = {label: 0.0 for label in LABELS}
        self.weights: dict[DatasetLabel, dict[str, float]] = {label: {} for label in LABELS}
        self.temperature: float = 1.0
        self.train_size: int = 0
        self.fitted: bool = False

    def _extract_raw_features(
        self,
        text: str,
        *,
        matched_contexts: Sequence[Any] = (),
        all_contexts: Sequence[Any] = (),
        url_findings: Sequence[Any] | None = None,
        phrase_findings: Sequence[Any] | None = None,
        claim_findings: Sequence[Any] | None = None,
    ) -> tuple[list[str], list[str]]:
        lex_tokens, readable_terms = extract_lexical_tokens(text)
        features = list(lex_tokens)
        if self.use_subwords:
            features.extend(extract_subword_features(text))
        if self.use_r1_signals:
            sig_tokens = extract_r1_signal_tokens(
                text,
                matched_contexts=matched_contexts,
                all_contexts=all_contexts,
                url_findings=url_findings,
                phrase_findings=phrase_findings,
                claim_findings=claim_findings,
            )
            # Slightly emphasize deterministic structural signals without drowning text features.
            for sig in sig_tokens:
                features.append(sig)
                features.append(sig)
        return features, readable_terms

    @staticmethod
    def _vectorize(tokens: Sequence[str], idf: dict[str, float]) -> dict[str, float]:
        counts = Counter(tok for tok in tokens if tok in idf)
        if not counts:
            return {}
        vec: dict[str, float] = {}
        sq_sum = 0.0
        for tok, cnt in counts.items():
            # Sublinear TF * IDF, with modest boost for explicit R1 structural signal tokens.
            tf = 1.0 + math.log(cnt)
            weight = tf * idf[tok] * (1.25 if tok.startswith("__sig:") else 1.0)
            vec[tok] = weight
            sq_sum += weight * weight
        norm = math.sqrt(sq_sum) or 1.0
        return {tok: val / norm for tok, val in vec.items()}

    def _fit_temperature_oof(
        self,
        records: Sequence[DatasetRecord],
        pre_features: Sequence[list[str]],
    ) -> float:
        """Fit scalar temperature strictly on 5-fold OOF predictions inside the training split."""
        if len(records) < 30:
            return 1.0

        rec_to_idx = {rec.id: idx for idx, rec in enumerate(records)}
        folds = stratified_k_fold_splits(records, k=5, seed=self.seed)
        oof_logits: list[dict[DatasetLabel, float]] = []
        oof_labels: list[DatasetLabel] = []

        for fold_train, fold_val in folds:
            tr_idx = [rec_to_idx[r.id] for r in fold_train]
            va_idx = [rec_to_idx[r.id] for r in fold_val]
            df_counter: Counter[str] = Counter()
            for idx in tr_idx:
                df_counter.update(set(pre_features[idx]))
            n_tr = len(tr_idx)
            f_idf = {
                tok: math.log((1.0 + n_tr) / (1.0 + df)) + 1.0
                for tok, df in df_counter.items()
                if df >= self.min_df or tok.startswith("__sig:")
            }
            tr_vecs = [self._vectorize(pre_features[idx], f_idf) for idx in tr_idx]
            tr_labels = [records[idx].label for idx in tr_idx]
            f_bias, f_weights = _fit_multiclass_logistic_weights(
                tr_vecs,
                tr_labels,
                l2_reg=self.l2_reg,
                learning_rate=self.learning_rate,
                epochs=min(25, self.epochs),
                seed=self.seed,
            )
            for idx in va_idx:
                vec = self._vectorize(pre_features[idx], f_idf)
                logits = {
                    lbl: f_bias[lbl] + sum(f_weights[lbl].get(f, 0.0) * v for f, v in vec.items())
                    for lbl in LABELS
                }
                oof_logits.append(logits)
                oof_labels.append(records[idx].label)

        best_temp = 1.0
        best_nll = float("inf")
        for cand in (0.35, 0.5, 0.65, 0.8, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0):
            nll = 0.0
            for logits, y_true in zip(oof_logits, oof_labels):
                probs = _softmax_with_temperature(logits, cand)
                nll -= math.log(max(1e-9, probs[y_true]))
            if nll < best_nll:
                best_nll = nll
                best_temp = cand
        return best_temp

    def fit(
        self,
        records: Sequence[DatasetRecord],
        *,
        all_contexts: Sequence[Any] = (),
        precomputed_signals: Sequence[Sequence[str]] | None = None,
    ) -> SchemeLinearClassifier:
        if not records:
            raise ValueError("Cannot fit SchemeLinearClassifier on an empty record list.")

        by_slug = {getattr(ctx, "slug"): ctx for ctx in all_contexts if getattr(ctx, "slug", None)}
        pre_features: list[list[str]] = []
        for idx, record in enumerate(records):
            if precomputed_signals is not None:
                lex_tokens, _ = extract_lexical_tokens(record.text)
                feats = list(lex_tokens)
                if self.use_subwords:
                    feats.extend(extract_subword_features(record.text))
                if self.use_r1_signals:
                    for sig in precomputed_signals[idx]:
                        feats.append(sig)
                        feats.append(sig)
                pre_features.append(feats)
            else:
                matched = (
                    (by_slug[record.scheme_slug],)
                    if record.scheme_slug and record.scheme_slug in by_slug
                    else ()
                )
                feats, _ = self._extract_raw_features(
                    record.text,
                    matched_contexts=matched,
                    all_contexts=all_contexts,
                )
                pre_features.append(feats)

        if self.calibrate_temperature:
            self.temperature = self._fit_temperature_oof(records, pre_features)
        else:
            self.temperature = 1.0

        df_counter: Counter[str] = Counter()
        for feats in pre_features:
            df_counter.update(set(feats))
        n_docs = len(records)
        self.idf = {
            tok: math.log((1.0 + n_docs) / (1.0 + df)) + 1.0
            for tok, df in df_counter.items()
            if df >= self.min_df or tok.startswith("__sig:")
        }
        vectors = [self._vectorize(feats, self.idf) for feats in pre_features]
        labels = [record.label for record in records]
        self.bias, self.weights = _fit_multiclass_logistic_weights(
            vectors,
            labels,
            l2_reg=self.l2_reg,
            learning_rate=self.learning_rate,
            epochs=self.epochs,
            seed=self.seed,
        )
        self.train_size = n_docs
        self.fitted = True
        return self

    def predict(
        self,
        text: str,
        *,
        matched_contexts: Sequence[Any] = (),
        all_contexts: Sequence[Any] = (),
        url_findings: Sequence[Any] | None = None,
        phrase_findings: Sequence[Any] | None = None,
        claim_findings: Sequence[Any] | None = None,
        precomputed_signals: Sequence[str] | None = None,
        top_k_terms: int = 5,
    ) -> ClassifierPrediction:
        if not self.fitted:
            raise RuntimeError("SchemeLinearClassifier must be fitted before calling predict().")

        if precomputed_signals is not None:
            lex_tokens, readable_terms = extract_lexical_tokens(text)
            raw_features = list(lex_tokens)
            if self.use_subwords:
                raw_features.extend(extract_subword_features(text))
            if self.use_r1_signals:
                for sig in precomputed_signals:
                    raw_features.append(sig)
                    raw_features.append(sig)
        else:
            raw_features, readable_terms = self._extract_raw_features(
                text,
                matched_contexts=matched_contexts,
                all_contexts=all_contexts,
                url_findings=url_findings,
                phrase_findings=phrase_findings,
                claim_findings=claim_findings,
            )

        vec = self._vectorize(raw_features, self.idf)
        logits: dict[DatasetLabel, float] = {
            lbl: self.bias[lbl] + sum(self.weights[lbl].get(feat, 0.0) * val for feat, val in vec.items())
            for lbl in LABELS
        }
        raw_probs = _softmax_with_temperature(logits, self.temperature)
        probabilities: dict[DatasetLabel, float] = {
            lbl: round(raw_probs[lbl], 4) for lbl in LABELS
        }
        predicted_label = max(LABELS, key=lambda lbl: logits[lbl])
        confidence = probabilities[predicted_label]

        top_risk_terms: list[str] = []
        if predicted_label in ("LIKELY_FAKE", "MISLEADING") and top_k_terms > 0:
            target_w = self.weights[predicted_label]
            gen_w = self.weights["LIKELY_GENUINE"]
            scored_terms: dict[str, float] = {}
            for term in readable_terms:
                if term not in self.idf:
                    continue
                delta = target_w.get(term, 0.0) - gen_w.get(term, 0.0)
                if delta > 0.25:
                    if delta > scored_terms.get(term, 0.0):
                        scored_terms[term] = delta
            ranked = sorted(scored_terms.items(), key=lambda item: (-item[1], -len(item[0]), item[0]))
            for term, _ in ranked:
                if any(term != existing and term in existing for existing in top_risk_terms):
                    continue
                top_risk_terms.append(term)
                if len(top_risk_terms) >= top_k_terms:
                    break

        return ClassifierPrediction(
            predicted_label=predicted_label,
            confidence=confidence,
            probabilities=probabilities,
            top_risk_terms=tuple(top_risk_terms),
            model_name="SchemeLinearClassifier (TF-IDF + Char 3-5g + R1 Logistic)",
            calibration_note=_LINEAR_CALIBRATION_NOTE_TEMPLATE.format(temp=self.temperature),
        )


@lru_cache(maxsize=1)
def get_default_classifier() -> SchemeLinearClassifier:
    """Return a cached improved linear classifier trained strictly on the stratified 80% split (seed=42)."""
    dataset = load_labeled_dataset()
    train_records, _ = stratified_train_test_split(dataset.records, test_ratio=0.2, seed=42)
    return SchemeLinearClassifier().fit(train_records)


_CONTEXT_CLASSIFIER_CACHE: dict[tuple[tuple[str, str, str | None], ...], SchemeLinearClassifier] = {}


def get_classifier_for_contexts(all_contexts: Sequence[Any]) -> SchemeLinearClassifier:
    """Return a cached improved linear classifier trained on the 80% split aligned with DB scheme contexts."""
    if not all_contexts:
        return get_default_classifier()

    cache_key = tuple(
        sorted(
            (
                str(getattr(ctx, "slug", "")),
                str(getattr(ctx, "verification_status", "")),
                getattr(ctx, "official_url", None),
            )
            for ctx in all_contexts
        )
    )
    cached = _CONTEXT_CLASSIFIER_CACHE.get(cache_key)
    if cached is not None:
        return cached

    dataset = load_labeled_dataset()
    train_records, _ = stratified_train_test_split(dataset.records, test_ratio=0.2, seed=42)
    clf = SchemeLinearClassifier().fit(train_records, all_contexts=all_contexts)
    if len(_CONTEXT_CLASSIFIER_CACHE) >= 8:
        _CONTEXT_CLASSIFIER_CACHE.clear()
    _CONTEXT_CLASSIFIER_CACHE[cache_key] = clf
    return clf
