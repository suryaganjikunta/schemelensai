@echo off
setlocal
set "ROOT=%~dp0.."

echo ==^> Checking backend Python virtual environment...
if not exist "%ROOT%\backend\.venv\Scripts\python.exe" (
  pushd "%ROOT%\backend" || exit /b 1
  python -m venv .venv || exit /b 1
  ".venv\Scripts\python.exe" -m pip install -r requirements-dev.txt || exit /b 1
  popd
)

echo ==^> Bootstrapping development SQLite database (21 schemes)...
pushd "%ROOT%\backend" || exit /b 1
".venv\Scripts\python.exe" -m app.db.bootstrap_sqlite || exit /b 1
popd

echo ==^> Checking frontend Node dependencies...
if not exist "%ROOT%\frontend\node_modules" (
  pushd "%ROOT%\frontend" || exit /b 1
  call npm.cmd ci || exit /b 1
  popd
)

echo Setup complete.
