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
- `backend/requirements.txt`: runtime packages (used by the Docker image).
- `backend/requirements-dev.txt`: runtime plus test tools (`pytest`, `httpx`).

## Test and check
Windows PowerShell:

    cd backend;  .\.venv\Scripts\python.exe -m pytest
    cd frontend; npm.cmd run lint; npm.cmd run typecheck; npm.cmd run build

macOS/Linux:

    cd backend && pytest
    cd frontend && npm run lint && npm run typecheck && npm run build

## Not yet verified or built
- Docker Compose and the Dockerfiles have not been run (Docker is not installed on the development machine).
- Docker images use Python 3.12 and Node 22; local development has been tested with Python 3.14 and Node 24.
- Migrations, models and scheme data are Phase 2.
- Vitest, Postman and k6 are not set up yet.
