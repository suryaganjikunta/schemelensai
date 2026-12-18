# SchemeProof AI — R2 Fake Detection & Accuracy Evaluation Report

## 1. Dataset Overview & Provenance Disclosure

- **Dataset Version**: `1.0.0`
- **Total Unique Labeled Messages**: 240
- **Split Strategy**: Stratified 80/20 train/test split (`seed=42`)
- **Train Split Size**: 192 messages
- **Held-Out Test Split Size**: 48 messages (strictly unseen during training)

> **Honesty & Provenance Note:** Only `VERIFIED_OFFICIAL_EXCERPT` records are adapted directly from official government scheme sources seeded in SchemeProof AI (`pm_kisan.json`, `ap_post_matric_scholarship.json`). All `SYNTHETIC_ADVERSARIAL` records are synthetic test constructions modeling scam/misleading/civic patterns. Real-world field precision and recall cannot be claimed solely from synthetic test splits.

### Distribution Breakdown

- **Labels**: `LIKELY_FAKE`=80, `LIKELY_GENUINE`=80, `MISLEADING`=80
- **Provenance**: `SYNTHETIC_ADVERSARIAL`=212, `VERIFIED_OFFICIAL_EXCERPT`=28
- **Languages**: `en`=181, `te`=59

## 2. Methodology

1. **R1 Deterministic Baseline**: Evaluates extracted URLs (`analyze_urls`), EN/TE scam/urgency phrase rules (`analyze_phrases`), and SQLAlchemy verified claim checks (`analyze_claims`).
2. **R2 Naive Bayes Risk Classifier (`SchemeMessageClassifier`)**: Pure-Python Multinomial Naive Bayes trained strictly on the 80% training split using case-folded EN/TE unigrams/bigrams and R1 structural signal tokens (`__sig:*`).
3. **R2 Hybrid Pipeline (`verify_forwarded_message`)**: Preserves R1 deterministic precedence (classifier can never mark an unverified message `LIKELY_GENUINE`), surfaces explainable `highlighted_terms` on fake/misleading results, and exposes `classifier_assessment` transparency metrics.

## 3. Held-Out Test Evaluation Results (n = 48)

### R1 Deterministic Rules Only

- **Evaluated samples**: 48 (Correct: 45)
- **Accuracy**: 0.9375
- **Macro Precision**: 1.0000
- **Macro Recall**: 0.9375
- **Macro F1**: 0.9655
- **Average Latency**: 0.791 ms / message

| Class | Support | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `LIKELY_GENUINE` | 16 | 16 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 |
| `MISLEADING` | 16 | 13 | 0 | 3 | 1.0000 | 0.8125 | 0.8966 |
| `LIKELY_FAKE` | 16 | 16 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 |

**Confusion Matrix (rows = true label, cols = predicted label):**

| True \ Pred | `LIKELY_GENUINE` | `MISLEADING` | `LIKELY_FAKE` | `UNKNOWN_NEEDS_REVIEW` |
| --- | ---: | ---: | ---: | ---: |
| `LIKELY_GENUINE` | 16 | 0 | 0 | 0 |
| `MISLEADING` | 0 | 13 | 0 | 3 |
| `LIKELY_FAKE` | 0 | 0 | 16 | 0 |

**Sample Misclassifications / Abstentions:**

- `MIS-027` (en, SYNTHETIC_ADVERSARIAL): true=`MISLEADING`, pred=`UNKNOWN_NEEDS_REVIEW` — "Urgent student alert: AP Jnanabhumi biometric window shuts permanently tonight; verify immediately."
- `MIS-059` (en, SYNTHETIC_ADVERSARIAL): true=`MISLEADING`, pred=`UNKNOWN_NEEDS_REVIEW` — "Students studying in out-of-state private coaching centres are covered under AP Post-Matric Scholarship without conditions."
- `MIS-066` (en, SYNTHETIC_ADVERSARIAL): true=`MISLEADING`, pred=`UNKNOWN_NEEDS_REVIEW` — "Farmers whose PM-KISAN installment paused can bypass Aadhaar e-KYC by sharing a plain paper declaration."

### R2 Naive Bayes Classifier (80%-trained)

