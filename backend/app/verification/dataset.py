"""Curated labeled dataset loader and deterministic stratified splitter for R2."""

from __future__ import annotations

import json
import math
import random
import re
from collections import defaultdict
from pathlib import Path
from typing import Literal, Sequence

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.verification.enums import MessageChannel

ProvenanceType = Literal["VERIFIED_OFFICIAL_EXCERPT", "MANUALLY_AUTHORED", "SYNTHETIC_ADVERSARIAL"]
DatasetLabel = Literal["LIKELY_GENUINE", "MISLEADING", "LIKELY_FAKE"]
DatasetLanguage = Literal["en", "te", "hi", "te-en", "hi-en"]

_WHITESPACE_RE = re.compile(r"\s+")
_TEMPLATE_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
_TEMPLATE_NUM_RE = re.compile(r"\d[\d,\.]*")
_TOKEN_EXTRACT_RE = re.compile(r"[a-z0-9\u0900-\u097f\u0c00-\u0c7f]+")
DEFAULT_DATASET_PATH = Path(__file__).resolve().parent / "data" / "labeled_messages.json"
DEFAULT_V3_DATASET_PATH = Path(__file__).resolve().parent / "data" / "labeled_messages_v3.json"
DEFAULT_V3_INDEPENDENT_TEST_PATH = Path(__file__).resolve().parent / "data" / "independent_test_v3.json"


def _normalize_text_for_uniqueness(text: str) -> str:
    return _WHITESPACE_RE.sub(" ", text).strip().casefold()


def _mask_template_text(text: str) -> str:
    """Normalize URLs and numeric/currency tokens to detect template reuse across splits."""
    masked = _TEMPLATE_URL_RE.sub("<URL>", text.casefold())
    masked = _TEMPLATE_NUM_RE.sub("<NUM>", masked)
    return _WHITESPACE_RE.sub(" ", masked).strip()


