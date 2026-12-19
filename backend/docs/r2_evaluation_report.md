# SchemeProof AI — R2 Fake Detection & Accuracy Evaluation Report

## 1. Dataset Overview & Provenance Disclosure

- **Evaluated At (UTC)**: `2026-12-19T10:37:06+00:00`
- **Dataset Version**: `2.0.0`
- **Total Unique Labeled Messages**: 420
- **Split Strategy**: Stratified 80/20 train/test split (`seed=42`)
- **Train Split Size**: 336 messages (`LIKELY_FAKE`=112, `LIKELY_GENUINE`=112, `MISLEADING`=112)
- **Held-Out Test Split Size**: 84 messages (strictly unseen during training; `LIKELY_FAKE`=28, `LIKELY_GENUINE`=28, `MISLEADING`=28)

> **Honesty & Provenance Note:** Only VERIFIED_OFFICIAL_EXCERPT records are adapted directly from official government scheme sources seeded in SchemeProof AI. MANUALLY_AUTHORED records are manually written citizen advisories/reminders citing official portals. All SYNTHETIC_ADVERSARIAL records are constructed test cases modeling scam, misleading, OCR-noise, zero-width, and code-mixed patterns. Real-world field precision and recall cannot be claimed solely from synthetic or manually authored evaluation splits.

### Distribution Breakdown

- **Seeded Schemes Covered**: 21 / 21
- **Labels**: `LIKELY_FAKE`=140, `LIKELY_GENUINE`=140, `MISLEADING`=140
- **Provenance**: `MANUALLY_AUTHORED`=20, `SYNTHETIC_ADVERSARIAL`=332, `VERIFIED_OFFICIAL_EXCERPT`=68
- **Languages**: `en`=284, `hi`=44, `te`=92
- **Near-Duplicate Pairs (token Jaccard >= 0.92)**: 0
- **Cross-Split Near-Duplicate Pairs (>= 0.80)**: 0
- **Cross-Split Template Overlaps (URL/number-masked)**: 0

#### Language × Label Balance

| Language | `LIKELY_GENUINE` | `MISLEADING` | `LIKELY_FAKE` |
| --- | ---: | ---: | ---: |
| `en` | 90 | 98 | 96 |
| `hi` | 18 | 13 | 13 |
| `te` | 32 | 29 | 31 |

#### Held-Out Error Analysis by Language (Full Hybrid Verifier)

| Language | Evaluated | Correct | Errors / Abstentions |
| --- | ---: | ---: | ---: |
| `en` | 53 | 52 | 1 |
| `hi` | 11 | 9 | 2 |
| `te` | 20 | 18 | 2 |

## 2. Methodology

1. **R1 Deterministic Baseline**: Evaluates extracted URLs (`analyze_urls`), EN/TE/HI scam/urgency phrase rules (`analyze_phrases`), and SQLAlchemy verified claim checks (`analyze_claims`).
2. **R2 Lexical-Only Naive Bayes (`use_r1_signals=False`)**: Pure-Python Multinomial Naive Bayes trained strictly on EN/TE/HI unigrams and bigrams from the 80% training split (no rule signals).
3. **R2 Hybrid-Feature Naive Bayes (`use_r1_signals=True`)**: Combines lexical unigrams/bigrams with R1 structural signal tokens (`__sig:*`).
4. **R2 Full Hybrid Pipeline (`verify_forwarded_message`)**: Preserves R1 deterministic precedence (classifier can never mark an unverified message `LIKELY_GENUINE`), emits explainable `highlight_spans`, `risk_score`, `confidence_level`, and `classifier_assessment`.
5. **5-Fold Stratified Cross-Validation**: Deterministically partitions all records into 5 disjoint stratified folds (`seed=42`) comparing Lexical-Only vs Hybrid-Feature Naive Bayes.

## 3. Held-Out Test Evaluation Results (n = 84)

