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
Browser (Next.js App Router, React 19, Tailwind CSS 4)
  ├── SSR Pages (/, /schemes, /schemes/[slug], /assistant)
  │     └── Server-side fetch via API_URL ──────────────────────┐
  └── Client Components (EligibilityChecker, SchemeAssistant,   │
      SchemeExplainer)                                          │
        └── POST /api/schemes/[slug]/eligibility                │
        └── POST /api/schemes/[slug]/explain                    │
        └── POST /api/assistant/ask                             │
              └── Next.js BFF Route Handlers (no-store, hides API_URL & keys)
                                                                ▼
FastAPI Backend (/api/v1/*)
  ├── /health, /categories, /schemes, /schemes/{slug}  ──▶ SchemeService ──▶ SQLAlchemy 2.x (PostgreSQL / dev SQLite)
  ├── /schemes/{slug}/eligibility                      ──▶ EligibilityService ──▶ Deterministic EligibilityEngine
  └── /assistant/status, /assistant/ask, /schemes/{slug}/explain
        └── AssistantService ──▶ DB ContextBuilder + EN/TE Guardrails
              ├── Personal eligibility intent or fallback mode ──▶ GroundedFallbackProvider (offline)
              └── Explicit LLM (Ollama / OpenAI-compatible / Gemini REST) ──▶ Post-validation + Auto Fallback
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
   `app.db.bootstrap_sqlite` rejects `APP_ENV=production`, creates missing tables safely, preserves existing rows, and seeds the verified categories and schemes (`pm-kisan` and `ap-post-matric-scholarship-rtf-mtf`).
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
| `GET` | `/api/v1/health` | API and database health check (`200` up, `503` DB down) |
| `GET` | `/api/v1/categories` | List scheme categories (`en`/`te`) with scheme counts |
| `GET` | `/api/v1/schemes` | Filter/search/paginate schemes (`category`, `government_level`, `state_code`, `verification_status`, `active_only`, `search`, `limit`, `offset`) |
| `GET` | `/api/v1/schemes/{slug}` | Full scheme details, `required_fields`, official `sources`, `eligibility_rules`, `required_documents` |
| `POST` | `/api/v1/schemes/{slug}/eligibility` | Deterministic eligibility evaluation (sanitized explanations, no raw `applicant_value` exposed) |
| `GET` | `/api/v1/assistant/status` | Safe assistant availability & mode metadata (no keys or upstream URLs) |
| `POST` | `/api/v1/assistant/ask` | DB-grounded scheme Q&A (`question` 3–500 chars, optional `scheme_slug`, `language`: `en`\|`te`) with eligibility redirect |
| `POST` | `/api/v1/schemes/{slug}/explain` | Plain-language DB-grounded scheme breakdown (`focus`: `overview`\|`benefits`\|`documents`\|`rules`, `language`: `en`\|`te`) |
| `POST` | `/api/v1/verify` | Verify forwarded WhatsApp/Telegram/OCR scheme messages offline against DB records, official URLs, and fraud/claim indicators |

### Forwarded Message Verification (`POST /api/v1/verify`, R1 + R2)
`verify_forwarded_message(...)` in `backend/app/verification/` is shared so FastAPI, future screenshot OCR pipelines, and messaging bots invoke the exact same offline verifier (sub-second local execution, zero external AI calls):

- **Verdicts:** `LIKELY_GENUINE`, `MISLEADING`, `LIKELY_FAKE`, `UNKNOWN_NEEDS_REVIEW`
- **R1 Deterministic Signals:** official `.gov.in` / DB-matched portal URLs, suspicious/lookalike/shortened/`.apk` domains, EN/TE scam & urgency phrases (fee/UPI demands, OTP/PIN harvesting, WhatsApp/Telegram agent PII requests, false exclusion overrides, chain-forward bait), and rupee/requirement claim comparison against DB records. Insufficient evidence always returns `UNKNOWN_NEEDS_REVIEW`.
- **R2 Explainable Fake Detection & Highlighting:**
  - Pure-Python Multinomial Naive Bayes classifier (`SchemeMessageClassifier` in `backend/app/verification/classifier.py`) trained strictly on the stratified 80% split (`192` messages, `seed=42`) of `backend/app/verification/data/labeled_messages.json` over EN/TE unigrams, bigrams, and R1 structural signal tokens. Never overrides DB checks to grant `LIKELY_GENUINE`.
  - Returns `highlighted_terms` (redacted matched suspicious phrases + classifier risk terms responsible for fake/misleading classifications) and `classifier_assessment` (`predicted_label`, `confidence`, `probabilities`, `top_risk_terms`, `train_sample_count`).
- **Curated Dataset (`240` unique messages, `backend/app/verification/data/labeled_messages.json`):**
  - Balanced across `LIKELY_GENUINE` (80), `MISLEADING` (80), and `LIKELY_FAKE` (80) in English (181) and Telugu (59).
  - Strictly distinguishes `VERIFIED_OFFICIAL_EXCERPT` (28 records adapted directly from official DB seed portals) from `SYNTHETIC_ADVERSARIAL` test records (212 synthetic scam/misleading/civic patterns). **Real-world detection accuracy is never claimed from synthetic test splits.**
- **Held-Out 20% Test Evaluation (`n = 48`, see [r2_evaluation_report.md](file:///c:/Users/surya/OneDrive/Pictures/Desktop/schemeproofai/backend/docs/r2_evaluation_report.md)):**
  - `R2 Naive Bayes Classifier`: Accuracy `0.9583`, Macro Precision `0.9596`, Macro Recall `0.9583`, Macro F1 `0.9583` (`0.967 ms` avg latency).
  - `R2 Hybrid Verifier`: Accuracy `0.9375`, Macro Precision `1.0000`, Macro Recall `0.9375`, Macro F1 `0.9655` (`22.239 ms` avg latency; 3 misleading examples conservatively routed to `UNKNOWN_NEEDS_REVIEW`).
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
- `POST /api/schemes/[slug]/eligibility` -> `/api/v1/schemes/{slug}/eligibility`
- `POST /api/schemes/[slug]/explain` -> `/api/v1/schemes/{slug}/explain`
- `POST /api/assistant/ask` -> `/api/v1/assistant/ask`

### Error Status Codes
- `404` (`not_found`): unknown route or unknown scheme `slug`
- `405` (`method_not_allowed`): unsupported HTTP method
- `422` (`validation_error`): invalid query/body schema or applicant domain validation error (no raw input echoed)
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

---

## 8. Testing Commands

```powershell
# Backend suite (migration-independent; excludes test_migrations.py when alembic is unavailable)
cd backend
.\.venv\Scripts\python.exe -m pytest -v --ignore=tests/test_migrations.py

# Full backend suite (once alembic is installed)
cd backend
.\.venv\Scripts\python.exe -m pytest -v

# Frontend static checks and production build
cd frontend
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run build
```

> **Windows OneDrive note:** If `npm.cmd run build` reports `EPERM: operation not permitted, rmdir '...\.next\...'` due to OneDrive locking `.next`, clear `frontend\.next` first:
> `attrib -R "frontend\.next\*" /S /D 2>$null; Remove-Item "frontend\.next" -Recurse -Force`

---

## 9. HackWithAditya 2026 Demo Walkthrough

1. Open `http://localhost:3000`: show System Status (`API: Running`, `Database: Running`, `AI Assistant: Running (Grounded Offline Fallback)`), registered categories, and verified badges.
2. Toggle **EN / తెలుగు** in the top navigation bar to demonstrate bilingual UI and Telugu scheme names.
3. Visit `/schemes` and filter by `CENTRAL` (`PM-KISAN` — `Verified`) vs `STATE` (`AP Post-Matric Scholarships` — `Partially Verified`).
4. Open `/schemes/pm-kisan`: generate a **Plain-Language Scheme Explanation**, then test the **Deterministic Eligibility Checker** for `ELIGIBLE`, `NOT_ELIGIBLE`, `INSUFFICIENT_INFORMATION`, and self-declared exemption → `MANUAL_REVIEW`.
5. Open `/schemes/ap-post-matric-scholarship-rtf-mtf`: show the 8 visible `NEEDS_REVIEW` rules, submit `Domicile State = AP` to see `POTENTIALLY_ELIGIBLE` (1 passed, 8 `UNVERIFIED_RULE`), and ask `"Am I eligible for this scheme?"` in the embedded assistant to demonstrate automatic **Eligibility Checker Redirect**.
6. Visit `/assistant` and ask `"What are the income limits for Ayushman Bharat?"` to show honest closed-world refusal without hallucination, followed by `"What benefits does PM-KISAN provide?"` with cited official `.gov.in` sources.

---

## 10. Known Limitations & Deployment Guidance

- **Offline tooling gaps:** `alembic` is not installed in the offline local venv (`tests/test_migrations.py` excluded during local runs), and Docker Desktop / live PostgreSQL runtime validation have not been executed on this machine.
- **Seeded scope & `NEEDS_REVIEW` boundaries:** `21` official schemes are seeded (`13` Central, `8` AP State). All `8` Andhra Pradesh schemes and `pm-ujjwala-yojana` remain `PARTIALLY_VERIFIED` with G.O./SECC rules marked `NEEDS_REVIEW`, so eligible applicants receive `POTENTIALLY_ELIGIBLE` rather than fabricated definitive approvals. Benchmark profiles (`citizen_test_profiles.json`) are synthetic test fixtures, and Telugu TTS voice quality depends on browser/OS Telugu voice packs.
- **Production deployment:** Set `APP_ENV=production`, configure `DATABASE_URL` to PostgreSQL (SQLite is blocked in production), restrict `CORS_ORIGINS` to explicit HTTPS origins, run `alembic upgrade head` and `python -m app.db.seed`, set server-side `API_URL` on Next.js, and configure `AI_PROVIDER` + `AI_API_KEY` only if an upstream LLM is desired.