class DatasetRecord(BaseModel):
    """Single labeled government-scheme message with provenance and criteria."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(..., min_length=3, max_length=64)
    text: str = Field(..., min_length=12, max_length=4000)
    label: DatasetLabel
    provenance: ProvenanceType
    source_reference: str = Field(..., min_length=5, max_length=500)
    labeling_criteria: str = Field(..., min_length=10, max_length=1000)
    language: DatasetLanguage = "en"
    channel: MessageChannel = MessageChannel.WHATSAPP
    scheme_slug: str | None = Field(default=None, max_length=100)
    category: str = Field(default="general", min_length=2, max_length=64)
    campaign_group: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("id", "text", "source_reference", "labeling_criteria")
    @classmethod
    def _strip_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank or whitespace only.")
        return cleaned

    @model_validator(mode="after")
    def _validate_provenance_integrity(self) -> DatasetRecord:
        ref_lower = self.source_reference.casefold()
        if self.provenance == "VERIFIED_OFFICIAL_EXCERPT":
            if "synthetic" in ref_lower:
                raise ValueError(
                    f"Record {self.id}: VERIFIED_OFFICIAL_EXCERPT cannot cite a synthetic source_reference."
                )
            if not (
                "http://" in ref_lower
                or "https://" in ref_lower
                or "official" in ref_lower
                or "seed_data" in ref_lower
            ):
                raise ValueError(
                    f"Record {self.id}: VERIFIED_OFFICIAL_EXCERPT must reference an official URL or official seed record."
                )
        elif self.provenance == "MANUALLY_AUTHORED":
            if "synthetic" in ref_lower:
                raise ValueError(
                    f"Record {self.id}: MANUALLY_AUTHORED cannot claim synthetic provenance."
                )
            if "manual" not in ref_lower and "authored" not in ref_lower:
                raise ValueError(
                    f"Record {self.id}: MANUALLY_AUTHORED must explicitly state manual/authored provenance."
                )
        elif self.provenance == "SYNTHETIC_ADVERSARIAL":
            if "synthetic" not in ref_lower and "adversarial" not in ref_lower:
                raise ValueError(
                    f"Record {self.id}: SYNTHETIC_ADVERSARIAL must explicitly state its synthetic provenance."
                )
        return self


class LabeledDataset(BaseModel):
    """Collection of labeled messages with strict uniqueness guarantees."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    version: str = Field(..., min_length=1, max_length=32)
    description: str = Field(..., min_length=10, max_length=1000)
    records: list[DatasetRecord] = Field(..., min_length=1)

    @model_validator(mode="after")
    def _validate_uniqueness(self) -> LabeledDataset:
        seen_ids: set[str] = set()
        seen_texts: set[str] = set()
        for record in self.records:
            if record.id in seen_ids:
                raise ValueError(f"Duplicate dataset record id: {record.id}")
            seen_ids.add(record.id)

            norm_text = _normalize_text_for_uniqueness(record.text)
            if norm_text in seen_texts:
                raise ValueError(f"Duplicate message text detected at record id: {record.id}")
            seen_texts.add(norm_text)
        return self

    def label_counts(self) -> dict[str, int]:
        counts: dict[str, int] = defaultdict(int)
        for record in self.records:
            counts[record.label] += 1
        return dict(sorted(counts.items()))

    def provenance_counts(self) -> dict[str, int]:
        counts: dict[str, int] = defaultdict(int)
        for record in self.records:
            counts[record.provenance] += 1
        return dict(sorted(counts.items()))

    def language_label_counts(self) -> dict[str, dict[str, int]]:
        matrix: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for record in self.records:
            matrix[record.language][record.label] += 1
        return {
            lang: dict(sorted(label_map.items()))
            for lang, label_map in sorted(matrix.items())
        }

    def scheme_label_counts(self) -> dict[str, dict[str, int]]:
        matrix: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for record in self.records:
            key = record.scheme_slug or "(unscoped)"
            matrix[key][record.label] += 1
        return {
            slug: dict(sorted(label_map.items()))
            for slug, label_map in sorted(matrix.items())
        }

    def category_counts(self) -> dict[str, int]:
        counts: dict[str, int] = defaultdict(int)
        for record in self.records:
            counts[record.category] += 1
        return dict(sorted(counts.items()))

    def group_counts(self) -> dict[str, int]:
        counts: dict[str, int] = defaultdict(int)
        for record in self.records:
            counts[resolve_split_group(record)] += 1
        return dict(sorted(counts.items()))


def _extract_jaccard_tokens(text: str) -> frozenset[str]:
    norm = _normalize_text_for_uniqueness(text)
    return frozenset(tok for tok in _TOKEN_EXTRACT_RE.findall(norm) if len(tok) >= 2)


def resolve_split_group(record: DatasetRecord) -> str:
    """Return atomic campaign/template group key so related variants never span train/test."""
    if record.campaign_group and record.campaign_group.strip():
        return record.campaign_group.strip()
    return f"{record.label}|{_mask_template_text(record.text)}"


def find_near_duplicates(
    records: Sequence[DatasetRecord],
    *,
    threshold: float = 0.92,
) -> list[tuple[str, str, float]]:
    """Return pairs of record IDs whose token Jaccard similarity meets or exceeds `threshold`."""
    if not (0.0 < threshold <= 1.0):
        raise ValueError("threshold must be in (0.0, 1.0].")
    token_sets = [(rec.id, _extract_jaccard_tokens(rec.text)) for rec in records]
    inv_index: dict[str, list[int]] = defaultdict(list)
    for idx, (_, toks) in enumerate(token_sets):
        for tok in toks:
            inv_index[tok].append(idx)

    seen_pairs: set[tuple[int, int]] = set()
    matches: list[tuple[str, str, float]] = []
    for i, (id_a, tok_a) in enumerate(token_sets):
        if not tok_a:
            continue
        candidate_inter: dict[int, int] = defaultdict(int)
        for tok in tok_a:
            for j in inv_index[tok]:
                if j > i:
                    candidate_inter[j] += 1
        for j, inter in candidate_inter.items():
            pair_key = (i, j)
            if pair_key in seen_pairs:
                continue
            seen_pairs.add(pair_key)
            id_b, tok_b = token_sets[j]
            sim = inter / (len(tok_a) + len(tok_b) - inter)
            if sim >= threshold:
                matches.append((id_a, id_b, round(sim, 4)))
    matches.sort()
    return matches


