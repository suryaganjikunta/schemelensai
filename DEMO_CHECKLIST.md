# SchemeProof AI — Live Demo Checklist

Quick runbook for demonstrating all **HackWithAditya 2026 Phase 2 (R1–R5)** features locally in Windows PowerShell with zero paid API keys.

---

## 0. Pre-Demo Setup & Server Startup

1. **Ensure dev DB & dependencies are ready** (idempotent — preserves existing rows and seeds 21 schemes / 8 categories):
   ```powershell
   .\scripts\setup-dev.cmd
   ```

2. **(Only if creating a new local Admin account via env vars — never hardcode passwords):**
   ```powershell
   cd backend
   $env:INITIAL_ADMIN_USERNAME = "<your-admin-username>"
   $env:INITIAL_ADMIN_EMAIL = "<your-admin-email>"
   $env:INITIAL_ADMIN_PASSWORD = "<strong-password-10+-upper-lower-digit>"
   .\.venv\Scripts\python.exe -m app.db.create_admin --sqlite-path .\.local_dev.db
   ```

3. **Start FastAPI backend (Terminal 1):**
   ```powershell
   cd backend
   $env:APP_ENV = "development"
   $dbPath = (Resolve-Path .\.local_dev.db).Path -replace '\\', '/'
   $env:DATABASE_URL = "sqlite+pysqlite:///$dbPath"
   $env:AI_PROVIDER = "fallback"
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```

4. **Start Next.js frontend (Terminal 2):**
   ```powershell
   cd frontend
   $env:API_URL = "http://127.0.0.1:8000"
   npm.cmd run dev
   ```
   Open **`http://localhost:3000`** (`http://127.0.0.1:8000/docs` for Swagger).

---

## 1. Live Demo Flow Checklist

- [ ] **1. Home & Onboarding Tour (`/`):**
  - Confirm **System Status** shows `API: Running`, `Database: Running`, and `AI Assistant: Running (Grounded Offline Fallback)`.
  - Click **Guide** in the top navbar to step through (or replay) the **5-step Onboarding Tour** (`Next`, `Back`, `Skip`, `Finish`).

- [ ] **2. English / Telugu / Hindi Language Switching (`EN | తెలుగు | हिन्दी`):**
  - Toggle **`EN` -> `తెలుగు` -> `हिन्दी`** in the top navbar.
  - Confirm navbar links, headings, filters, badges, and buttons update immediately without full page reload.
  - Notice the honest fallback banner on Hindi/Telugu views when database legal rules cite English source text.

- [ ] **3. Scheme Discovery (`/schemes`):**
  - Show **21 registered schemes** across **8 categories** (`13` Central, `8` Andhra Pradesh State).
  - Filter by `CENTRAL` (`PM-KISAN` — `Verified`) vs `STATE` (`AP Post-Matric Scholarship` — `Partially Verified`).

- [ ] **4. Deterministic Eligibility Checker (`/schemes/pm-kisan` & `/schemes/ap-post-matric-scholarship-rtf-mtf`):**
  - Generate a **Plain-Language Scheme Explanation** first.
  - On **PM-KISAN**, test step-by-step questions (`Step-by-step` vs `All questions`, `"Not provided"` skip support):
    - Qualifying inputs -> **`ELIGIBLE`** (`Definitive`).
    - Income-tax payer = `Yes` -> **`NOT_ELIGIBLE`**.
    - Skipped fields -> **`INSUFFICIENT_INFORMATION`**.
    - Self-declared exemption -> **`MANUAL_REVIEW`**.
  - On **AP Post-Matric Scholarship**, point out the visible **`NEEDS_REVIEW`** rules, select `Domicile State = AP` -> **`POTENTIALLY_ELIGIBLE`** (`is_definitive: false`, never a false `ELIGIBLE`).

- [ ] **5. Voice Output (EN / TE / HI):**
  - On the **Eligibility Result**, **Message Verification Verdict**, or **AI Assistant Answer**, click **`Listen`** (`వినండి` / `सुनें`), **`Replay`**, and **`Stop`**.
  - Switch the voice language selector between English (`en-IN`), Telugu (`te-IN`), and Hindi (`hi-IN`); show the automatic fallback notice + readable transcript if a voice pack is absent on the demo OS.