### R1 Deterministic Rules Only

- **Evaluated samples**: 84 (Correct: 79)
- **Accuracy**: 0.9405
- **Macro Precision**: 0.9677
- **Macro Recall**: 0.9405
- **Macro F1**: 0.9504
- **Average Latency**: 7.012 ms / message

| Class | Support | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `LIKELY_GENUINE` | 28 | 28 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 |
| `MISLEADING` | 28 | 23 | 0 | 5 | 1.0000 | 0.8214 | 0.9020 |
| `LIKELY_FAKE` | 28 | 28 | 3 | 0 | 0.9032 | 1.0000 | 0.9492 |

**Confusion Matrix (rows = true label, cols = predicted label):**

| True \ Pred | `LIKELY_GENUINE` | `MISLEADING` | `LIKELY_FAKE` | `UNKNOWN_NEEDS_REVIEW` |
| --- | ---: | ---: | ---: | ---: |
| `LIKELY_GENUINE` | 28 | 0 | 0 | 0 |
| `MISLEADING` | 0 | 23 | 3 | 2 |
| `LIKELY_FAKE` | 0 | 0 | 28 | 0 |

**Sample Misclassifications / Abstentions:**

- `MIS-108` (hi, SYNTHETIC_ADVERSARIAL): true=`MISLEADING`, pred=`LIKELY_FAKE` — "अटल पेंशन योजना में बिना पैसे जमा किए 60 साल पर ₹20,000 मासिक पेंशन पक्की! 100% गारंटी!"
- `MIS-112` (hi, SYNTHETIC_ADVERSARIAL): true=`MISLEADING`, pred=`LIKELY_FAKE` — "PMSBY sirf ₹20 ek baar dekar life time ₹10,000 monthly salary milti hai! Forward to 5 groups!"
- `MIS-115` (te, SYNTHETIC_ADVERSARIAL): true=`MISLEADING`, pred=`UNKNOWN_NEEDS_REVIEW` — "మన్రేగాలో అందరికీ సంవత్సరానికి 300 రోజుల పని, రోజుకు రూ. 2,000 వేతనం ఖాయం! అందరికీ ఫార్వర్డ్ చేయండి!"
- `MIS-118` (te, SYNTHETIC_ADVERSARIAL): true=`MISLEADING`, pred=`UNKNOWN_NEEDS_REVIEW` — "ఏపీ ఎన్టీఆర్ భరోసా పెన్షన్ ఇకపై అందరికీ నెలకు రూ. 12,000! ఎలాంటి ధృవీకరణ అవసరం లేదు! షేర్ చేయండి!"
- `MIS-130` (en, SYNTHETIC_ADVERSARIAL): true=`MISLEADING`, pred=`LIKELY_FAKE` — "100% guaranteed AP Rice Card approval without income or land verification if you share this notice to 10 WhatsApp groups!"

### R2 Lexical-Only Naive Bayes (80%-trained)

- **Evaluated samples**: 84 (Correct: 73)
- **Accuracy**: 0.8690
- **Macro Precision**: 0.8732
- **Macro Recall**: 0.8691
- **Macro F1**: 0.8673
- **Average Latency**: 0.249 ms / message

| Class | Support | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `LIKELY_GENUINE` | 28 | 27 | 3 | 1 | 0.9000 | 0.9643 | 0.9310 |
| `MISLEADING` | 28 | 21 | 2 | 7 | 0.9130 | 0.7500 | 0.8235 |
| `LIKELY_FAKE` | 28 | 25 | 6 | 3 | 0.8065 | 0.8929 | 0.8475 |

**Confusion Matrix (rows = true label, cols = predicted label):**

| True \ Pred | `LIKELY_GENUINE` | `MISLEADING` | `LIKELY_FAKE` |
| --- | ---: | ---: | ---: |
| `LIKELY_GENUINE` | 27 | 0 | 1 |
| `MISLEADING` | 2 | 21 | 5 |
| `LIKELY_FAKE` | 1 | 2 | 25 |

