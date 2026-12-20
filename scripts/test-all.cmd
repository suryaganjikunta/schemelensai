@echo off
setlocal
set "ROOT=%~dp0.."

echo ==^> [1/7] Running full backend pytest suite (including migration and NFR E2E checks)...
pushd "%ROOT%\backend" || exit /b 1
".venv\Scripts\python.exe" -m pytest -v
if errorlevel 1 (
  popd
  exit /b 1
)

echo ==^> [2/7] Measuring backend statement coverage (stdlib trace, min 60%%)...
".venv\Scripts\python.exe" scripts\measure_coverage.py --min-coverage 60
if errorlevel 1 (
  popd
  exit /b 1
)

echo ==^> [3/7] Running NFR performance benchmark (p95 ^< 5000 ms)...
".venv\Scripts\python.exe" scripts\benchmark_performance.py
if errorlevel 1 (
  popd
  exit /b 1
)
popd

echo ==^> [4/7] Running frontend R5 i18n/TTS/E2E, Phase 5 verification UI, and Admin tests...
pushd "%ROOT%\frontend" || exit /b 1
node --test tests/r5_accessibility_i18n.test.ts tests/phase5_verification_ui.test.ts tests/admin_dashboard.test.ts || exit /b 1

echo ==^> [5/7] Running ESLint...
call npm.cmd run lint || exit /b 1

echo ==^> [6/7] Running TypeScript typecheck...
call npm.cmd run typecheck || exit /b 1

echo ==^> [7/7] Clearing OneDrive .next lock (if present) and building Next.js...
if exist ".next" (
  attrib -R ".next\*" /S /D >nul 2>&1
  rmdir /s /q ".next"
)
call npm.cmd run build || exit /b 1
popd

echo All backend, coverage, performance benchmark, migration, and frontend checks passed.
