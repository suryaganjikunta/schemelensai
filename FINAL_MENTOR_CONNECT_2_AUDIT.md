# SchemeProof AI — Phase 2 Final Compliance & Audit Report

- **Project:** SchemeProof AI (`C:\Users\surya\OneDrive\Pictures\Desktop\schemeproofai`)
- **Audit Date:** 2026-12-19 (local)
- **Git HEAD:** `4dd92ba` (`Implement SchemeProof AI Phase 2 R1 R2 and R3`) — **note:** R4, R5, UI redesign, Verification Phases 1–5, compliance upgrades, and R1 OCR/Telegram completion remain **uncommitted** as instructed (do not commit/push without approval).
- **Overall Verdict:** **PARTIALLY PASS** (core platform, R2, R3, backend tests `197 passed / 2 skipped`, `80.85%` previously measured coverage, live prewarmed EN/TE/HI OCR + SSR/BFF probe `< 600 ms`, security hardening, and migration structure checks all PASS; R1 live Telegram delivery remains **PARTIAL** strictly because `TELEGRAM_BOT_TOKEN` is not configured in env or `backend/.env`, while R4/R5 retain honest `PARTIAL` labels for uninstalled `alembic`/PostgreSQL runtime and Lighthouse/axe/Playwright CLI binaries).

---

## 1. Requirement-Wise Compliance Table

| Requirement | Status | Evidence (Actual Executed Results) | Remaining Gap |
| --- | --- | --- | --- |
| **R1 — Forwarded Message Verification** | **PARTIAL** | **Every local R1 requirement PASSES** (see Section 2 13-row breakdown): prewarmed `windows_winrt_ocr+tesseract` (`eng`, `tel`, `hin`, `en-GB`, `en-US`, `missing_languages: []`), live first request after `/api/v1/ready` **`102.4 ms`** (`ocr=58.12 ms`), warm EN/TE/HI screenshots **`63.9–570.8 ms`**, text checks **`19.4–504.6 ms`**, script auto-detection in Telegram adapter, polling + webhook + deduplication + `429 Retry-After` + token scrubbing verified via mock HTTP, **`197 passed, 2 skipped, 0 failed`**. | `TELEGRAM_BOT_TOKEN` & `TELEGRAM_WEBHOOK_SECRET` are **not configured** in env or `backend/.env`, so live outbound Bot API delivery against `api.telegram.org` could not be executed. |
| **R2 — Fake Message Detection** | **PASS** | `420` unique records (`140`/`140`/`140` balance, `21/21` schemes, EN `284` / TE `92` / HI `44`), **`0` near-duplicate pairs** (Jaccard `>= 0.92`), strict ID + normalized-text train/test leakage guards, explicit 3-way provenance (`68` official excerpts, `20` manually authored, `332` synthetic adversarial), language×label & error-by-language breakdown, `7`-case lookalike URL matrix passing. Held-out `n=84` Macro F1: R1 `0.8932`, Lexical NB `0.8670`, Hybrid-Feature NB `0.9282`, Full Hybrid `0.8991` (`68.472 ms` avg), 5-Fold CV Hybrid `0.9833 ± 0.0122`. | Real-world WhatsApp/Telegram fraud precision & recall cannot be claimed from synthetic/authored splits (explicitly disclosed in UI, report, and README). |
| **R3 — Eligibility Assistant** | **PASS** | Local SQLite DB (`backend/.local_dev.db`) verified: `21` schemes (`12 VERIFIED`, `9 PARTIALLY_VERIFIED`, `21/21` `last_verified_at`), `41` sources, `62 VERIFIED` + `16 NEEDS_REVIEW` rules, `43` documents. Synthetic citizen benchmark: **`26/26` (`1.0000` accuracy, `6.248 ms` avg)**. Telugu text + EN/TE/HI browser-native TTS with graceful fallback. | Native spoken Telugu/Hindi audio playback depends on OS/browser speech voice packs installed on the demo device. |
| **R4 — RBAC & Security** | **PARTIAL** | `scrypt` hashing, HS256 JWT + **restart-safe DB-persisted `revoked_tokens` table**, `CITIZEN`/`ADMIN` RBAC (`401`/`403`), sliding-window rate limiting (`429` + `Retry-After`) across auth, protected, and `/verify*` endpoints, `413` scoped body limits, security headers, **PII redaction in `admin_audit_logs`**, `16/16` tests in `test_r4_rbac_security.py` passed. Alembic shadowing resolved (`backend/migrations/` + `0003_add_revoked_tokens.py`). | `alembic` package is not installed offline (`2` Alembic SQL DDL tests cleanly skipped; AST chain & anti-shadowing tests **pass**). Live PostgreSQL/Docker Compose runtime unverified in sandbox. Rate limiter remains in-memory single-process. |
| **R5 — Multilingual Accessibility** | **PARTIAL** | `EN \| తెలుగు \| हिन्दी` full `UI_COPY` parity (`10/10` Node tests pass), native `hi` verification routing (`toVerifyApiLanguage`), **zero hardcoded English literals** in `MessageVerifier.tsx`, EN/TE/HI speech scripts with risk score & graceful fallback, 5-step replayable onboarding, all 8 SSR routes verified `HTTP 200` with `id="main-content"`, `<html lang=...>`, and skip-link. | `playwright`, `lighthouse`, and `axe` CLI binaries are **not installed** locally — no automated Lighthouse Accessibility score (`>= 90`), axe report, or rendered 360px/390px/768px screenshot audit executed. |
| **NFR — Testing, Coverage & Deployment** | **PARTIAL** | Full `pytest -v` (zero `--ignore`): **`197 passed, 2 skipped, 1 warning`** (`209.84s`). Prior stdlib `trace` + AST coverage (`backend/scripts/measure_coverage.py`): **`80.85%` (`4,822 / 5,964` executable statements)** — exceeds `60%` target. `node --test`: **`10/10`**, ESLint **`0`**, TypeScript **`0`**, Next.js `16.5.1` production build **passed**. | `coverage`/`pytest-cov` not installed (used stdlib `trace`). OneDrive `.next` lock requires cleanup before rebuilds (`scripts/test-all.cmd` handles this). Clean-machine Docker/PostgreSQL run unverified. |

