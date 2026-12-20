# SchemeProof AI

**Discover. Verify. Qualify. Empower.**

Team Sakura (`HWA26-SXJW`), HackWithAditya 2026.

SchemeProof AI is an AI-assisted, deterministically verified Indian Government Scheme Discovery and Eligibility Assistant. It combines source-cited scheme registries, an auditable Python rule engine, and a DB-grounded EN/TE AI assistant with automatic offline fallback.

---

## 1. Key Features

- **Verified Scheme Registry (English & Telugu):** Stores Central and State welfare schemes with explicit scheme verification statuses (`VERIFIED`, `PARTIALLY_VERIFIED`, `UNVERIFIED`, `OUTDATED`), official portal links, access dates, and rule-level `VERIFIED` vs `NEEDS_REVIEW` markers.
- **Deterministic Eligibility Engine (`backend/app/eligibility/`):** Evaluates applicant inputs strictly through deterministic Python logic across all five outcomes (`ELIGIBLE`, `NOT_ELIGIBLE`, `POTENTIALLY_ELIGIBLE`, `INSUFFICIENT_INFORMATION`, `MANUAL_REVIEW`). Missing answers are never assumed, `NEEDS_REVIEW` rules never yield definitive `ELIGIBLE` results, and results always include a non-guarantee disclaimer.
- **DB-Grounded AI Assistant & Plain-Language Explanations (`backend/app/ai/`):** Explains schemes, benefits, required documents, and rules in English and Telugu strictly from database records, strips ungrounded citations, detects personal-eligibility queries and redirects them to the deterministic Eligibility Checker, and falls back automatically to an offline deterministic responder (`AI_PROVIDER=fallback`) with zero paid API dependency.
- **Civic GovTech Next.js Frontend (`frontend/`):** Landing page, searchable/filterable scheme discovery (`/schemes`), scheme detail pages with integrated explainer, eligibility checker, rules/documents/sources panels (`/schemes/[slug]`), dedicated AI assistant (`/assistant`), server-side BFF proxies (`/api/*`), and EN/తెలుగు language switching with honest English fallback notices.

---

## 2. Architecture & Data Flow

```text
Browser (Next.js 16 App Router, React 19, Tailwind CSS 4 — EN / తెలుగు / हिन्दी + TTS + 360px Mobile)
  ├── SSR Pages (/, /schemes, /schemes/[slug], /verify, /alerts, /assistant, /account, /admin)
  │     └── Server-side fetch via API_URL ───────────────────────────────────────────────┐
  └── Client Components (MessageVerifier, EligibilityChecker, PersonalizedDiscovery,    │
      FraudAlertsDashboard, VoiceSpeechControls, OnboardingModal, AdminDashboard)       │
        └── Next.js BFF Route Handlers (/api/*, no-store, HttpOnly JWT cookie)          │
                                                                                        ▼
FastAPI Backend (/api/v1/*)  [SecurityHeaders + BodyLimit + RateLimiter + AuditRedaction]
  ├── /health, /ready, /categories, /schemes, /schemes/{slug}  ──▶ SchemeService
  ├── /schemes/{slug}/eligibility, /schemes/recommend          ──▶ Deterministic EligibilityEngine (R3)
  ├── /verify, /verify/screenshot, /verify/telegram/webhook    ──▶ R1 Rules + R2 v2 Linear + OCR
  ├── /fraud-alerts/trends, /fraud-alerts/report               ──▶ Redacted Citizen Fraud Alerts
  ├── /assistant/status, /assistant/ask, /schemes/{slug}/explain ─▶ DB-Grounded AI + Fallback (M6)
  ├── /auth/*, /citizen/*                                      ──▶ Scrypt Auth + JWT Revocation (R4)
  └── /admin/* (ADMIN RBAC)                                    ──▶ Governance, Telemetry & Audit Logs
                                                                                        ▼
SQLAlchemy 2.x ORM + Alembic Migrations (0001..0006) ──▶ PostgreSQL (prod) / SQLite (dev-only)
```

### Technology Stack
- **Backend:** Python 3.12+ (tested locally on 3.14.6), FastAPI `0.168.0`, SQLAlchemy `2.1.10`, Pydantic Settings `2.16.4`, psycopg `3.3.10`, pytest `9.2.0`
- **Frontend:** Next.js `16.5.1` (App Router, Turbopack), React `19`, TypeScript (strict), Tailwind CSS `4`, ESLint `9`
- **Database:** PostgreSQL (production target via `DATABASE_URL` + Alembic migrations) & development-only SQLite bootstrap (`backend/.local_dev.db`)

---

## 3. Configuration Reference