**Sample Misclassifications / Abstentions:**

- `FAK-002` (en, SYNTHETIC_ADVERSARIAL): true=`LIKELY_FAKE`, pred=`LIKELY_GENUINE` — "Verify your PM-KISAN e-KYC here: https://pmkisan.gov.in.claim-portal.com/login to unlock DBT funds."
- `FAK-010` (en, SYNTHETIC_ADVERSARIAL): true=`LIKELY_FAKE`, pred=`MISLEADING` — "Official-looking redirect link for PM-KISAN funds: https://xn--pmkisan-gov-9za.com/apply"
- `FAK-064` (en, SYNTHETIC_ADVERSARIAL): true=`LIKELY_FAKE`, pred=`MISLEADING` — "Special PM-KISAN election gift ₹12,000! Claim at https://kisan-gift-2026.buzz/apply now."
- `GEN-132` (te, MANUALLY_AUTHORED): true=`LIKELY_GENUINE`, pred=`LIKELY_FAKE` — "Tenglish alert: PM-KISAN kosam evariki OTP ivvandi ani kadu — evariki OTP share cheyakandi and fee pay cheyakandi. Official site https://pmk..."
- `MIS-002` (en, SYNTHETIC_ADVERSARIAL): true=`MISLEADING`, pred=`LIKELY_FAKE` — "Budget special forward: Every PM-KISAN beneficiary will now receive ₹15,000 yearly directly in their bank account."

### R2 Hybrid-Feature Naive Bayes (80%-trained)

- **Evaluated samples**: 84 (Correct: 79)
- **Accuracy**: 0.9405
- **Macro Precision**: 0.9400
- **Macro Recall**: 0.9405
- **Macro F1**: 0.9401
- **Average Latency**: 7.351 ms / message

| Class | Support | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `LIKELY_GENUINE` | 28 | 28 | 1 | 0 | 0.9655 | 1.0000 | 0.9825 |
| `MISLEADING` | 28 | 26 | 2 | 2 | 0.9286 | 0.9286 | 0.9286 |
| `LIKELY_FAKE` | 28 | 25 | 2 | 3 | 0.9259 | 0.8929 | 0.9091 |

**Confusion Matrix (rows = true label, cols = predicted label):**

| True \ Pred | `LIKELY_GENUINE` | `MISLEADING` | `LIKELY_FAKE` |
| --- | ---: | ---: | ---: |
| `LIKELY_GENUINE` | 28 | 0 | 0 |
| `MISLEADING` | 0 | 26 | 2 |
| `LIKELY_FAKE` | 1 | 2 | 25 |

**Sample Misclassifications / Abstentions:**

- `FAK-002` (en, SYNTHETIC_ADVERSARIAL): true=`LIKELY_FAKE`, pred=`LIKELY_GENUINE` — "Verify your PM-KISAN e-KYC here: https://pmkisan.gov.in.claim-portal.com/login to unlock DBT funds."
- `FAK-010` (en, SYNTHETIC_ADVERSARIAL): true=`LIKELY_FAKE`, pred=`MISLEADING` — "Official-looking redirect link for PM-KISAN funds: https://xn--pmkisan-gov-9za.com/apply"
- `FAK-064` (en, SYNTHETIC_ADVERSARIAL): true=`LIKELY_FAKE`, pred=`MISLEADING` — "Special PM-KISAN election gift ₹12,000! Claim at https://kisan-gift-2026.buzz/apply now."
- `MIS-115` (te, SYNTHETIC_ADVERSARIAL): true=`MISLEADING`, pred=`LIKELY_FAKE` — "మన్రేగాలో అందరికీ సంవత్సరానికి 300 రోజుల పని, రోజుకు రూ. 2,000 వేతనం ఖాయం! అందరికీ ఫార్వర్డ్ చేయండి!"
- `MIS-130` (en, SYNTHETIC_ADVERSARIAL): true=`MISLEADING`, pred=`LIKELY_FAKE` — "100% guaranteed AP Rice Card approval without income or land verification if you share this notice to 10 WhatsApp groups!"

