@echo off
setlocal
set "ROOT=%~dp0.."

echo ==^> [1/6] Running full backend pytest suite (including migration structure checks)...
pushd "%ROOT%\backend" || exit /b 1
".venv\Scripts\python.exe" -m pytest -v
if errorlevel 1 (
  popd
  exit /b 1
)

echo ==^> [2/6] Measuring backend statement coverage (stdlib trace, min 60%%)...
".venv\Scripts\python.exe" scripts\measure_coverage.py --min-coverage 60
if errorlevel 1 (
  popd
  exit /b 1
)
popd

echo ==^> [3/6] Running frontend R5 accessibility, i18n, and Phase 5 verification UI tests...
pushd "%ROOT%\frontend" || exit /b 1
node --test tests/r5_accessibility_i18n.test.ts tests/phase5_verification_ui.test.ts || exit /b 1

echo ==^> [4/6] Running ESLint...
call npm.cmd run lint || exit /b 1

echo ==^> [5/6] Running TypeScript typecheck...
call npm.cmd run typecheck || exit /b 1

echo ==^> [6/6] Clearing OneDrive .next lock (if present) and building Next.js...
if exist ".next" (
  attrib -R ".next\*" /S /D >nul 2>&1
  rmdir /s /q ".next"
)
call npm.cmd run build || exit /b 1
popd

echo All backend, coverage, migration, and frontend checks passed.