---

## 2. R1 Detailed Audit Table (13-Row Breakdown)

| R1 Sub-Requirement | Status | Measured Evidence & Tests / Endpoints | Notes / Exact Blocker |
| --- | --- | --- | --- |
| **1. Message input** | **PASS** | `POST /api/v1/verify` (Next.js BFF `/api/verify`) + `POST /api/v1/verify/screenshot` (`/api/verify/screenshot`) supporting JSON base64, raw `image/*`, and `multipart/form-data`. Live probe: EN fake `504.6 ms`, EN genuine `25.3 ms`, TE fake `45.8 ms`, HI genuine `21.2 ms`, EN unknown `19.4 ms` (all `HTTP 200`). | — |
| **2. English screenshot OCR** | **PASS** | `CompositeMultilingualOcrEngine` → persistent `WindowsWinRtOcrEngine` (`en-GB`, `en-US`). Live probe: `en_fake_pmkisan.png` (`LIKELY_FAKE`, `risk=100`, `ocr=58.12 ms`, total `102.4 ms`), `en_genuine_pmkisan.png` (`LIKELY_GENUINE`, `risk=0`, `ocr=17.07 ms`, total `63.9 ms`). Tests: `test_r1_all_six_multilingual_png_fixtures`, `test_real_windows_winrt_ocr_end_to_end_when_available`. | — |
| **3. Telugu screenshot OCR** | **PASS** | Tesseract `5.4.0.20240606` + official `tessdata_fast` `tel.traineddata` (`backend/.tessdata/`, gitignored). Live probe: `te_fake_pmkisan.png` (`LIKELY_FAKE`, `risk=100`, `ocr=531.6 ms`, total `570.8 ms`, `['tel', 'eng']`), `te_genuine_pmkisan.png` (`LIKELY_GENUINE`, `risk=0`, `ocr=463.27 ms`, total `513.6 ms`). | Minor glyph quirk (`రిజ్మి స్టేషన్` for `రిజిస్ట్రేషన్`); matched `ఫీజు`/`యూపీఐ`/`ఓటీపీ` + lookalike URL accurately. |
| **4. Hindi screenshot OCR** | **PASS** | Tesseract `5.4.0.20240606` + official `tessdata_fast` `hin.traineddata` (`backend/.tessdata/`). Live probe: `hi_fake_pmkisan.png` (`LIKELY_FAKE`, `risk=100`, `ocr=427.69 ms`, total `486.6 ms`, `['hin', 'eng']`), `hi_genuine_pmkisan.png` (`LIKELY_GENUINE`, `risk=0`, `ocr=446.14 ms`, total `522.1 ms`). | Minor glyph quirks (`z799` for `₹199`, `0` for `OTP`); URL/phrase rules still produced exact `LIKELY_FAKE` (`risk=100`) & `LIKELY_GENUINE` (`risk=0`). |
| **5. Verification logic** | **PASS** | Deterministic rule/claim/URL/phrase engine + R2 Hybrid NB classifier; never grants `LIKELY_GENUINE` without official evidence. Verified genuine, misleading, fake, mixed-claim, unknown, lookalike domain, and anti-scam advisory cases (`test_r1_verdict_matrix_mixed_claims_and_multilingual_responses`, `test_verification.py`). | — |
| **6. Evidence and highlighting** | **PASS** | Returns `risk_score` (`0–100`), `confidence_level`, `risk_breakdown`, exact `highlight_spans` on PII-redacted text, `claim_checks`, `urls`, `official_sources`, and `basis_note`. Live EN fake returned `spans=3`, TE fake `spans=2`. | — |
| **7. Cold OCR performance** | **PASS** | FastAPI lifespan prewarms the persistent WinRT worker **before** `GET /api/v1/ready` returns `200`. Live startup prewarm: **`ocr_startup_ms = 8037.42 ms`** (total ready wait `11878.5 ms`; pytest lifespan test: `startup_prewarm_ms = 3945.3 ms`). **First screenshot request after READY:** **`102.4 ms`** live (`ocr=58.12 ms`; pytest: `62.7 ms`) — well under `5000 ms`! (Note: un-prewarmed cold WinRT test measured `3891.7 ms`, down from earlier `~6.84 s`.) | Startup prewarm time (`~3.9–8.0 s` one-time cost) is exposed honestly in `ocr_startup_ms` on `/api/v1/health`, `/api/v1/ready`, and `/api/v1/verify/ocr/status`. |
| **8. Warm OCR performance** | **PASS** | Live prewarmed BFF timings: EN `63.9 ms` (`ocr=17.07 ms`), TE `513.6–570.8 ms` (`ocr=463.27–531.6 ms`), HI `486.6–522.1 ms` (`ocr=427.69–446.14 ms`). Worker crash recovery verified in `test_r1_lifespan_prewarm_ready_first_request_and_crash_recovery`. | — |
| **9. Telegram text** | **PARTIAL** | Full `TelegramBotClient` + `TelegramPollingRunner` (`TELEGRAM_MODE=polling`, no HTTPS needed) + secret-protected webhook (`TELEGRAM_MODE=webhook`) + duplicate `update_id` suppression + `429 Retry-After` retries + clean stop verified via mock HTTP (`test_r1_telegram_client_and_polling_runner_mock_http`, `test_r1_telegram_webhook_dedup_and_outbound_sent`, `test_r1_telegram_text_and_image_parity_and_error_paths`). | **Blocker:** `TELEGRAM_BOT_TOKEN` is unset in environment and `backend/.env`; live delivery to `api.telegram.org` was not tested. |
| **10. Telegram image** | **PARTIAL** | Same OCR + verification pipeline as website via `image_fetcher=client.fetch_file_bytes` (bounded download, oversized `file_size` rejected safely, parity with `POST /api/v1/verify/screenshot`). Verified in `test_r1_telegram_client_and_polling_runner_mock_http` and `test_r1_telegram_text_and_image_parity_and_error_paths`. | **Blocker:** `TELEGRAM_BOT_TOKEN` is unset; live Telegram photo download/reply against `api.telegram.org` was not tested. |
| **11. Telegram multilingual support** | **PARTIAL** | Supports `/verify_en`, `/verify_te`, `/verify_hi`, `from.language_code`, AND **automatic Telugu/Devanagari Unicode script detection** (`_detect_script_language` in `bot_adapters.py`) verified across EN/TE/HI scam replies in `test_r1_telegram_client_and_polling_runner_mock_http`. | **Blocker:** `TELEGRAM_BOT_TOKEN` is unset; live Telegram multilingual chat round-trip was not tested. |
| **12. Error handling and security** | **PASS** | `OcrLanguageUnsupportedError` returns HTTP `503` without silent English fallback for TE/HI (`test_r1_windows_ocr_rejects_telugu_and_hindi_without_silent_fallback`). `httpx`/`httpcore` INFO logging suppressed in `TelegramBotClient` so `/bot<TOKEN>/` URLs never leak (`caplog` verified). PII (OTP/phone/Aadhaar/account) redacted across text, OCR, and bot replies; scoped upload size limits (`413`), magic-byte MIME validation (`415`), corrupt image handling (`422`), webhook `403`/`503`, and rate limiting (`429`). | — |
| **13. Full regression tests** | **PASS** | Full backend `pytest -v`: **`197 passed, 2 skipped, 1 warning`** (`209.84s`). Frontend `node --test`: **`10/10`**. ESLint: **`0`**. TypeScript: **`0`**. Next.js `16.5.1` production build: **PASS** (`14/14` static pages). `git -c core.safecrlf=false diff --check`: **PASS** (`0` errors). | `2` Alembic SQL DDL tests remain skipped (`alembic` package absent offline). |