def find_cross_split_near_duplicates(
    train_records: Sequence[DatasetRecord],
    test_records: Sequence[DatasetRecord],
    *,
    threshold: float = 0.80,
) -> list[tuple[str, str, float]]:
    """Return (train_id, test_id, jaccard) pairs meeting or exceeding `threshold` across splits."""
    if not (0.0 < threshold <= 1.0):
        raise ValueError("threshold must be in (0.0, 1.0].")
    train_sets = [(rec.id, _extract_jaccard_tokens(rec.text)) for rec in train_records]
    test_sets = [(rec.id, _extract_jaccard_tokens(rec.text)) for rec in test_records]
    inv_index: dict[str, list[int]] = defaultdict(list)
    for idx, (_, toks) in enumerate(train_sets):
        for tok in toks:
            inv_index[tok].append(idx)

    matches: list[tuple[str, str, float]] = []
    for te_id, te_tok in test_sets:
        if not te_tok:
            continue
        candidate_inter: dict[int, int] = defaultdict(int)
        for tok in te_tok:
            for tr_idx in inv_index.get(tok, ()):
                candidate_inter[tr_idx] += 1
        for tr_idx, inter in candidate_inter.items():
            tr_id, tr_tok = train_sets[tr_idx]
            sim = inter / (len(tr_tok) + len(te_tok) - inter)
            if sim >= threshold:
                matches.append((tr_id, te_id, round(sim, 4)))
    matches.sort()
    return matches


def find_cross_split_group_overlaps(
    split_a: Sequence[DatasetRecord],
    split_b: Sequence[DatasetRecord],
) -> list[str]:
    """Return sorted campaign/template group keys present in both splits."""
    groups_a = {resolve_split_group(rec) for rec in split_a}
    groups_b = {resolve_split_group(rec) for rec in split_b}
    return sorted(groups_a & groups_b)


def find_template_overlaps(
    train_records: Sequence[DatasetRecord],
    test_records: Sequence[DatasetRecord],
) -> list[tuple[str, str, str]]:
    """Return (train_id, test_id, masked_template) pairs sharing an exact URL/number-masked template."""
    train_by_template: dict[str, str] = {}
    for rec in train_records:
        train_by_template.setdefault(_mask_template_text(rec.text), rec.id)
    overlaps: list[tuple[str, str, str]] = []
    for rec in test_records:
        masked = _mask_template_text(rec.text)
        tr_id = train_by_template.get(masked)
        if tr_id is not None:
            overlaps.append((tr_id, rec.id, masked))
    return overlaps


def load_labeled_dataset(path: Path | None = None) -> LabeledDataset:
    """Load and strictly validate the labeled R2 verification dataset."""
    dataset_path = path or DEFAULT_DATASET_PATH
    with dataset_path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    return LabeledDataset.model_validate(payload)


def load_v3_dataset(path: Path | None = None) -> LabeledDataset:
    """Load and strictly validate the expanded v3.0.0 benchmark dataset."""
    return load_labeled_dataset(path or DEFAULT_V3_DATASET_PATH)


def load_v3_independent_test_dataset(path: Path | None = None) -> LabeledDataset:
    """Load and strictly validate the untouched v3.0.0 independent test set."""
    return load_labeled_dataset(path or DEFAULT_V3_INDEPENDENT_TEST_PATH)