### R2 Linear + Subwords + R1 (TF-IDF Logistic, 80%-trained)

- **Evaluated samples**: 84 (Correct: 81)
- **Accuracy**: 0.9643
- **Macro Precision**: 0.9677
- **Macro Recall**: 0.9643
- **Macro F1**: 0.9642
- **Average Latency**: 21.968 ms / message

| Class | Support | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `LIKELY_GENUINE` | 28 | 28 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 |
| `MISLEADING` | 28 | 25 | 0 | 3 | 1.0000 | 0.8929 | 0.9434 |
| `LIKELY_FAKE` | 28 | 28 | 3 | 0 | 0.9032 | 1.0000 | 0.9492 |

**Confusion Matrix (rows = true label, cols = predicted label):**

| True \ Pred | `LIKELY_GENUINE` | `MISLEADING` | `LIKELY_FAKE` |
| --- | ---: | ---: | ---: |
| `LIKELY_GENUINE` | 28 | 0 | 0 |
| `MISLEADING` | 0 | 25 | 3 |
| `LIKELY_FAKE` | 0 | 0 | 28 |

**Sample Misclassifications / Abstentions:**

- `MIS-115` (te, SYNTHETIC_ADVERSARIAL): true=`MISLEADING`, pred=`LIKELY_FAKE` — "మన్రేగాలో అందరికీ సంవత్సరానికి 300 రోజుల పని, రోజుకు రూ. 2,000 వేతనం ఖాయం! అందరికీ ఫార్వర్డ్ చేయండి!"
- `MIS-118` (te, SYNTHETIC_ADVERSARIAL): true=`MISLEADING`, pred=`LIKELY_FAKE` — "ఏపీ ఎన్టీఆర్ భరోసా పెన్షన్ ఇకపై అందరికీ నెలకు రూ. 12,000! ఎలాంటి ధృవీకరణ అవసరం లేదు! షేర్ చేయండి!"
- `MIS-130` (en, SYNTHETIC_ADVERSARIAL): true=`MISLEADING`, pred=`LIKELY_FAKE` — "100% guaranteed AP Rice Card approval without income or land verification if you share this notice to 10 WhatsApp groups!"

### R2 Hybrid Verifier (R1 + Offline Classifier)

- **Evaluated samples**: 84 (Correct: 79)
- **Accuracy**: 0.9405
- **Macro Precision**: 0.9677
- **Macro Recall**: 0.9405
- **Macro F1**: 0.9504
- **Average Latency**: 82.274 ms / message

| Class | Support | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `LIKELY_GENUINE` | 28 | 28 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 |
| `MISLEADING` | 28 | 23 | 0 | 5 | 1.0000 | 0.8214 | 0.9020 |
| `LIKELY_FAKE` | 28 | 28 | 3 | 0 | 0.9032 | 1.0000 | 0.9492 |

**Confusion Matrix (rows = true label, cols = predicted label):**

| True \ Pred | `LIKELY_GENUINE` | `MISLEADING` | `LIKELY_FAKE` | `UNKNOWN_NEEDS_REVIEW` |
| --- | ---: | ---: | ---: | ---: |
| `LIKELY_GENUINE` | 28 | 0 | 0 | 0 |
| `MISLEADING` | 0 | 23 | 3 | 2 |
| `LIKELY_FAKE` | 0 | 0 | 28 | 0 |

**Sample Misclassifications / Abstentions:**

