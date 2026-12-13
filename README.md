# SchemeProof AI
Team Sakura (HWA26-SXJW), HackWithAditya 2026

## Phase 1: foundation
Next.js status page, FastAPI `/api/v1/health`, PostgreSQL, Docker Compose.

## Start (needs Docker; first build needs internet)
    cp .env.example .env    # change the password (letters and numbers only)
    docker compose up --build
Web: http://localhost:3000. API docs: http://localhost:8000/docs

## Start without Docker (Python 3.12, Node 22, a local PostgreSQL)
    cd backend && python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    # set DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/schemeproof
    uvicorn app.main:app --port 8000
    # second terminal
    cd frontend && npm ci && npm run dev

## Test
    cd backend && pytest
    cd frontend && npm run build

## Not yet verified or built
- Docker Compose has not been run.
- Migrations, models and scheme data are Phase 2.
- Vitest, Postman and k6 are not set up yet.