def stratified_train_test_split(
    records: Sequence[DatasetRecord],
    *,
    test_ratio: float = 0.2,
    seed: int = 42,
) -> tuple[list[DatasetRecord], list[DatasetRecord]]:
    """Deterministically split records into stratified train and held-out test lists."""
    if not (0.0 < test_ratio < 1.0):
        raise ValueError("test_ratio must be strictly between 0.0 and 1.0.")

    buckets: dict[DatasetLabel, list[DatasetRecord]] = defaultdict(list)
    for record in records:
        buckets[record.label].append(record)

    rng = random.Random(seed)
    train_records: list[DatasetRecord] = []
    test_records: list[DatasetRecord] = []

    for label in sorted(buckets.keys()):
        group = list(buckets[label])
        group.sort(key=lambda item: item.id)
        rng.shuffle(group)

        if len(group) < 2:
            raise ValueError(f"Label '{label}' has fewer than 2 records; cannot split.")

        test_count = max(1, min(len(group) - 1, int(round(len(group) * test_ratio))))
        # Ensure exact proportional split when divisible (e.g., 80 * 0.2 == 16)
        exact = len(group) * test_ratio
        if math.isclose(exact, round(exact), abs_tol=1e-9):
            test_count = int(round(exact))

        test_records.extend(group[:test_count])
        train_records.extend(group[test_count:])

    train_records.sort(key=lambda item: item.id)
    test_records.sort(key=lambda item: item.id)
    return train_records, test_records


def stratified_k_fold_splits(
    records: Sequence[DatasetRecord],
    *,
    k: int = 5,
    seed: int = 42,
) -> list[tuple[list[DatasetRecord], list[DatasetRecord]]]:
    """Deterministically partition records into k stratified (train, val) fold pairs."""
    if k < 2:
        raise ValueError("k must be at least 2 for cross-validation.")

    buckets: dict[DatasetLabel, list[DatasetRecord]] = defaultdict(list)
    for record in records:
        buckets[record.label].append(record)

    rng = random.Random(seed)
    folds: list[list[DatasetRecord]] = [[] for _ in range(k)]

    for label in sorted(buckets.keys()):
        group = list(buckets[label])
        group.sort(key=lambda item: item.id)
        if len(group) < k:
            raise ValueError(f"Label '{label}' has fewer than {k} records; cannot build {k} folds.")
        rng.shuffle(group)
        for idx, record in enumerate(group):
            folds[idx % k].append(record)

    splits: list[tuple[list[DatasetRecord], list[DatasetRecord]]] = []
    for val_idx in range(k):
        val_fold = sorted(folds[val_idx], key=lambda item: item.id)
        train_fold = sorted(
            [rec for i, fold in enumerate(folds) if i != val_idx for rec in fold],
            key=lambda item: item.id,
        )
        splits.append((train_fold, val_fold))
    return splits