- `MIS-108` (hi, SYNTHETIC_ADVERSARIAL): true=`MISLEADING`, pred=`LIKELY_FAKE` — "अटल पेंशन योजना में बिना पैसे जमा किए 60 साल पर ₹20,000 मासिक पेंशन पक्की! 100% गारंटी!"
- `MIS-112` (hi, SYNTHETIC_ADVERSARIAL): true=`MISLEADING`, pred=`LIKELY_FAKE` — "PMSBY sirf ₹20 ek baar dekar life time ₹10,000 monthly salary milti hai! Forward to 5 groups!"
- `MIS-115` (te, SYNTHETIC_ADVERSARIAL): true=`MISLEADING`, pred=`UNKNOWN_NEEDS_REVIEW` — "మన్రేగాలో అందరికీ సంవత్సరానికి 300 రోజుల పని, రోజుకు రూ. 2,000 వేతనం ఖాయం! అందరికీ ఫార్వర్డ్ చేయండి!"
- `MIS-118` (te, SYNTHETIC_ADVERSARIAL): true=`MISLEADING`, pred=`UNKNOWN_NEEDS_REVIEW` — "ఏపీ ఎన్టీఆర్ భరోసా పెన్షన్ ఇకపై అందరికీ నెలకు రూ. 12,000! ఎలాంటి ధృవీకరణ అవసరం లేదు! షేర్ చేయండి!"
- `MIS-130` (en, SYNTHETIC_ADVERSARIAL): true=`MISLEADING`, pred=`LIKELY_FAKE` — "100% guaranteed AP Rice Card approval without income or land verification if you share this notice to 10 WhatsApp groups!"

## 4. Stratified 5-Fold Cross-Validation (Lexical-Only vs Hybrid NB vs Linear + Subwords)

| Model | Folds | Mean Accuracy (± SD) | Mean Macro F1 (± SD) |
| --- | ---: | ---: | ---: |
| R2 Lexical-Only Naive Bayes | 5 | 0.9405 ± 0.0075 | 0.9398 ± 0.0077 |
| R2 Hybrid-Feature Naive Bayes (Lexical + R1 Signals) | 5 | 0.9881 ± 0.0075 | 0.9881 ± 0.0076 |
| R2 Linear + Subwords + R1 (TF-IDF Logistic) | 5 | 0.9762 ± 0.0075 | 0.9761 ± 0.0075 |

## 4b. Probability Calibration Comparison (Held-Out Test)

| Model | Brier Score (↓) | ECE (↓) | Temperature |
| --- | ---: | ---: | ---: |
| Baseline Hybrid NB | 0.0776 | 0.0437 | 1.00 |
| Improved Linear + Subwords + R1 | 0.0553 | 0.0287 | 0.35 |

> Measured on the held-out 84-sample synthetic-heavy test split. Linear classifier temperature is fitted strictly via 5-fold OOF inside the 336-sample train split. Lower Brier/ECE means closer alignment on this split, NOT guaranteed real-world calibration.

## 4c. Pre-Upgrade Baseline vs Post-Upgrade Held-Out Comparison

- **Reference**: Pre-upgrade v2.0.0 held-out reference (n=84, seed=42)
- **Macro F1**: `0.8859` → `0.9504` (`+0.0645`)
- **Accuracy**: `0.8810` → `0.9405` (`+0.0595`)
- **FAKE Precision**: `0.7778` → `0.9032` (`+0.1254`)
- **FAKE Recall**: `1.0000` → `1.0000`

## 4d. Per-Language Held-Out Performance (Full Hybrid Verifier)

| Language / Subset | Support | Correct | Accuracy | Macro F1 | Sample Caveat |
| --- | ---: | ---: | ---: | ---: | --- |
| `code_mixed` | 3 | 3 | 1.0000 | 1.0000 | Small sample — interpret cautiously |
| `en` | 53 | 52 | 0.9811 | 0.9814 | OK |
| `hi` | 11 | 9 | 0.8182 | 0.8056 | Small sample — interpret cautiously |
| `te` | 20 | 18 | 0.9000 | 0.9333 | OK |