- [ ] **6. Fake, Misleading & Hindi Message Verification (`/verify`):**
  - Click **`Fake UPI Fee Scam`** sample (or paste any suspicious WhatsApp/Telegram forward asking for fees/OTP/`.xyz` links) -> click **`Verify Message`**.
  - Show **`LIKELY_FAKE`**, **Risk Score (`0–100`)**, **Confidence**, **Risk Breakdown**, **Highlighted Analyzed Message** (`<mark>` spans), **URL Findings**, **Claim Checks**, **Naive Bayes probabilities**, and safe recommended actions.
  - Switch UI to **`हिन्दी`** and verify the Hindi sample message (sent directly as `language="hi"`) and localized UI labels/errors.
  - Optionally test **`Misleading Amount Claim`** -> **`MISLEADING`** and an unknown scheme rumor -> prominent **`UNKNOWN_NEEDS_REVIEW`** safety alert.

- [ ] **6b. Screenshot Upload OCR Verification (`/verify` -> `Upload Screenshot (OCR)` tab):**
  - Wait for `GET /api/v1/ready` to report `200` (`ocr_ready: true`, persistent WinRT worker prewarmed on startup).
  - Inspect the live **OCR Capability Status** badge (`windows_winrt_ocr+tesseract` with `en-GB`, `en-US`, `eng`, `hin`, `tel` when Tesseract + `backend/.tessdata/` are installed).
  - Upload **English**, **Telugu**, and **Hindi** PNG screenshots of PM-KISAN scam or genuine messages -> click **`Scan & Verify Screenshot`**.
  - Show redacted **Extracted Screenshot Text** (with raw vs normalized toggle, UI chrome removed count, and OCR repairs) alongside the matching `LIKELY_FAKE` / `LIKELY_GENUINE` verdict, risk score, and `< 5s` response time.

- [ ] **6c. Optional Live Telegram Bot Demo (`TELEGRAM_MODE=polling` — no HTTPS needed):**
  - Create a bot via `@BotFather`, set `$env:TELEGRAM_MODE="polling"` and `$env:TELEGRAM_BOT_TOKEN="<token>"` before starting FastAPI.
  - Confirm `GET /api/v1/ready` reports `telegram_polling_active: true`.
  - Send `/start`, `/help`, text forwards, and EN/TE/HI screenshots to verify exact parity with the website. (If no token is configured, keep `TELEGRAM_MODE=disabled` and disclose honestly that live Bot API delivery is unconfigured.)

- [ ] **7. Genuine Message Verification (`/verify`):**
  - Click **`Genuine PM-KISAN Notice`** sample (official `https://pmkisan.gov.in/` citation and accurate Rs 6,000/year installment summary).
  - Show **`LIKELY_GENUINE`**, matched verified scheme card, and official `.gov.in` links.

- [ ] **8. Grounded AI Assistant (`/assistant`):**
  - Ask `"What benefits does PM-KISAN provide?"` -> show **Grounded Offline Fallback** response with cited `.gov.in` sources.
  - Ask `"Am I eligible for PM-KISAN?"` -> show automatic **`ELIGIBILITY_REDIRECT`** guiding the citizen to the Python Eligibility Checker.
  - Ask `"What are the income limits for Ayushman Bharat?"` -> show honest closed-world refusal with zero hallucination.

- [ ] **9. Citizen Registration, Login & RBAC Check (`/register` -> `/login` -> `/admin`):**
  - Register a fresh citizen account at `/register` (`CITIZEN` role; minimum 10-char password with upper, lower, digit) and sign in at `/login`.
  - Visit `/admin` while signed in as a `CITIZEN` -> verify backend RBAC returns **HTTP 403 Access Denied**.
  - Click **Sign Out** in the navbar (session JWT is revoked server-side).

- [ ] **10. Admin Login, Governance Update & Audit Logs (`/login` -> `/admin`):**
  - Sign in at `/login` with your local `ADMIN` username and password.
  - Open `/admin`: inspect user counts, catalog schemes (`21`), and active accounts.
  - Submit an audit note under **Update Scheme Verification Status** (keeping official `PARTIALLY_VERIFIED` status accurate), and confirm **`ADMIN_UPDATE_SCHEME_STATUS`** appears live in **Recent Admin Audit Logs**.

---

## Quick Troubleshooting

- **OneDrive `.next` lock on `npm.cmd run build`:**
  ```powershell
  attrib -R "frontend\.next\*" /S /D 2>$null; Remove-Item "frontend\.next" -Recurse -Force
  ```
- **Missing OS Telugu/Hindi TTS voice:** Windows may lack `te-IN` / `hi-IN` Speech packs by default; SchemeProof AI detects this automatically, notifies the user, and displays the full readable transcript on screen.
