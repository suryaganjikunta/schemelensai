"""Lightweight offline Multinomial Naive Bayes classifier reusing R1 verification signals."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Sequence

from app.verification.claim_analyzer import analyze_claims
from app.verification.dataset import DatasetLabel, DatasetRecord, load_labeled_dataset, stratified_train_test_split
from app.verification.enums import ClaimCheckStatus, IndicatorSeverity
from app.verification.phrase_analyzer import analyze_phrases
from app.verification.url_analyzer import analyze_urls, extract_urls

LABELS: tuple[DatasetLabel, ...] = ("LIKELY_GENUINE", "MISLEADING", "LIKELY_FAKE")

_AMOUNT_RE = re.compile(r"(?:₹|rs\.?|inr)\s*([\d,]+(?:\.\d+)?)", re.IGNORECASE)
_TOKEN_RE = re.compile(r"[A-Za-z0-9\u0c00-\u0c7f]+(?:-[A-Za-z0-9\u0c00-\u0c7f]+)*")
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
    }
)


@dataclass(frozen=True)
class ClassifierPrediction:
    predicted_label: DatasetLabel
    confidence: float
    probabilities: dict[DatasetLabel, float]
    top_risk_terms: tuple[str, ...]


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

    def __init__(self, *, alpha: float = 0.8) -> None:
        if alpha <= 0:
            raise ValueError("alpha must be positive.")
        self.alpha = alpha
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
            sig_tokens = extract_r1_signal_tokens(
                record.text,
                matched_contexts=matched,
                all_contexts=all_contexts,
            )
            features = [*lex_tokens, *sig_tokens]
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
        sig_tokens = extract_r1_signal_tokens(
            text,
            matched_contexts=matched_contexts,
            all_contexts=all_contexts,
            url_findings=url_findings,
            phrase_findings=phrase_findings,
            claim_findings=claim_findings,
        )
        features = [*lex_tokens, *sig_tokens]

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
        )


@lru_cache(maxsize=1)
def get_default_classifier() -> SchemeMessageClassifier:
    """Return a cached classifier trained strictly on the stratified 80% split (seed=42)."""
    dataset = load_labeled_dataset()
    train_records, _ = stratified_train_test_split(dataset.records, test_ratio=0.2, seed=42)
    return SchemeMessageClassifier(alpha=0.8).fit(train_records)


_CONTEXT_CLASSIFIER_CACHE: dict[tuple[tuple[str, str, str | None], ...], SchemeMessageClassifier] = {}


def get_classifier_for_contexts(all_contexts: Sequence[Any]) -> SchemeMessageClassifier:
    """Return a cached classifier trained on the 80% split aligned with DB scheme contexts."""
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
    clf = SchemeMessageClassifier(alpha=0.8).fit(train_records, all_contexts=all_contexts)
    if len(_CONTEXT_CLASSIFIER_CACHE) >= 8:
        _CONTEXT_CLASSIFIER_CACHE.clear()
    _CONTEXT_CLASSIFIER_CACHE[cache_key] = clf
    return clf
