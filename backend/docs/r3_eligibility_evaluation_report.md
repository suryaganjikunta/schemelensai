# SchemeProof AI — R3 Eligibility Assistant Evaluation Report

## 1. Benchmark Summary & Provenance Disclosure

- **Benchmark Version**: `1.0.0`
- **Total Citizen Profiles**: 26 (`SYNTHETIC_CITIZEN_PROFILE`)
- **Exact Outcome + Definitiveness Matches**: 26 / 26
- **Accuracy**: 1.0000 (100.00%)
- **Definitiveness Flag Match Rate**: 1.0000
- **Average Engine Latency**: 10.906 ms / profile

> **Provenance & Honesty Note:** All 26 profiles in `citizen_test_profiles.json` are `SYNTHETIC_CITIZEN_PROFILE` test scenarios designed to test deterministic rule execution, verification-status guards, missing-field handling, conflict detection, and exemption safety against the seeded 21-scheme catalog. Official government rules cited inside scheme seed files are tagged explicitly as `VERIFIED` or `NEEDS_REVIEW`.

### Outcome Coverage

- `ELIGIBLE`=10, `INSUFFICIENT_INFORMATION`=3, `MANUAL_REVIEW`=3, `NOT_ELIGIBLE`=6, `POTENTIALLY_ELIGIBLE`=4

## 2. Confusion Matrix (rows = expected outcome, cols = actual outcome)

| Expected \ Actual | `ELIGIBLE` | `POTENTIALLY_ELIGIBLE` | `NOT_ELIGIBLE` | `INSUFFICIENT_INFORMATION` | `MANUAL_REVIEW` |
| --- | ---: | ---: | ---: | ---: | ---: |
| `ELIGIBLE` | 10 | 0 | 0 | 0 | 0 |
| `POTENTIALLY_ELIGIBLE` | 0 | 4 | 0 | 0 | 0 |
| `NOT_ELIGIBLE` | 0 | 0 | 6 | 0 | 0 |
| `INSUFFICIENT_INFORMATION` | 0 | 0 | 0 | 3 | 0 |
| `MANUAL_REVIEW` | 0 | 0 | 0 | 0 | 3 |

## 3. Profile-by-Profile Results