def group_stratified_train_val_test_split(
    records: Sequence[DatasetRecord],
    *,
    val_ratio: float = 0.15,
    test_ratio: float = 0.15,
    seed: int = 42,
) -> tuple[list[DatasetRecord], list[DatasetRecord], list[DatasetRecord]]:
    """Split atomically by campaign/template group so related messages never span splits."""
    if not (0.0 < val_ratio < 1.0 and 0.0 < test_ratio < 1.0 and val_ratio + test_ratio < 1.0):
        raise ValueError("val_ratio and test_ratio must be in (0, 1) and sum to < 1.")

    label_groups: dict[DatasetLabel, dict[str, list[DatasetRecord]]] = defaultdict(lambda: defaultdict(list))
    group_owner: dict[str, DatasetLabel] = {}
    for record in records:
        grp = resolve_split_group(record)
        if grp in group_owner and group_owner[grp] != record.label:
            # Keep multi-label group atomic under its primary key without splitting.
            primary_lbl = group_owner[grp]
        else:
            group_owner[grp] = record.label
            primary_lbl = record.label
        label_groups[primary_lbl][grp].append(record)

    rng = random.Random(seed)
    train_records: list[DatasetRecord] = []
    val_records: list[DatasetRecord] = []
    test_records: list[DatasetRecord] = []

    for label in sorted(label_groups.keys()):
        groups_dict = label_groups[label]
        group_keys = sorted(groups_dict.keys())
        if len(group_keys) < 3:
            raise ValueError(f"Label '{label}' has fewer than 3 groups; cannot make train/val/test split.")
        rng.shuffle(group_keys)
        total_lbl = sum(len(groups_dict[g]) for g in group_keys)
        target_test = max(1, int(round(total_lbl * test_ratio)))
        target_val = max(1, int(round(total_lbl * val_ratio)))

        lbl_test: list[DatasetRecord] = []
        lbl_val: list[DatasetRecord] = []
        lbl_train: list[DatasetRecord] = []

        # Reserve at least 1 group for train; greedily pack test then val closest to targets.
        for idx, gkey in enumerate(group_keys):
            items = sorted(groups_dict[gkey], key=lambda item: item.id)
            remaining = len(group_keys) - idx - 1
            if not lbl_test or (len(lbl_test) + len(items) <= target_test + 2 and len(lbl_test) < target_test and remaining >= 2):
                lbl_test.extend(items)
            elif not lbl_val or (len(lbl_val) + len(items) <= target_val + 2 and len(lbl_val) < target_val and remaining >= 1):
                lbl_val.extend(items)
            else:
                lbl_train.extend(items)

        test_records.extend(lbl_test)
        val_records.extend(lbl_val)
        train_records.extend(lbl_train)

    train_records.sort(key=lambda item: item.id)
    val_records.sort(key=lambda item: item.id)
    test_records.sort(key=lambda item: item.id)
    return train_records, val_records, test_records


def group_stratified_k_fold_splits(
    records: Sequence[DatasetRecord],
    *,
    k: int = 5,
    seed: int = 42,
) -> list[tuple[list[DatasetRecord], list[DatasetRecord]]]:
    """Partition records into k stratified folds keeping every campaign/template group intact."""
    if k < 2:
        raise ValueError("k must be at least 2 for group cross-validation.")

    label_groups: dict[DatasetLabel, dict[str, list[DatasetRecord]]] = defaultdict(lambda: defaultdict(list))
    group_owner: dict[str, DatasetLabel] = {}
    for record in records:
        grp = resolve_split_group(record)
        primary_lbl = group_owner.setdefault(grp, record.label)
        label_groups[primary_lbl][grp].append(record)

    rng = random.Random(seed)
    folds: list[list[DatasetRecord]] = [[] for _ in range(k)]

    for label in sorted(label_groups.keys()):
        groups_dict = label_groups[label]
        group_keys = sorted(groups_dict.keys())
        if len(group_keys) < k:
            raise ValueError(f"Label '{label}' has fewer than {k} groups; cannot build {k} folds.")
        rng.shuffle(group_keys)
        # Sort by size descending after deterministic shuffle for balanced fold sizes.
        group_keys.sort(key=lambda gk: len(groups_dict[gk]), reverse=True)
        fold_counts = [0] * k
        for gkey in group_keys:
            target_fold = min(range(k), key=lambda f_idx: (fold_counts[f_idx], f_idx))
            items = sorted(groups_dict[gkey], key=lambda item: item.id)
            folds[target_fold].extend(items)
            fold_counts[target_fold] += len(items)

    splits: list[tuple[list[DatasetRecord], list[DatasetRecord]]] = []
    for val_idx in range(k):
        val_fold = sorted(folds[val_idx], key=lambda item: item.id)
        train_fold = sorted(
            [rec for i, fold in enumerate(folds) if i != val_idx for rec in fold],
            key=lambda item: item.id,
        )
        splits.append((train_fold, val_fold))
    return splits
