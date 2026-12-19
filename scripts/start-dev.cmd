@echo off
setlocal
set "ROOT=%~dp0.."

if not exist "%ROOT%\backend\.venv\Scripts\python.exe" (
  echo Backend virtualenv not found. Running scripts\setup-dev.cmd first...
  call "%~dp0setup-dev.cmd" || exit /b 1
)

echo ==^> Ensuring local SQLite schema (incl. revoked_tokens) and 21 schemes are ready...
pushd "%ROOT%\backend" || exit /b 1
".venv\Scripts\python.exe" -m app.db.bootstrap_sqlite || exit /b 1
popd

echo ==^> Launching FastAPI backend (http://127.0.0.1:8000) and Next.js frontend (http://localhost:3000)...
start "SchemeProof AI Backend" powershell -NoExit -Command "Set-Location '%ROOT%\backend'; $env:APP_ENV='development'; $p=(Resolve-Path .\.local_dev.db).Path -replace '\\','/'; $env:DATABASE_URL='sqlite+pysqlite:///'+$p; $env:AI_PROVIDER='fallback'; .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
start "SchemeProof AI Frontend" powershell -NoExit -Command "Set-Location '%ROOT%\frontend'; $env:API_URL='http://127.0.0.1:8000'; npm.cmd run dev"

echo Servers launched in separate windows. Open http://localhost:3000 once Next.js finishes compiling.