| ID | Scheme | Expected | Actual | Definitive (Exp/Act) | Verified/Unverified Rules | Pass |
| --- | --- | --- | --- | --- | ---: | --- |
| `CP-01` | `pm-kisan` | `ELIGIBLE` | `ELIGIBLE` | True/True | 10/0 | PASS |
| `CP-02` | `pmjdy` | `ELIGIBLE` | `ELIGIBLE` | True/True | 3/0 | PASS |
| `CP-03` | `pmjjby` | `ELIGIBLE` | `ELIGIBLE` | True/True | 4/0 | PASS |
| `CP-04` | `pmsby` | `ELIGIBLE` | `ELIGIBLE` | True/True | 3/0 | PASS |
| `CP-05` | `atal-pension-yojana` | `ELIGIBLE` | `ELIGIBLE` | True/True | 4/0 | PASS |
| `CP-06` | `sukanya-samriddhi-yojana` | `ELIGIBLE` | `ELIGIBLE` | True/True | 4/0 | PASS |
| `CP-07` | `pm-svanidhi` | `ELIGIBLE` | `ELIGIBLE` | True/True | 3/0 | PASS |
| `CP-08` | `pm-vishwakarma` | `ELIGIBLE` | `ELIGIBLE` | True/True | 4/0 | PASS |
| `CP-09` | `pm-mudra-yojana` | `ELIGIBLE` | `ELIGIBLE` | True/True | 4/0 | PASS |
| `CP-10` | `pm-surya-ghar` | `ELIGIBLE` | `ELIGIBLE` | True/True | 4/0 | PASS |
| `CP-11` | `pm-kisan` | `NOT_ELIGIBLE` | `NOT_ELIGIBLE` | True/True | 10/0 | PASS |
| `CP-12` | `pmjjby` | `NOT_ELIGIBLE` | `NOT_ELIGIBLE` | True/True | 4/0 | PASS |
| `CP-13` | `atal-pension-yojana` | `NOT_ELIGIBLE` | `NOT_ELIGIBLE` | True/True | 4/0 | PASS |
| `CP-14` | `sukanya-samriddhi-yojana` | `NOT_ELIGIBLE` | `NOT_ELIGIBLE` | True/True | 4/0 | PASS |
| `CP-15` | `ap-post-matric-scholarship-rtf-mtf` | `NOT_ELIGIBLE` | `NOT_ELIGIBLE` | True/True | 1/8 | PASS |
| `CP-16` | `pm-mudra-yojana` | `NOT_ELIGIBLE` | `NOT_ELIGIBLE` | True/True | 4/0 | PASS |
| `CP-17` | `ap-post-matric-scholarship-rtf-mtf` | `POTENTIALLY_ELIGIBLE` | `POTENTIALLY_ELIGIBLE` | False/False | 1/8 | PASS |
| `CP-18` | `pm-ujjwala-yojana` | `POTENTIALLY_ELIGIBLE` | `POTENTIALLY_ELIGIBLE` | False/False | 3/1 | PASS |
| `CP-19` | `ap-deepam-2-free-lpg` | `POTENTIALLY_ELIGIBLE` | `POTENTIALLY_ELIGIBLE` | False/False | 2/1 | PASS |
| `CP-20` | `ap-ntr-bharosa-pension` | `POTENTIALLY_ELIGIBLE` | `POTENTIALLY_ELIGIBLE` | False/False | 1/1 | PASS |
| `CP-21` | `pm-kisan` | `INSUFFICIENT_INFORMATION` | `INSUFFICIENT_INFORMATION` | False/False | 10/0 | PASS |
| `CP-22` | `pmjjby` | `INSUFFICIENT_INFORMATION` | `INSUFFICIENT_INFORMATION` | False/False | 4/0 | PASS |
| `CP-23` | `senior-citizen-savings-scheme` | `INSUFFICIENT_INFORMATION` | `INSUFFICIENT_INFORMATION` | False/False | 3/0 | PASS |
| `CP-24` | `pm-kisan` | `MANUAL_REVIEW` | `MANUAL_REVIEW` | False/False | 10/0 | PASS |
| `CP-25` | `pm-kisan` | `MANUAL_REVIEW` | `MANUAL_REVIEW` | False/False | 10/0 | PASS |
| `CP-26` | `pmjdy` | `MANUAL_REVIEW` | `MANUAL_REVIEW` | False/False | 3/0 | PASS |

## 4. Limitations Caused by `NEEDS_REVIEW` & Synthetic Data

- **Partial State G.O. Coverage (`PARTIALLY_VERIFIED`)**: All 8 Andhra Pradesh state schemes (`ap-post-matric-scholarship-rtf-mtf`, `ap-ntr-bharosa-pension`, `ap-deepam-2-free-lpg`, `ap-talliki-vandanam`, `ap-stree-shakti-free-bus`, `ap-annadata-sukhibhava`, `ap-dr-ntr-vaidya-seva`, `ap-epds-rice-card`) and 1 Central scheme (`pm-ujjwala-yojana`) intentionally retain `NEEDS_REVIEW` markers on unverified income, landholding, or G.O.-specific rules. Consequently, qualifying citizens receive non-definitive `POTENTIALLY_ELIGIBLE` (`is_definitive=false`) instead of fabricating unverified `ELIGIBLE` approvals.
- **Synthetic Citizen Inputs**: Profiles are synthetic fixtures verifying deterministic Python behavior rather than real-world citizen field accuracy.
- **Browser Telugu Speech Synthesis**: Telugu spoken summaries rely on Web Speech API (`speechSynthesis`) voices installed in the user's browser/OS and gracefully show an explicit text fallback when unavailable.
