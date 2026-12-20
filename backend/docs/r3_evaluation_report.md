# SchemeProof AI — R3 Deterministic Eligibility Engine Evaluation Report

- **Evaluated at:** `2026-12-20T05:02:17+00:00`
- **Total test profiles:** `24`
- **Passed / Failed:** `24 / 0`
- **Rule-engine conformance accuracy:** `100.00%` (Target: `>= 90%`)
- **Meets target:** `YES`

## Honesty Disclosure

This score measures deterministic rule-engine conformance against the documented, source-cited scheme rules stored in SchemeProof AI's database (including boundary, conflict, missing-data, and NEEDS_REVIEW checks). It does NOT represent real-world government application approval accuracy, which depends on official field verification, active Government Orders, and departmental authority decisions.

## Breakdown by Category

| Category | Passed | Total | Accuracy |
| --- | ---: | ---: | ---: |
| `boundary_eligible` | 8 | 8 | 100.0% |
| `boundary_ineligible` | 4 | 4 | 100.0% |
| `conflicting` | 1 | 1 | 100.0% |
| `eligible` | 5 | 5 | 100.0% |
| `eligible_exemption` | 1 | 1 | 100.0% |
| `incomplete` | 1 | 1 | 100.0% |
| `ineligible` | 2 | 2 | 100.0% |
| `needs_official_verification` | 2 | 2 | 100.0% |

## Profile-by-Profile Results

| ID | Scheme | Category | Expected | Actual | Result |
| --- | --- | --- | --- | --- | --- |
| `R3-01` | `pm-kisan` | `eligible` | `ELIGIBLE` | `ELIGIBLE` | PASS |
| `R3-02` | `pm-kisan` | `boundary_eligible` | `ELIGIBLE` | `ELIGIBLE` | PASS |
| `R3-03` | `pm-kisan` | `eligible_exemption` | `ELIGIBLE` | `ELIGIBLE` | PASS |
| `R3-04` | `pmjdy` | `boundary_eligible` | `ELIGIBLE` | `ELIGIBLE` | PASS |
| `R3-05` | `pmjjby` | `boundary_eligible` | `ELIGIBLE` | `ELIGIBLE` | PASS |
| `R3-06` | `pmsby` | `boundary_eligible` | `ELIGIBLE` | `ELIGIBLE` | PASS |
| `R3-07` | `atal-pension-yojana` | `boundary_eligible` | `ELIGIBLE` | `ELIGIBLE` | PASS |
| `R3-08` | `sukanya-samriddhi-yojana` | `boundary_eligible` | `ELIGIBLE` | `ELIGIBLE` | PASS |
| `R3-09` | `pm-svanidhi` | `eligible` | `ELIGIBLE` | `ELIGIBLE` | PASS |
| `R3-10` | `pm-vishwakarma` | `eligible` | `ELIGIBLE` | `ELIGIBLE` | PASS |
| `R3-11` | `pm-mudra-yojana` | `boundary_eligible` | `ELIGIBLE` | `ELIGIBLE` | PASS |
| `R3-12` | `mgnrega` | `eligible` | `ELIGIBLE` | `ELIGIBLE` | PASS |
| `R3-13` | `senior-citizen-savings-scheme` | `boundary_eligible` | `ELIGIBLE` | `ELIGIBLE` | PASS |
| `R3-14` | `pm-surya-ghar` | `eligible` | `ELIGIBLE` | `ELIGIBLE` | PASS |
| `R3-15` | `pm-kisan` | `boundary_ineligible` | `NOT_ELIGIBLE` | `NOT_ELIGIBLE` | PASS |
| `R3-16` | `pm-kisan` | `ineligible` | `NOT_ELIGIBLE` | `NOT_ELIGIBLE` | PASS |
| `R3-17` | `pmjjby` | `boundary_ineligible` | `NOT_ELIGIBLE` | `NOT_ELIGIBLE` | PASS |
| `R3-18` | `atal-pension-yojana` | `boundary_ineligible` | `NOT_ELIGIBLE` | `NOT_ELIGIBLE` | PASS |
| `R3-19` | `sukanya-samriddhi-yojana` | `boundary_ineligible` | `NOT_ELIGIBLE` | `NOT_ELIGIBLE` | PASS |
| `R3-20` | `ap-post-matric-scholarship-rtf-mtf` | `ineligible` | `NOT_ELIGIBLE` | `NOT_ELIGIBLE` | PASS |
| `R3-21` | `pm-kisan` | `incomplete` | `INSUFFICIENT_INFORMATION` | `INSUFFICIENT_INFORMATION` | PASS |
| `R3-22` | `ap-post-matric-scholarship-rtf-mtf` | `needs_official_verification` | `POTENTIALLY_ELIGIBLE` | `POTENTIALLY_ELIGIBLE` | PASS |
| `R3-23` | `pm-ujjwala-yojana` | `needs_official_verification` | `POTENTIALLY_ELIGIBLE` | `POTENTIALLY_ELIGIBLE` | PASS |
| `R3-24` | `ap-deepam-2-free-lpg` | `conflicting` | `MANUAL_REVIEW` | `MANUAL_REVIEW` | PASS |