| Variable | Used by | Default | Notes |
|---|---|---|---|
| `DATABASE_URL` | backend | none | PostgreSQL URL (`postgresql+psycopg://...`) in production; SQLite permitted in `APP_ENV=development` only. |
| `APP_ENV` | backend | `development` | `development` or `production`. Rejects `*` CORS and SQLite in `production`. |
| `CORS_ORIGINS` | backend | `http://localhost:3000` | Comma-separated origin allowlist. |
| `AI_PROVIDER` | backend | `fallback` | `fallback`, `ollama`, `openai_compatible`, or `gemini`. |
| `AI_MODEL` | backend | provider default | Optional model override (e.g. `llama3.2`, `llama-3.1-8b-instant`, `gemini-2.0-flash`). |
| `AI_BASE_URL` | backend | provider default | Optional `http(s)://` endpoint (required for `openai_compatible`, e.g. Groq/OpenRouter). |
| `AI_API_KEY` | backend | none | Stored via `SecretStr` server-side only; never exposed to browser or logs. |
| `AI_TIMEOUT_SECONDS` | backend | `12.0` | Valid range `1.0`–`60.0` seconds before automatic fallback. |
| `OCR_ENGINE` | backend | `auto` | `auto`, `tesseract`, `windows_ocr`, or `disabled`. |
| `OCR_TESSERACT_CMD` | backend | `tesseract` | Path/command for Tesseract CLI (recommended with `eng`, `tel`, `hin` packs). |
| `OCR_TIMEOUT_SECONDS` | backend | `15.0` | Timeout per screenshot OCR request (`2.0`–`60.0` seconds). |
| `MAX_SCREENSHOT_UPLOAD_BYTES` | backend | `5242880` | Max decoded PNG/JPEG/WebP upload size (5 MB; route-scoped only to `/api/v1/verify/screenshot`). |
| `API_PROTECTED_RATE_LIMIT` | backend | `60` | Per-minute limit on `/auth/me`, `/auth/logout`, and `/admin/*`. |
| `VERIFY_RATE_LIMIT` | backend | `120` | Per-window limit on `/verify`, `/verify/screenshot`, and `/verify/telegram/webhook`. |
| `TELEGRAM_BOT_TOKEN` | backend | none | Optional `SecretStr`; enables `POST /api/v1/verify/telegram/webhook` when paired with webhook secret. |
| `TELEGRAM_WEBHOOK_SECRET` | backend | none | Optional `SecretStr` checked via `X-Telegram-Bot-Api-Secret-Token` (`hmac.compare_digest`). |
| `API_URL` | frontend (server) | `http://localhost:8000` | Server-side Next.js target for FastAPI. Never exposed via `NEXT_PUBLIC_*`. |

Never commit `.env` files. Only `.env.example` and `backend/.env.example` belong in Git.

---

## 4. Windows PowerShell Local Setup & Startup

PowerShell blocks `Activate.ps1` and `npm.ps1` under default execution policies. Always invoke `.\.venv\Scripts\python.exe` and `npm.cmd` directly.

### Option A: Development-Only SQLite Setup (No Docker or PostgreSQL Required)
1. **Create backend virtual environment & install dev dependencies (first time only):**
   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
   ```
2. **Bootstrap and idempotently seed `backend/.local_dev.db`:**
   ```powershell
   cd backend
   .\.venv\Scripts\python.exe -m app.db.bootstrap_sqlite
   ```
   `app.db.bootstrap_sqlite` rejects `APP_ENV=production`, creates missing tables safely, preserves existing rows, and seeds the verified categories (`8`) and official Central/AP schemes (`21` total).

Or run the one-command Windows PowerShell bootstrap & startup scripts from the repository root:

```powershell
.\scripts\setup-dev.cmd
.\scripts\start-dev.cmd
```
3. **Start FastAPI (Terminal 1):**
   ```powershell
   cd backend
   $env:APP_ENV = "development"
   $dbPath = (Resolve-Path .\.local_dev.db).Path -replace '\\', '/'
   $env:DATABASE_URL = "sqlite+pysqlite:///$dbPath"
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
4. **Install & start Next.js frontend (Terminal 2):**
   ```powershell
   cd frontend
   npm.cmd ci
   $env:API_URL = "http://127.0.0.1:8000"
   npm.cmd run dev
   ```
   Open `http://localhost:3000` (API interactive docs: `http://127.0.0.1:8000/docs`).

### Option B: PostgreSQL & Alembic Migrations
When `DATABASE_URL` points to a running PostgreSQL server and `alembic` is installed:

```powershell
cd backend
Copy-Item .env.example .env    # set DATABASE_URL to your PostgreSQL instance
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.db.seed
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
```

Offline PostgreSQL DDL preview (`--sql`):

```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head --sql
```

### Option C: Docker Compose
```powershell
Copy-Item .env.example .env    # set alphanumeric POSTGRES_PASSWORD
docker compose up --build
```

---

## 5. REST API & BFF Endpoint Reference