---

## 3. R1 Completion Changes Summary

- **OCR & Readiness:**
  - Installed Tesseract `5.4.0.20240606` (`UB-Mannheim.TesseractOCR`) and official `tessdata_fast` (`eng`, `tel`, `hin`) into gitignored `backend/.tessdata/`.
  - [ocr_pipeline.py](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/backend/app/verification/ocr_pipeline.py): persistent `_WindowsWinRtWorker` with crash recovery & `atexit` shutdown, `CompositeMultilingualOcrEngine`, strict `OcrLanguageUnsupportedError`, `prewarm_ocr_engine()`, non-poisoning language cache, `duration_ms`.
  - [main.py](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/backend/app/main.py): lifespan prewarming, polling runner lifecycle (using `get_session_factory()`), clean shutdown.
  - [health.py](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/backend/app/api/routes/health.py): backward-compatible `/api/v1/health` + strict `GET /api/v1/ready`.
- **Telegram Client & Script Detection:**
  - [telegram_client.py](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/backend/app/verification/telegram_client.py): `TelegramBotClient`, `TelegramUpdateDeduplicator`, `TelegramPollingRunner`, `429 Retry-After` retries, bounded media download, token scrubbing, **and `httpx`/`httpcore` INFO-log suppression** (preventing `/bot<TOKEN>/` URL leakage).
  - [bot_adapters.py](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/backend/app/verification/bot_adapters.py): Unicode `_detect_script_language()` for automatic Telugu/Hindi reply detection when citizens forward non-English messages without `/verify_te` or `/verify_hi`.
  - [verify.py](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/backend/app/api/routes/verify.py), [api.py](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/backend/app/schemas/api.py), [config.py](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/backend/app/core/config.py), [backend/.env.example](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/backend/.env.example), [.gitignore](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/.gitignore).
