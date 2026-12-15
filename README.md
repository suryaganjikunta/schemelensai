# SchemeProof AI
Team Sakura (HWA26-SXJW), HackWithAditya 2026

## Phase 1: foundation
Next.js status page, FastAPI `/api/v1/health`, PostgreSQL, Docker Compose.

### API conventions
- Success: `{"success": true, "data": {...}}`
- Error: `{"success": false, "error": {"code": "...", "message": "...", "details": ...}}`
- `/api/v1/health` returns 200 when the database is reachable and 503 (with `data`) when it is not.

### Configuration
| Variable | Used by | Default | Notes |
|---|---|---|---|
| `DATABASE_URL` | backend | none | If unset, health reports the database as down. |
| `APP_ENV` | backend | `development` | `development` or `production`. |
| `CORS_ORIGINS` | backend | `http://localhost:3000` | Comma-separated. `*` is rejected in production. |
| `API_URL` | frontend (server side) | `http://localhost:8000` | Where the Next.js server calls the API. |

Never commit `.env` files. Only `.env.example` and `backend/.env.example` belong in Git.

## Start with Docker (needs Docker; first build needs internet)
Windows PowerShell:

    Copy-Item .env.example .env    # then change POSTGRES_PASSWORD (letters and numbers only)
    docker compose up --build

macOS/Linux:

    cp .env.example .env
    docker compose up --build

Web: http://localhost:3000. API docs: http://localhost:8000/docs

## Start without Docker
Requirements: Python 3.12+ (tested locally with 3.14), Node 22+ (tested with 24), and a local PostgreSQL if you want the database check to pass.

### Windows PowerShell
PowerShell may block `Activate.ps1` and `npm.ps1` because of the script execution policy. The commands below avoid both by calling `.venv\Scripts\python.exe` and `npm.cmd` directly.

Backend (first terminal):

    cd backend
    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
    Copy-Item .env.example .env    # then edit DATABASE_URL
    .\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000

Frontend (second terminal):

    cd frontend
    npm.cmd ci
    npm.cmd run dev

### macOS/Linux

    cd backend
    python3 -m venv .venv && . .venv/bin/activate
    pip install -r requirements-dev.txt
    cp .env.example .env    # then edit DATABASE_URL
    uvicorn app.main:app --port 8000
    # second terminal
    cd frontend && npm ci && npm run dev

## Dependencies
- `backend/requirements.txt`: runtime packages (used by the Docker image). Note: `alembic` is planned for M2/Docker once PyPI connectivity is available.
- `backend/requirements-dev.txt`: runtime plus test tools (`pytest`, `httpx`).

## Deterministic Eligibility Engine (M3)
Located in `backend/app/eligibility/`, the engine deterministically evaluates applicants against database-stored, source-backed scheme rules without hardcoding scheme logic or delegating decisions to an LLM.

### Architecture
- `validator.py`: validates `ApplicantData` domain constraints (finite numbers including nested values, non-negative amounts, `0-100` percentages, payload size limits) and detects declared-vs-document or cross-field conflicts.
- `loader.py`: loads and validates `LoadedScheme` / `LoadedRule` structures from SQLAlchemy ORM models (`load_scheme_by_slug`, `load_scheme_from_orm`) or seed schemas (`load_scheme_from_seed`), enforcing HTTP(S) URLs, cross-scheme source isolation, and deterministic ordering.
- `verification.py`: enforces scheme and rule verification gates (`VERIFIED`, `PARTIALLY_VERIFIED`, `UNVERIFIED`, `OUTDATED`, `NEEDS_REVIEW`).
- `evaluator.py`: evaluates generic operators (`EQ`, `NEQ`, `LT`, `LTE`, `GT`, `GTE`, `IN`, `NOT_IN`, `BETWEEN`, `EXISTS`, `CUSTOM`), rejects unrecognized constraint keys, handles empty collections safely, and requires verified evidence (`verified_exemptions` / `document_fields`) before applying statutory exemptions.
- `explanations.py`: generates rule-by-rule explanations with sanitized/redacted values, official source citations, English/Telugu text fallback, and the non-guarantee disclaimer.
- `engine.py`: orchestrates `EligibilityEngine.evaluate()` and `EligibilityEngine.evaluate_from_session()` into an `EligibilityEvaluationResult`.

### Supported Outcomes
| Outcome | Definitive? | Meaning |
|---|---|---|
| `ELIGIBLE` | Yes | Fully `VERIFIED` scheme; all verified mandatory rules passed with no conflicts. |
| `NOT_ELIGIBLE` | Yes | At least one verified mandatory inclusion failed or verified exclusion triggered (without exemption) on a `VERIFIED` or `PARTIALLY_VERIFIED` scheme. |
| `POTENTIALLY_ELIGIBLE` | No | All verified rules passed, but `NEEDS_REVIEW`/unverified rules remain or optional verified fields are missing. |
| `INSUFFICIENT_INFORMATION` | No | One or more verified mandatory fields were not provided. |
| `MANUAL_REVIEW` | No | Scheme is `UNVERIFIED`/`OUTDATED`/inactive/empty, applicant data has conflicts/wrong types, or a rule uses `CUSTOM`/unsupported operators. |

### Verification & Safety Rules
- Eligibility is decided strictly by deterministic Python logic; LLMs never decide eligibility.
- Rules marked `NEEDS_REVIEW` or `OUTDATED` return `UNVERIFIED_RULE` and are never used for definitive decisions.
- Schemes marked `UNVERIFIED` or `OUTDATED` always return `MANUAL_REVIEW`.
- Missing applicant information is never assumed (`INSUFFICIENT_INFORMATION`).
- Every result includes a non-guarantee disclaimer (`does not constitute official government approval`).