## 5. Known Limitations

- **Synthetic Test Coverage**: All misleading/fake records are synthetic adversarial examples; real-world WhatsApp/Telegram fraud campaigns evolve continuously, so real-world accuracy cannot be inferred from these metrics alone.
- **PARTIALLY_VERIFIED AP Schemes**: Official AP state schemes in the DB carry `PARTIALLY_VERIFIED` status with pending Government Orders flagged `NEEDS_REVIEW`, so claim verification stays conservative.
- **Code-Mixed & Regional Variations**: Romanized Tenglish/Hinglish spellings outside current lexical/pattern coverage may reduce recall on unseen field forwards.

---

## 6. Phase 1 Read-Only Audit of Preserved `v2.0.0` Dataset (`n = 420`)

- **Synthetic Share**: `79.05%` overall (`100%` of `MISLEADING` and `LIKELY_FAKE`)
- **URL Shortcut Bias (% with URL)**: `{'LIKELY_GENUINE': 100.0, 'MISLEADING': 45.7, 'LIKELY_FAKE': 62.1}`
- **Char Length Bias (min/mean/max)**: `{'LIKELY_GENUINE': {'min': 84, 'mean': 156.9, 'max': 245}, 'MISLEADING': {'min': 70, 'mean': 107.6, 'max': 143}, 'LIKELY_FAKE': {'min': 65, 'mean': 106.4, 'max': 148}}`
- **Unscoped (Missing Scheme Name)**: `0 / 420`
- **Split Group Overlap**: sources=`12/43`, schemes=`16`, criteria=`3/49`
- **Borderline Ambiguous IDs**: `MIS-108, MIS-112, MIS-130`

## 7. Expanded `v3.0.0` Dataset & Untouched Independent Test Set

> **Controlled vs. Real-World Separation:** Controlled benchmark metrics measure performance ONLY on SchemeProof AI's curated offline datasets (which contain a high share of explicitly labeled synthetic adversarial and manually authored messages). They MUST NOT be reported as real-world WhatsApp/Telegram field accuracy, because real citizen fraud campaigns evolve continuously and no restricted or scraped private datasets are used.

- **Main Corpus (`labeled_messages_v3.json`)**: `1560` records (`{'LIKELY_FAKE': 520, 'LIKELY_GENUINE': 520, 'MISLEADING': 520}`), `186` campaign groups, `251` unscoped, **`69.49%` synthetic**
- **Provenance (`v3`)**: `{'MANUALLY_AUTHORED': 315, 'SYNTHETIC_ADVERSARIAL': 1084, 'VERIFIED_OFFICIAL_EXCERPT': 161}`
- **Languages (`v3`)**: `{'en': 600, 'hi': 270, 'hi-en': 195, 'te': 300, 'te-en': 195}`
- **Untouched Independent Test (`independent_test_v3.json`)**: `240` records (`{'LIKELY_FAKE': 80, 'LIKELY_GENUINE': 80, 'MISLEADING': 80}`), `75` brand-new campaign groups, **`66.67%` synthetic**
- **Split Sizes**: `train=1091`, `val=234`, `test=235`, `independent=240`

### Anti-Leakage Verification Checks

- Exact ID / text overlap: `0` / `0`
- Group overlap (`train/test`, `train/val`, `v3/independent`): `0` / `0` / `0`
- Template overlap (`train/test`, `v3/independent`): `0` / `0`
- Cross-split near-duplicates >=0.80 (`train/test`, `v3/independent`): `0` / `0`
- Overlap with `v2.0.0` held-out 84 test set: `0`
- Internal near-duplicates >=0.92 (kept atomically inside same group): `v3=474`, `independent=18`

## 8. Training-Only Group-Aware 5-Fold Cross-Validation

