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

ProvenanceType = Literal["VERIFIED_OFFICIAL_EXCERPT", "SYNTHETIC_ADVERSARIAL"]
DatasetLabel = Literal["LIKELY_GENUINE", "MISLEADING", "LIKELY_FAKE"]

_WHITESPACE_RE = re.compile(r"\s+")
DEFAULT_DATASET_PATH = Path(__file__).resolve().parent / "data" / "labeled_messages.json"


def _normalize_text_for_uniqueness(text: str) -> str:
    return _WHITESPACE_RE.sub(" ", text).strip().casefold()


class DatasetRecord(BaseModel):
    """Single labeled government-scheme message with provenance and criteria."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(..., min_length=3, max_length=64)
    text: str = Field(..., min_length=12, max_length=4000)
    label: DatasetLabel
    provenance: ProvenanceType
    source_reference: str = Field(..., min_length=5, max_length=500)
    labeling_criteria: str = Field(..., min_length=10, max_length=1000)
    language: Literal["en", "te"] = "en"
    channel: MessageChannel = MessageChannel.WHATSAPP
    scheme_slug: str | None = Field(default=None, max_length=100)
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


def load_labeled_dataset(path: Path | None = None) -> LabeledDataset:
    """Load and strictly validate the labeled R2 verification dataset."""
    dataset_path = path or DEFAULT_DATASET_PATH
    with dataset_path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    return LabeledDataset.model_validate(payload)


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