### Example Applicant Input
```json
{
  "fields": {
    "landholding_farmer_family": true,
    "aadhaar_ekyc_completed": true,
    "aadhaar_seeded_bank_account": true,
    "is_institutional_landholder": false,
    "holds_constitutional_or_elected_post": false,
    "is_government_or_psu_employee": false,
    "monthly_pension_inr": 0,
    "paid_income_tax_last_ay": false,
    "is_registered_practicing_professional": false,
    "is_nri": false
  },
  "exemptions": [],
  "verified_exemptions": [],
  "language": "en"
}
```

### Example Evaluation Result (abbreviated)
```json
{
  "scheme_slug": "pm-kisan",
  "scheme_verification_status": "VERIFIED",
  "outcome": "ELIGIBLE",
  "is_definitive": true,
  "required_fields": ["aadhaar_ekyc_completed", "aadhaar_seeded_bank_account", "..."],
  "missing_fields": [],
  "conflicts": [],
  "verified_rules_count": 10,
  "unverified_rules_count": 0,
  "disclaimer": "Informational deterministic assessment based on officially cited scheme rules..."
}
```

## REST API Endpoints (M4)
All routes live under `/api/v1` and return `{"success": true, "data": ...}` or `{"success": false, "error": {"code", "message", "details"}}`.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/health` | API and database health check (`200` up, `503` DB down) |
| `GET` | `/api/v1/categories` | List scheme categories (`en`/`te`) with scheme counts |
| `GET` | `/api/v1/schemes` | List schemes with filters (`category`, `government_level`, `state_code`, `verification_status`, `active_only`, `search`, `limit`, `offset`) |
| `GET` | `/api/v1/schemes/{slug}` | Full scheme details, `required_fields`, official `sources`, `eligibility_rules`, and `required_documents` |
| `POST` | `/api/v1/schemes/{slug}/eligibility` | Deterministic eligibility evaluation (`Cache-Control: no-store`, sanitized explanations, no raw `applicant_value` exposed) |

### API Error Status Codes
- `404` (`not_found`): unknown route or unknown scheme `slug`
- `405` (`method_not_allowed`): unsupported HTTP method
- `422` (`validation_error`): invalid query/body schema or applicant domain validation error (no raw input echoed)
- `503` (`service_unavailable`): database unconfigured or unavailable (connection failure)
- `500` (`internal_error`): unexpected internal or database query error (generic message only)

### PowerShell API Example
```powershell
Invoke-RestMethod -Method Get -Uri "http://localhost:8000/api/v1/schemes?government_level=CENTRAL"
$body = @{
  fields = @{
    landholding_farmer_family = $true
    aadhaar_ekyc_completed = $true
    aadhaar_seeded_bank_account = $true
    is_institutional_landholder = $false
    holds_constitutional_or_elected_post = $false
    is_government_or_psu_employee = $false
    monthly_pension_inr = 0
    paid_income_tax_last_ay = $false
    is_registered_practicing_professional = $false
    is_nri = $false
  }
  language = "en"
} | ConvertTo-Json -Depth 4
Invoke-RestMethod -Method Post -Uri "http://localhost:8000/api/v1/schemes/pm-kisan/eligibility" -ContentType "application/json" -Body $body
```

## Database migrations and seed data
Requires `DATABASE_URL` pointing to a running PostgreSQL database (set in `backend/.env` or environment).

Windows PowerShell:

    cd backend
    .\.venv\Scripts\python.exe -m alembic upgrade head
    .\.venv\Scripts\python.exe -m app.db.seed

Offline PostgreSQL DDL preview (no running database needed):

    cd backend
    .\.venv\Scripts\python.exe -m alembic upgrade head --sql

macOS/Linux:

    cd backend
    alembic upgrade head
    python -m app.db.seed

### Local development with SQLite (without PostgreSQL or Docker)
SQLite is strictly limited to `APP_ENV=development` (SQLite URLs are rejected when `APP_ENV=production`). Production deployments continue to use PostgreSQL and Alembic.

Windows PowerShell (from `backend/`):

    .\.venv\Scripts\python.exe -m app.db.bootstrap_sqlite
    $env:DATABASE_URL = "sqlite+pysqlite:///$($PWD.Path -replace '\\','/')/.local_dev.db"
    .\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000

`app.db.bootstrap_sqlite` creates missing tables in the gitignored `backend/.local_dev.db` file and runs `app.db.seed` idempotently without overwriting existing records or altering verification statuses.

## Test and check
Windows PowerShell (offline, excluding `test_migrations.py` until `alembic` is installed):

    cd backend;  .\.venv\Scripts\python.exe -m pytest -v --ignore=tests/test_migrations.py
    cd frontend; npm.cmd run lint; npm.cmd run typecheck; npm.cmd run build

Once `alembic` is installed, run the full backend suite:

    cd backend;  .\.venv\Scripts\python.exe -m pytest -v

macOS/Linux:

    cd backend && pytest
    cd frontend && npm run lint && npm run typecheck && npm run build

## Not yet verified or built
- Docker Compose and the Dockerfiles have not been run (Docker is not installed on the development machine).
- `alembic` installation (`test_migrations.py`), live PostgreSQL migration (`alembic upgrade head`), and live DB seeding (`python -m app.db.seed`) have not been run yet (PyPI unavailable on hostel Wi-Fi; no local PostgreSQL server).
- Docker images use Python 3.12 and Node 22; local development has been tested with Python 3.14 and Node 24.
- Gemini explanation layer and full frontend scheme UI are planned for later milestones.
- Vitest, Postman and k6 are not set up yet.