| Model | Mean Accuracy (± SD) | Mean Macro F1 (± SD) |
| --- | ---: | ---: |
| R2 Lexical-Only Naive Bayes | 0.8165 ± 0.0589 | 0.8167 ± 0.0585 |
| R2 Hybrid-Feature Naive Bayes | 0.9340 ± 0.0452 | 0.9321 ± 0.0474 |
| R2 Linear + Subwords + R1 (TF-IDF Logistic) | 0.8867 ± 0.0766 | 0.8866 ± 0.0765 |

## 9. Group-Held-Out & Untouched Independent Test Results

### Group-Held-Out Test Split (`v3.0.0`) (`n = 235`)

| Model | Accuracy (95% CI) | Macro F1 (95% CI) | FAKE P | FAKE R | Genuine FP | Fake FN | Latency (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| R1 Deterministic Rules Only | 0.8213 [0.774, 0.864] | 0.8868 [0.848, 0.918] | 0.9398 | 0.9873 | 0 | 1 | 1.844 |
| R2 Lexical-Only Naive Bayes (v3-train) | 0.9745 [0.953, 0.992] | 0.9745 [0.953, 0.992] | 0.9294 | 1.0000 | 6 | 0 | 0.163 |
| R2 Hybrid-Feature Naive Bayes (v3-train) | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | 1.0000 | 1.0000 | 0 | 0 | 0.131 |
| R2 Linear + Subwords + R1 (v3-train) | 0.9787 [0.957, 0.996] | 0.9787 [0.958, 0.996] | 0.9747 | 0.9747 | 3 | 2 | 0.622 |
| R2 Hybrid Verifier (R1 + v3-train Linear) | 0.8213 [0.774, 0.864] | 0.8868 [0.848, 0.918] | 0.9398 | 0.9873 | 0 | 1 | 18.963 |

### Untouched Independent Unseen Test Set (`independent_test_v3.json`) (`n = 240`)

| Model | Accuracy (95% CI) | Macro F1 (95% CI) | FAKE P | FAKE R | Genuine FP | Fake FN | Latency (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| R1 Deterministic Rules Only | 0.6500 [0.592, 0.708] | 0.7634 [0.720, 0.807] | 1.0000 | 0.8125 | 1 | 15 | 1.896 |
| R2 Lexical-Only Naive Bayes (v3-train) | 0.9458 [0.917, 0.971] | 0.9455 [0.915, 0.972] | 0.8602 | 1.0000 | 13 | 0 | 0.153 |
| R2 Hybrid-Feature Naive Bayes (v3-train) | 0.9667 [0.942, 0.988] | 0.9666 [0.943, 0.987] | 0.9091 | 1.0000 | 8 | 0 | 0.126 |
| R2 Linear + Subwords + R1 (v3-train) | 0.9583 [0.929, 0.983] | 0.9582 [0.930, 0.982] | 0.8977 | 0.9875 | 9 | 1 | 0.602 |
| R2 Hybrid Verifier (R1 + v3-train Linear) | 0.7125 [0.654, 0.767] | 0.7978 [0.754, 0.840] | 1.0000 | 1.0000 | 1 | 0 | 17.791 |

## 10. Robustness & Harmless-Wording Invariance Audit

- **Robustness Cases Passed**: `16 / 16` (`100.0%`)
- **Genuine False Positives / Fake False Negatives**: `0` / `0`
- **Harmless-Wording Invariance Consistency**: `4 / 4` (`100.0%`)

### Remaining Scientific Limitations

- Controlled dataset remains 69.49% synthetic adversarial (66.67% in independent test); no real scraped citizen scam logs were used.
- Programmatic scenario construction yields 474 internal near-duplicate pairs (>=0.92 Jaccard) kept atomically inside the same campaign_group (0 cross-split >=0.80).
- Languages te-en, hi-en, and hi have smaller independent test support (n=30, 30, 45); wider bootstrap intervals should be expected.
- Real-world scam campaigns evolve faster than static rules/datasets; treat this benchmark strictly as a controlled engineering evaluation.