- **Evaluated samples**: 48 (Correct: 46)
- **Accuracy**: 0.9583
- **Macro Precision**: 0.9596
- **Macro Recall**: 0.9583
- **Macro F1**: 0.9583
- **Average Latency**: 0.967 ms / message

| Class | Support | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `LIKELY_GENUINE` | 16 | 16 | 1 | 0 | 0.9412 | 1.0000 | 0.9697 |
| `MISLEADING` | 16 | 15 | 1 | 1 | 0.9375 | 0.9375 | 0.9375 |
| `LIKELY_FAKE` | 16 | 15 | 0 | 1 | 1.0000 | 0.9375 | 0.9677 |

**Confusion Matrix (rows = true label, cols = predicted label):**

| True \ Pred | `LIKELY_GENUINE` | `MISLEADING` | `LIKELY_FAKE` |
| --- | ---: | ---: | ---: |
| `LIKELY_GENUINE` | 16 | 0 | 0 |
| `MISLEADING` | 1 | 15 | 0 |
| `LIKELY_FAKE` | 0 | 1 | 15 |

**Sample Misclassifications / Abstentions:**

- `FAK-064` (en, SYNTHETIC_ADVERSARIAL): true=`LIKELY_FAKE`, pred=`MISLEADING` — "Special PM-KISAN election gift ₹12,000! Claim at https://kisan-gift-2026.buzz/apply now."
- `MIS-050` (en, SYNTHETIC_ADVERSARIAL): true=`MISLEADING`, pred=`LIKELY_GENUINE` — "AP scholarship students must re-submit marks memos on https://collegehelperportal.org/ap-scholarship"

### R2 Hybrid Verifier (R1 + Naive Bayes)

- **Evaluated samples**: 48 (Correct: 45)
- **Accuracy**: 0.9375
- **Macro Precision**: 1.0000
- **Macro Recall**: 0.9375
- **Macro F1**: 0.9655
- **Average Latency**: 22.239 ms / message

| Class | Support | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `LIKELY_GENUINE` | 16 | 16 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 |
| `MISLEADING` | 16 | 13 | 0 | 3 | 1.0000 | 0.8125 | 0.8966 |
| `LIKELY_FAKE` | 16 | 16 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 |

**Confusion Matrix (rows = true label, cols = predicted label):**

| True \ Pred | `LIKELY_GENUINE` | `MISLEADING` | `LIKELY_FAKE` | `UNKNOWN_NEEDS_REVIEW` |
| --- | ---: | ---: | ---: | ---: |
| `LIKELY_GENUINE` | 16 | 0 | 0 | 0 |
| `MISLEADING` | 0 | 13 | 0 | 3 |
| `LIKELY_FAKE` | 0 | 0 | 16 | 0 |

**Sample Misclassifications / Abstentions:**

- `MIS-027` (en, SYNTHETIC_ADVERSARIAL): true=`MISLEADING`, pred=`UNKNOWN_NEEDS_REVIEW` — "Urgent student alert: AP Jnanabhumi biometric window shuts permanently tonight; verify immediately."
- `MIS-059` (en, SYNTHETIC_ADVERSARIAL): true=`MISLEADING`, pred=`UNKNOWN_NEEDS_REVIEW` — "Students studying in out-of-state private coaching centres are covered under AP Post-Matric Scholarship without conditions."
- `MIS-066` (en, SYNTHETIC_ADVERSARIAL): true=`MISLEADING`, pred=`UNKNOWN_NEEDS_REVIEW` — "Farmers whose PM-KISAN installment paused can bypass Aadhaar e-KYC by sharing a plain paper declaration."

## 4. Known Limitations

- **Synthetic Test Coverage**: Most misleading/fake records are synthetic adversarial examples; real-world WhatsApp/Telegram fraud tactics evolve continuously.
- **Seeded Scheme Scope**: DB claim verification currently covers active seeded schemes (`pm-kisan`, `ap-post-matric-scholarship-rtf-mtf`); unlisted schemes conservatively yield `UNKNOWN_NEEDS_REVIEW` unless clear scam signals are present.
- **Telugu Script Variations**: Mixed Tanglish / Romanized Telugu transliterations outside current lexical patterns may reduce recall.