- **Fixtures, Tests & Docs:**
  - 6 real EN/TE/HI PNG fixtures in `backend/tests/fixtures/ocr/`.
  - Expanded [test_r1_complete.py](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/backend/tests/test_r1_complete.py) (`8` comprehensive R1 tests).
  - Updated [README.md](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/README.md) and [DEMO_CHECKLIST.md](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/DEMO_CHECKLIST.md).

---

## 4. Actual Measured Live Probe Output (`FastAPI :8029` + `next start :3029`)

- `GET /api/v1/ready` → `HTTP 200` (ready in `11878.5 ms`): `ocr_ready=true`, `ocr_engine="windows_winrt_ocr+tesseract"`, **`ocr_startup_ms=8037.42`**, `telegram_mode="disabled"`, `telegram_polling_active=false`
- `GET /verify` → `HTTP 200` (`2326.6 ms`)
- `GET /api/verify/ocr-status` → `HTTP 200` (`303.2 ms`), `supported_languages=["en-GB","en-US","eng","hin","tel"]`, `missing_languages=[]`
- `POST /api/verify` (text): EN fake `LIKELY_FAKE` (`risk=100`, `spans=3`, `504.6 ms`), EN genuine `LIKELY_GENUINE` (`risk=0`, `25.3 ms`), TE fake `LIKELY_FAKE` (`risk=100`, `spans=2`, `45.8 ms`), HI genuine `LIKELY_GENUINE` (`risk=0`, `21.2 ms`), EN unknown `UNKNOWN_NEEDS_REVIEW` (`risk=10`, `19.4 ms`)
- `POST /api/verify/screenshot` (OCR):
  - **FIRST** `en_fake_pmkisan.png`: `LIKELY_FAKE`, `risk=100`, `windows_winrt_ocr`, `ocr=58.12 ms`, **total `102.4 ms`**
  - **WARM** `en_genuine_pmkisan.png`: `LIKELY_GENUINE`, `risk=0`, `windows_winrt_ocr`, `ocr=17.07 ms`, **total `63.9 ms`**
  - **WARM** `te_fake_pmkisan.png`: `LIKELY_FAKE`, `risk=100`, `tesseract`, `ocr=531.6 ms`, **total `570.8 ms`**
  - **WARM** `te_genuine_pmkisan.png`: `LIKELY_GENUINE`, `risk=0`, `tesseract`, `ocr=463.27 ms`, **total `513.6 ms`**
  - **WARM** `hi_fake_pmkisan.png`: `LIKELY_FAKE`, `risk=100`, `tesseract`, `ocr=427.69 ms`, **total `486.6 ms`**
  - **WARM** `hi_genuine_pmkisan.png`: `LIKELY_GENUINE`, `risk=0`, `tesseract`, `ocr=446.14 ms`, **total `522.1 ms`**