All FastAPI routes live under `/api/v1` and return `{"success": true, "data": ...}` or `{"success": false, "error": {"code", "message", "details"}}`. All `POST` endpoints set `Cache-Control: no-store`.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/health` | API and database health check (`200` up, `503` DB down; includes `ocr_ready`/`ocr_startup_ms` when prewarmed) |
| `GET` | `/api/v1/ready` | Strict readiness probe (`200` only when DB is up AND OCR worker is prewarmed or disabled; `503` otherwise) |
| `GET` | `/api/v1/categories` | List scheme categories (`en`/`te`) with scheme counts |
| `GET` | `/api/v1/schemes` | Filter/search/paginate schemes (`category`, `government_level`, `state_code`, `verification_status`, `active_only`, `search`, `limit`, `offset`) |
| `GET` | `/api/v1/schemes/{slug}` | Full scheme details, `required_fields`, official `sources`, `eligibility_rules`, `required_documents` |
| `POST` | `/api/v1/schemes/{slug}/eligibility` | Deterministic eligibility evaluation (sanitized explanations, no raw `applicant_value` exposed) |
| `GET` | `/api/v1/assistant/status` | Safe assistant availability & mode metadata (no keys or upstream URLs) |
| `POST` | `/api/v1/assistant/ask` | DB-grounded scheme Q&A (`question` 3–500 chars, optional `scheme_slug`, `language`: `en`\|`te`) with eligibility redirect |
| `POST` | `/api/v1/schemes/{slug}/explain` | Plain-language DB-grounded scheme breakdown (`focus`: `overview`\|`benefits`\|`documents`\|`rules`, `language`: `en`\|`te`) |
| `POST` | `/api/v1/verify` | Verify forwarded WhatsApp/Telegram/OCR scheme messages (`en`\|`te`\|`hi`) offline against DB records, official URLs, risk scoring, highlight spans, and fraud/claim indicators |
| `GET` | `/api/v1/verify/ocr/status` | Report active OCR engine (`windows_winrt_ocr+tesseract` / `windows_winrt_ocr` / `tesseract` / `unavailable`), `ocr_ready`, `startup_prewarm_ms`, `missing_languages`, supported formats, languages, and max upload bytes |
| `POST` | `/api/v1/verify/screenshot` | Validate PNG/JPEG/WebP screenshot, extract text in-memory, strip chat UI chrome, redact PII, and verify via the shared R1/R2 engine (`json` base64, raw `image/*`, or `multipart/form-data`) |
| `POST` | `/api/v1/verify/telegram/webhook` | Optional secret-token-protected Telegram webhook adapter (`503` unconfigured, `403` bad token; deduplicates `update_id`; sends live Bot API replies only when `TELEGRAM_MODE=webhook`) |
| `POST` | `/api/v1/auth/register` | Register a standard `CITIZEN` account (`scrypt` password hashing, rate-limited) |
| `POST` | `/api/v1/auth/login` | Authenticate by username or email, enforce brute-force limits, issue signed HS256 JWT |
| `GET` | `/api/v1/auth/me` | Return authenticated user profile (no `password_hash`, `Cache-Control: no-store`) |
| `POST` | `/api/v1/auth/logout` | Revoke active JWT `jti` server-side (`401` on subsequent reuse) |
| `GET` | `/api/v1/admin/overview` | `ADMIN`-only user/scheme/audit governance metrics |
| `GET` | `/api/v1/admin/users` | `ADMIN`-only paginated user listing |
| `PATCH` | `/api/v1/admin/users/{user_id}/status` | `ADMIN`-only user enable/disable (blocks self-deactivation, writes audit log) |
| `PATCH` | `/api/v1/admin/schemes/{slug}/verification` | `ADMIN`-only scheme verification update & audit log recording |
| `GET` | `/api/v1/admin/audit-logs` | `ADMIN`-only paginated administrator audit trail |

### Forwarded Message Verification (`POST /api/v1/verify`, R1 + R2 + OCR + Bot Adapters)
`verify_forwarded_message(...)` in `backend/app/verification/` is shared so FastAPI, screenshot OCR pipelines, and Telegram/WhatsApp adapters invoke the exact same offline verifier (sub-second local text execution, zero external AI calls):

- **Verdicts & Evidence Transparency:** `LIKELY_GENUINE`, `MISLEADING`, `LIKELY_FAKE`, `UNKNOWN_NEEDS_REVIEW` paired with additive `risk_score` (`0–100`, explicitly distinguished from scam probability), `confidence_level` (`HIGH`/`MEDIUM`/`LOW`), `risk_breakdown`, `basis_note`, exact `highlight_spans` referencing PII-redacted `analyzed_text`, `claim_checks`, `urls`, `official_sources`, and `classifier_assessment`.
- **R1 Deterministic Signals (EN / TE / HI):** official `.gov.in` / DB-matched portal URLs, suspicious/lookalike/typosquat/shortened/`.apk` domains, negation-aware anti-scam advisory handling, Indian currency/unit parsing (`₹`, lakh, crore, `k`, TE/HI units), frequency & scope comparison, and PII redaction across Aadhaar, mobile numbers, accounts, and OTP/PIN/CVV codes. Insufficient evidence always returns `UNKNOWN_NEEDS_REVIEW`.
- **Screenshot OCR (`backend/app/verification/ocr_pipeline.py`):** Validates PNG/JPEG/WebP magic bytes, dimensions, and size in pure Python; strips WhatsApp/Telegram UI chrome and repairs OCR-broken URLs/keywords while keeping PII-redacted raw and normalized text separate.
  - **Hybrid Multilingual Routing (`CompositeMultilingualOcrEngine`):** Routes English (`en`) to a persistent, prewarmed `WindowsWinRtOcrEngine` worker (eliminating per-request cold start) and Telugu/Hindi (`te`/`hi`) to `TesseractCliOcrEngine` (`tel`/`hin`). If a requested script pack is missing, the API returns HTTP `503` (`OcrLanguageUnsupportedError`) instead of silently falling back to English-only OCR.
  - **Startup Prewarming (`OCR_PREWARM_ON_STARTUP=true`):** FastAPI lifespan prewarms the persistent Windows WinRT worker before `GET /api/v1/ready` reports `200`, keeping the first English screenshot request after READY under 5 seconds (startup prewarm time is exposed transparently in `ocr_startup_ms`).
  - **Windows Tesseract + EN/TE/HI Setup (free & open source):**
    1. Install Tesseract OCR (`winget install --id UB-Mannheim.TesseractOCR -e`).
    2. Download official `tessdata_fast` packs (`eng.traineddata`, `tel.traineddata`, `hin.traineddata`) from `https://github.com/tesseract-ocr/tessdata_fast` into `backend/.tessdata/` (gitignored; override via `OCR_TESSDATA_DIR`).
    3. Verify with `tesseract.exe --tessdata-dir backend\.tessdata --list-langs` (should list `eng`, `hin`, `tel`).
- **Telegram & WhatsApp Adapters (`backend/app/verification/bot_adapters.py`, `backend/app/verification/telegram_client.py`):** Shared EN/TE/HI reply formatters (`handle_telegram_update`, `handle_whatsapp_payload`) supporting `/start`, `/help`, text verification, and screenshot/image OCR verification with duplicate `update_id` suppression, `429 Retry-After` retries, bounded media downloads, and token-scrubbed logging.
  - **Telegram Modes (`TELEGRAM_MODE`):**
    - `disabled` (default): Zero outbound HTTP calls; local webhook/simulator tests work completely offline.
    - `polling` (local hackathon demo, **no HTTPS required**): Runs `TelegramPollingRunner` in the FastAPI lifespan using `TELEGRAM_BOT_TOKEN`, `TELEGRAM_POLL_TIMEOUT_SECONDS`, `TELEGRAM_POLL_INTERVAL_SECONDS`, and optional `TELEGRAM_API_BASE_URL`.
    - `webhook` (public HTTPS deployment): Uses `POST /api/v1/verify/telegram/webhook` with `TELEGRAM_BOT_TOKEN` and `TELEGRAM_WEBHOOK_SECRET` (`X-Telegram-Bot-Api-Secret-Token`).
  - **Real Telegram Bot Quickstart (Local Polling, Windows PowerShell):**
    1. Message `@BotFather` on Telegram and create a bot to obtain `TELEGRAM_BOT_TOKEN`.
    2. Set environment variables (never commit secrets):
       ```powershell
       $env:TELEGRAM_MODE = "polling"
       $env:TELEGRAM_BOT_TOKEN = "<your-botfather-token>"
       ```
    3. Start FastAPI and wait for `GET /api/v1/ready` (`telegram_polling_active: true`), then send text or screenshots in English, Telugu, or Hindi to your bot.
  - **Real Telegram Webhook Setup (Public HTTPS):** Generate `TELEGRAM_WEBHOOK_SECRET` (`python -c "import secrets; print(secrets.token_urlsafe(32))"`), set `TELEGRAM_MODE=webhook`, `TELEGRAM_BOT_TOKEN`, and `TELEGRAM_WEBHOOK_SECRET`, and call `https://api.telegram.org/bot<TOKEN>/setWebhook?url=https://<YOUR_DOMAIN>/api/v1/verify/telegram/webhook&secret_token=<SECRET>`.
  - **Integration honesty note:** Live outbound delivery to `api.telegram.org` requires supplying a real `TELEGRAM_BOT_TOKEN`; without a token configured, SchemeProof AI keeps `TELEGRAM_MODE=disabled` and verifies polling/webhook flows via mock HTTP transports.
- **R2 Explainable Fake Detection (`backend/app/verification/classifier.py`):**
  - Pure-Python Multinomial Naive Bayes trained strictly on the stratified 80% split (`336` messages, `seed=42`) of `backend/app/verification/data/labeled_messages.json` over EN/TE/HI unigrams, bigrams, and optional R1 structural signal tokens (`use_r1_signals`). Never overrides DB checks to grant `LIKELY_GENUINE`.
- **Expanded Curated Dataset (`420` unique messages, `backend/app/verification/data/labeled_messages.json`, `v2.0.0`):**
  - Balanced across `LIKELY_GENUINE` (140), `MISLEADING` (140), and `LIKELY_FAKE` (140) covering **all 21 seeded schemes** in English (284), Telugu incl. Tenglish (92), and Hindi incl. Hinglish (44).
  - Strictly separates 3 provenance classes: `VERIFIED_OFFICIAL_EXCERPT` (68 grounded directly in seeded official portals), `MANUALLY_AUTHORED` (20 citizen anti-scam advisories/reminders), and `SYNTHETIC_ADVERSARIAL` (332 constructed misleading/fake/OCR-noise/zero-width/code-mixed test cases). **Real-world field accuracy must not be claimed solely from synthetic or manually authored evaluation splits.**
- **Held-Out 20% Test (`n = 84`) & 5-Fold Stratified CV ([r2_evaluation_report.md](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/backend/docs/r2_evaluation_report.md)):**
  - `R1 Deterministic Rules Only`: Accuracy `0.8810`, Macro Precision `0.9314`, Macro Recall `0.8810`, Macro F1 `0.8932` (`9.457 ms` avg latency).
  - `R2 Lexical-Only Naive Bayes`: Accuracy `0.8690`, Macro Precision `0.8724`, Macro Recall `0.8691`, Macro F1 `0.8670` (`0.149 ms` avg latency).
  - `R2 Hybrid-Feature Naive Bayes`: Accuracy `0.9286`, Macro Precision `0.9281`, Macro Recall `0.9286`, Macro F1 `0.9282` (`9.694 ms` avg latency).
  - `R2 Full Hybrid Verifier`: Accuracy `0.8929`, Macro Precision `0.9333`, Macro Recall `0.8929`, Macro F1 `0.8991` (`66.119 ms` avg latency; `28/28` genuine precision/recall, `28/28` fake recall, `7` misleading escalated to `LIKELY_FAKE`, `2` conservatively abstained to `UNKNOWN_NEEDS_REVIEW`).
  - `5-Fold Stratified CV`: Lexical-Only `0.9350 ± 0.0058` Macro F1 vs Hybrid-Feature `0.9833 ± 0.0122` Macro F1.
- **Reproduce Evaluation Report (Windows PowerShell):**
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m app.verification.evaluator --write-report
  ```
- **Example request (Windows PowerShell):**
  ```powershell
  $payload = @{
    message = "PM-KISAN gives Rs 15,000 today! Pay Rs 250 fee at http://pmkisan-free.xyz"
    channel = "WHATSAPP"
    language = "en"
  } | ConvertTo-Json
  Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/v1/verify" -ContentType "application/json" -Body $payload
  ```

### Next.js Server-Side BFF Proxies
- `POST /api/verify` -> `/api/v1/verify` (message scam/claim verification, native `en`/`te`/`hi`, `Cache-Control: no-store`)
- `GET /api/verify/ocr-status` -> `/api/v1/verify/ocr/status` (OCR engine capability metadata, `Cache-Control: no-store`)
- `POST /api/verify/screenshot` -> `/api/v1/verify/screenshot` (base64 screenshot OCR verification, `Cache-Control: no-store`)
- `POST /api/schemes/[slug]/eligibility` -> `/api/v1/schemes/{slug}/eligibility`
- `POST /api/schemes/[slug]/explain` -> `/api/v1/schemes/{slug}/explain`
- `POST /api/assistant/ask` -> `/api/v1/assistant/ask`
- `POST /api/auth/register`, `POST /api/auth/login` (sets `HttpOnly`, `SameSite=Lax` cookie; never exposes raw JWT to browser JS), `GET /api/auth/me`, `POST /api/auth/logout`
- `GET/PATCH /api/admin/*` -> forwards session Bearer token to FastAPI `ADMIN`-only routes

### Error Status Codes
- `401` (`unauthorized`): missing, expired, malformed, or revoked token, or invalid login credentials
- `403` (`forbidden`): authenticated user lacks required backend role (`CITIZEN` blocked from `/api/v1/admin/*`)
- `404` (`not_found`): unknown route, user, or scheme `slug`
- `405` (`method_not_allowed`): unsupported HTTP method
- `409` (`conflict`): duplicate username or email on registration
- `413` (`payload_too_large`): request body exceeds `MAX_REQUEST_BODY_BYTES`
- `422` (`validation_error`): invalid query/body schema, weak password, role-escalation extra field, or applicant validation error (never echoes raw input)
- `429` (`too_many_requests`): sliding-window login/API rate limit exceeded (`Retry-After` header set)
- `503` (`service_unavailable` / `backend_unavailable`): database or upstream service unreachable
- `500` (`internal_error`): unexpected internal/database query error (generic message only)

---

## 6. AI Provider Options & Offline Fallback

`AI_PROVIDER` defaults to `fallback`, so the platform is 100% functional with **$0 cost and zero API keys**.

1. **`fallback` (Default):** Deterministic DB-grounded responses and plain-language explanations with zero outbound network requests.
2. **`ollama` (Free Local LLM):** Open-source local inference (`AI_BASE_URL=http://localhost:11434`, `AI_MODEL=llama3.2`).
3. **`openai_compatible` (Free Cloud Tier):** Works with Groq or OpenRouter free tiers (`AI_BASE_URL`, `AI_API_KEY`, `AI_MODEL`).
4. **`gemini` (Optional Google AI Studio Free Tier):** REST `x-goog-api-key` header auth (`AI_API_KEY`, `AI_MODEL=gemini-2.0-flash`). Note: Gemini Pro consumer subscriptions are separate from Google AI Studio API access.

Whenever any external provider is unconfigured, times out, returns HTTP errors (`429`/`5xx`), emits malformed JSON, or attempts an unsafe eligibility claim, the backend automatically falls back to `GroundedFallbackProvider` and sets `fallback_notice`.

---

## 7. Security, Privacy & Anti-Hallucination Safeguards

- **AI Never Decides Eligibility:** EN/TE personal-eligibility queries are intercepted pre-LLM (`mode="ELIGIBILITY_REDIRECT"`) and routed to `/schemes/{slug}`'s deterministic Python engine. Post-LLM output filtering rejects any response claiming personal eligibility or guaranteed approval.
- **Closed-World Grounding & Citation Filtering:** Prompts isolate `<CITIZEN_QUESTION>` as untrusted data and restrict answers to serialized DB records; fabricated `source_key` citations are stripped deterministically.
- **Explicit `VERIFIED` vs `NEEDS_REVIEW` Separation:** Central schemes with verified statutory rules (e.g., PM-KISAN, PMJDY, PMJJBY, PMSBY, APY, SSY, PM SVANidhi, PM Vishwakarma, MUDRA, PM Surya Ghar, MGNREGA, SCSS) carry `VERIFIED` status, while schemes with pending Government Order or sub-category rules (PM Ujjwala Yojana and all 8 Andhra Pradesh state schemes) carry `PARTIALLY_VERIFIED` status with `NEEDS_REVIEW` rules omitted from automated approvals.
- **Zero Secrets / Zero Applicant PII in URLs or Logs:** API keys use `SecretStr`, `POST` endpoints set `Cache-Control: no-store`, applicant fields are never placed in query strings, sensitive values (e.g. pension/income amounts) are redacted in explanations, and CORS rejects `*` in `production`.

### Eligibility Assistant Catalog, UI & Telugu TTS (R3)
- **21 Government Schemes across 8 Categories:** `13` Central schemes (`12 VERIFIED`, `1 PARTIALLY_VERIFIED` PMUY) and `8` Andhra Pradesh state schemes (all `PARTIALLY_VERIFIED` with `NEEDS_REVIEW` rules explicitly flagged pending full G.O. text verification).
- **Step-by-Step Citizen Checker & Rich Assessment Result:** [EligibilityChecker.tsx](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/frontend/src/components/eligibility/EligibilityChecker.tsx) offers guided **Step-by-Step** question flow (default for multi-question schemes) alongside an **All Questions** view, privacy warnings, and explicit `"Not provided"` handling. [EligibilityResult.tsx](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/frontend/src/components/eligibility/EligibilityResult.tsx) displays outcome, definitiveness, `last_verified_at` date, official portal URL, benefits summary, required documents, rule-by-rule explanations, and official sources.
- **Browser-Native Telugu Text-to-Speech (`$0` / Zero Paid APIs):** [teluguTts.ts](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/frontend/src/lib/teluguTts.ts) and [TeluguSpeechControls.tsx](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/frontend/src/components/eligibility/TeluguSpeechControls.tsx) speak eligibility outcomes in Telugu via Web Speech `window.speechSynthesis` (preferring installed `te-*` voices, supporting Listen / Replay / Stop, and providing an explicit fallback notice + readable Telugu transcript when a Telugu OS/browser voice is absent).
- **Citizen Benchmark (`26` Synthetic Profiles, [r3_eligibility_evaluation_report.md](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/backend/docs/r3_eligibility_evaluation_report.md)):**
  - `26 / 26` (`1.0000` accuracy, `10.906 ms` avg latency) covering `ELIGIBLE` (`10`), `NOT_ELIGIBLE` (`6`), `POTENTIALLY_ELIGIBLE` (`4`), `INSUFFICIENT_INFORMATION` (`3`), and `MANUAL_REVIEW` (`3`).
  - Reproduce in Windows PowerShell:
    ```powershell
    cd backend
    .\.venv\Scripts\python.exe -m app.eligibility.benchmark --write-report
    ```

### Role-Based Access Control & Security (R4)
- **Password Hashing & Token Security:** Uses stdlib `hashlib.scrypt` (`n=16384, r=8, p=1`) with per-user 16-byte random salts, constant-time `hmac.compare_digest` verification, dummy hash timing equalization, signed HS256 JWTs (`AUTH_SECRET_KEY` required `>= 32` chars in `production`), and server-side logout token revocation (`jti`).
- **Backend-Enforced RBAC:** Supports `CITIZEN` (default for self-registration; extra `role` fields rejected `422`) and `ADMIN`. All `/api/v1/admin/*` routes enforce `require_admin` (`401` unauthenticated, `403` citizen).
- **Rate Limiting, Headers & Request Bounds:** Sliding-window `InMemoryRateLimiter` (`429` + `Retry-After`) protects `/auth/register`, `/auth/login` (by IP and normalized identifier), `/auth/me`, `/auth/logout`, and `/admin/*`. `RequestSizeLimitMiddleware` enforces `MAX_REQUEST_BODY_BYTES` (`413`), and `SecurityHeadersMiddleware` attaches `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: no-referrer`.
- **Admin Audit Log (`admin_audit_logs`):** Records `admin_user_id`, `action`, `target_type`, `target_id`, sanitized `summary`, and UTC `created_at` without ever recording passwords, tokens, or citizen eligibility answers.
- **Database Schema & Migrations:** Additive SQLAlchemy models (`users`, `admin_audit_logs`, `revoked_tokens` for restart-safe JWT logout revocation) and dialect-safe migration chain under `backend/migrations/versions/` (`0001_initial_scheme_schema` -> `0002_add_users_and_audit_logs` -> `0003_add_revoked_tokens`, renamed from `backend/alembic/` to prevent import shadowing of the `alembic` package) preserve all 21 existing scheme records on SQLite and PostgreSQL.
- **Audit Log PII Redaction & Verification Rate Limiting:** Admin audit summaries pass through `redact_sensitive_text()` (redacting Aadhaar, phone, account, and OTP/PIN codes in review notes), and `/api/v1/verify`, `/api/v1/verify/screenshot`, and `/api/v1/verify/telegram/webhook` enforce `VERIFY_RATE_LIMIT` (`429` + `Retry-After`).
- **Initial Admin Creation (Windows PowerShell — never hardcode credentials):**
  ```powershell
  cd backend
  $env:INITIAL_ADMIN_USERNAME="scheme_admin"
  $env:INITIAL_ADMIN_EMAIL="admin@example.gov.in"
  $env:INITIAL_ADMIN_PASSWORD="ReplaceWithStrongPassword123!"
  .\.venv\Scripts\python.exe -m app.db.create_admin --sqlite-path .\.local_dev.db
  ```
- **Frontend Auth & Admin Console:** `/login`, `/register`, session-aware [Navbar.tsx](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/frontend/src/components/layout/Navbar.tsx), and `/admin` ([AdminDashboard.tsx](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/frontend/src/components/admin/AdminDashboard.tsx)) store session tokens strictly in `HttpOnly` cookies via Next.js BFF proxies and surface backend `401`/`403` enforcement transparently.

### Multilingual Accessibility, Voice TTS & Onboarding (R5)
- **Full English / Telugu / Hindi UI (`en` | `te` | `hi`):** Centralized translation dictionary in [i18n.ts](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/frontend/src/lib/i18n.ts) paired with [LanguageProvider.tsx](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/frontend/src/components/i18n/LanguageProvider.tsx) and the `EN | తెలుగు | हिन्दी` switcher in [Navbar.tsx](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/frontend/src/components/layout/Navbar.tsx) translates navigation, Home, Scheme Discovery, Scheme Details, Eligibility Checker, Message Verification (`/verify`), AI Assistant, Auth, Admin Governance Console, forms, badges, and errors without full page reloads (`toApiLanguage()` preserves existing `en`/`te` backend contracts while surfacing a transparent fallback notice for scheme fields stored only in English/Telugu).
- **Browser-Native Multilingual Voice Accessibility (`$0` / Zero Paid APIs):** [speechTts.ts](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/frontend/src/lib/speechTts.ts) and [VoiceSpeechControls.tsx](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/frontend/src/components/ui/VoiceSpeechControls.tsx) extend Web Speech `window.speechSynthesis` across **English (`en-IN`)**, **Telugu (`te-IN`)**, and **Hindi (`hi-IN`)** on Eligibility Results, Message Verification verdicts, Fraud Alerts, and AI Assistant answers—with **Listen**, **Pause / Resume**, **Replay / Restart**, **Stop**, voice-language switching, explicit unavailable-voice notices, and toggleable readable transcripts.
- **Accessible 5-Step Citizen Onboarding:** [onboarding.ts](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/frontend/src/lib/onboarding.ts) and [OnboardingModal.tsx](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/frontend/src/components/onboarding/OnboardingModal.tsx) guide first-time citizens through (1) selecting a language, (2) verifying suspicious messages & screenshots, (3) checking scheme eligibility, (4) understanding results & safety warnings, and (5) using voice output (`Next`, `Back`, `Skip`, `Finish`, keyboard `Escape` close, replayable anytime via `Guide` in the Navbar, persisted in `localStorage`).
- **Responsive Mobile (360px+) & WCAG Safeguards:** [globals.css](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/frontend/src/app/globals.css) and [layout.tsx](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/frontend/src/app/layout.tsx) provide a multilingual skip-to-main-content link, `overflow-x: clip` zero-overflow protection down to 360px width, high-contrast `:focus-visible` rings, `prefers-reduced-motion` support, accessible ARIA dialog/live/region landmarks, scrollable mobile admin tables, and `>= 40px` touch targets.

---

## 8. Testing, Coverage & Performance Commands

```powershell
# One-command full setup & startup (from repository root)
.\scripts\setup-dev.cmd
.\scripts\start-dev.cmd

# One-command full backend + coverage + benchmark + frontend verification
.\scripts\test-all.cmd

# Backend full suite (includes AST migration-chain checks and NFR E2E integration flow)
cd backend
.\.venv\Scripts\python.exe -m pytest -v

# Backend statement coverage (Python stdlib trace + AST, threshold >= 60%)
cd backend
.\.venv\Scripts\python.exe scripts\measure_coverage.py --min-coverage 60

# NFR latency benchmark (min / median / p95 / max ms, asserts p95 < 5000 ms)
cd backend
.\.venv\Scripts\python.exe scripts\benchmark_performance.py

# Frontend R5 i18n/TTS/E2E, Phase 5 verification UI, and Admin dashboard tests (Node.js 24)
cd frontend
node --test tests/r5_accessibility_i18n.test.ts tests/phase5_verification_ui.test.ts tests/admin_dashboard.test.ts

# Frontend static checks and production build
cd frontend
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run build
```

### Troubleshooting (Windows)
- **PowerShell blocks `Activate.ps1` / `npm.ps1`:** Always call `.\.venv\Scripts\python.exe` and `npm.cmd` directly.
- **OneDrive `.next` lock during `npm.cmd run build` (`EPERM`):** Clear `frontend\.next` first:
  `attrib -R "frontend\.next\*" /S /D 2>$null; Remove-Item "frontend\.next" -Recurse -Force`
- **No Telugu/Hindi TTS voice heard:** Web Speech API uses OS/browser-installed voices (`te-IN`, `hi-IN`). When absent, SchemeProof AI automatically displays a fallback notice and readable transcript in the selected language.
- **SQLite database missing tables after pull:** Re-run `cd backend; .\.venv\Scripts\python.exe -m app.db.bootstrap_sqlite` (additive and idempotent).

---

## 9. HackWithAditya 2026 Demo Walkthrough

1. Open `http://localhost:3000`: show System Status (`API: Running`, `Database: Running`, `AI Assistant: Running (Grounded Offline Fallback)`), registered categories, and verified badges.
2. Toggle **EN / తెలుగు / हिन्दी** in the top navigation bar (and open **Guide** to replay the 5-step citizen onboarding) to demonstrate instant multilingual UI across Home, Discover Schemes, Verify Message (`/verify`), Eligibility Checker, and AI Assistant.
3. Visit `/schemes` and filter by `CENTRAL` (`PM-KISAN` — `Verified`) vs `STATE` (`AP Post-Matric Scholarships` — `Partially Verified`).
4. Open `/schemes/pm-kisan`: generate a **Plain-Language Scheme Explanation**, then test the **Deterministic Eligibility Checker** for `ELIGIBLE`, `NOT_ELIGIBLE`, `INSUFFICIENT_INFORMATION`, and self-declared exemption → `MANUAL_REVIEW`.
5. Open `/schemes/ap-post-matric-scholarship-rtf-mtf`: show the 8 visible `NEEDS_REVIEW` rules, submit `Domicile State = AP` to see `POTENTIALLY_ELIGIBLE` (1 passed, 8 `UNVERIFIED_RULE`), and ask `"Am I eligible for this scheme?"` in the embedded assistant to demonstrate automatic **Eligibility Checker Redirect**.
6. Visit `/assistant` and ask `"What are the income limits for Ayushman Bharat?"` to show honest closed-world refusal without hallucination, followed by `"What benefits does PM-KISAN provide?"` with cited official `.gov.in` sources.
7. Test **R4 RBAC & Security**: register a `CITIZEN` at `/register`, sign in at `/login`, visit `/admin` to verify HTTP `403` backend RBAC rejection for citizens, then sign in with the CLI-provisioned `ADMIN` account to manage user status, scheme verification status, and audit logs.

---

## 10. Known Limitations & Deployment Guidance

- **Offline tooling gaps:** `alembic` is not installed in the offline local venv (`tests/test_migrations.py` excluded during local runs, so migration `0002_add_users_and_audit_logs.py` is created and inspected but requires `alembic upgrade head` once Alembic/PostgreSQL are available), and Docker Desktop / live PostgreSQL runtime validation have not been executed on this machine.
- **In-memory security state:** Sliding-window rate limiter counters and server-side JWT `jti` revocation entries are stored in process memory (`app.state.rate_limiter` / in-memory set), so counters reset on server restart and are per-worker unless backed by Redis in multi-replica deployments.
- **Seeded scope & `NEEDS_REVIEW` boundaries:** `21` official schemes are seeded (`13` Central, `8` AP State). All `8` Andhra Pradesh schemes and `pm-ujjwala-yojana` remain `PARTIALLY_VERIFIED` with G.O./SECC rules marked `NEEDS_REVIEW`, so eligible applicants receive `POTENTIALLY_ELIGIBLE` rather than fabricated definitive approvals. Benchmark profiles (`citizen_test_profiles.json`) are synthetic test fixtures; OS/browser voice availability determines native English/Telugu/Hindi TTS playback; and Hindi scheme database translations fall back cleanly to English/Telugu source records with a visible fallback banner.
- **Production deployment:** Set `APP_ENV=production`, configure `DATABASE_URL` to PostgreSQL (SQLite is blocked in production), set `AUTH_SECRET_KEY` (>= 32 random chars), restrict `CORS_ORIGINS` to explicit HTTPS origins, run `alembic upgrade head`, `python -m app.db.seed`, and `python -m app.db.create_admin`, set server-side `API_URL` on Next.js, and configure `AI_PROVIDER` + `AI_API_KEY` only if an upstream LLM is desired.