---

## 5. How to Enable Live Telegram for Judge Demo (2 Env Vars, Zero HTTPS)

```powershell
# 1. Create a bot via @BotFather on Telegram and copy its token
# 2. Set in terminal (never commit tokens):
$env:TELEGRAM_MODE = "polling"
$env:TELEGRAM_BOT_TOKEN = "<your-botfather-token>"
# 3. Start FastAPI and wait for GET /api/v1/ready (telegram_polling_active: true)
# 4. Forward EN, TE, or HI text messages or screenshots to your bot!
```

---

## 6. Final Honest Verdict

### **PARTIALLY PASS** (All Local R1 Requirements **PASS** — Strong Live-Demo Ready)

Every technical R1 requirement that can run locally without external credentials now genuinely **PASSES** with measured live proof: startup-prewarmed English WinRT OCR (`102.4 ms` first request after READY, `17.07 ms` warm OCR), real Telugu & Hindi Tesseract OCR (`486.6–570.8 ms` total end-to-end, `0` silent English fallbacks), automatic EN/TE/HI script detection, full polling/webhook/retry/dedup Telegram client with token-leakage protection, `197 passed / 2 skipped` backend tests, `10/10` frontend Node tests, ESLint/TypeScript/Next.js build clean. **Only live `api.telegram.org` round-trip delivery** remains `PARTIAL` strictly because `TELEGRAM_BOT_TOKEN` is unset in this environment.
