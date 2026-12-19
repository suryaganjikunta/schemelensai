"""Zero-credential local CLI simulator for SchemeProof AI Telegram text & screenshot verification."""

from __future__ import annotations

import base64
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings  # noqa: E402
from app.verification import handle_telegram_update, resolve_ocr_engine  # noqa: E402
from app.verification.ocr_pipeline import shutdown_windows_ocr_worker  # noqa: E402


def _render_demo_scam_png(target: Path) -> bytes:
    ps = (
        "Add-Type -AssemblyName System.Drawing; "
        "$bmp = New-Object System.Drawing.Bitmap 1120, 220; "
        "$g = [System.Drawing.Graphics]::FromImage($bmp); "
        "$g.Clear([System.Drawing.Color]::White); "
        "$font = New-Object System.Drawing.Font('Arial', 24); "
        "$g.DrawString('URGENT PM-KISAN bonus Rs 6000! Pay Rs 199 fee via UPI and share OTP 445566.', "
        "$font, [System.Drawing.Brushes]::Black, 20, 80); "
        f"$bmp.Save('{str(target)}', [System.Drawing.Imaging.ImageFormat]::Png); "
        "$g.Dispose(); $bmp.Dispose()"
    )
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps],
        check=True,
        capture_output=True,
        text=True,
        timeout=15,
    )
    return target.read_bytes()


def main() -> int:
    db_path = BACKEND_DIR / ".local_dev.db"
    if not db_path.is_file():
        print("Local DB not found. Run: python -m app.db.bootstrap_sqlite")
        return 1

    engine = create_engine(f"sqlite+pysqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False})
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    ocr_engine = resolve_ocr_engine(Settings(_env_file=None))

    sample_updates = [
        ("Start command", {"message": {"message_id": 1, "chat": {"id": 101}, "text": "/start"}}),
        (
            "English fake text",
            {
                "message": {
                    "message_id": 2,
                    "chat": {"id": 101},
                    "text": "URGENT PM-KISAN bonus! Pay ₹199 UPI fee and share OTP 445566 at http://pmkisan-bonus.xyz/pay",
                }
            },
        ),
        (
            "Hindi genuine text",
            {
                "message": {
                    "message_id": 3,
                    "chat": {"id": 101},
                    "text": "/verify_hi पीएम-किसान योजना के अंतर्गत प्रति वर्ष ₹6,000 मिलते हैं। आधिकारिक पोर्टल: https://pmkisan.gov.in/",
                }
            },
        ),
        (
            "Telugu fake text",
            {
                "message": {
                    "message_id": 4,
                    "chat": {"id": 101},
                    "text": "/verify_te పీఎం కిసాన్ కోసం రూ. 199 ఫీజు యూపీఐ చేసి ఓటీపీ పంపండి http://pmkisan-bonus.xyz/",
                }
            },
        ),
    ]

    try:
        with session_factory() as session:
            print(f"Active OCR engine: {ocr_engine.name} (available={ocr_engine.is_available()})")
            print("-" * 72)
            for label, payload in sample_updates:
                t0 = time.perf_counter()
                reply = handle_telegram_update(session, payload, ocr_engine=ocr_engine)
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                verdict = reply.verification.verdict.value if reply.verification else reply.action
                risk = reply.verification.risk_score if reply.verification else None
                print(f"[{label}] action={reply.action} verdict={verdict} risk={risk} ocr={reply.ocr_used} time={elapsed_ms:.1f}ms")

            if sys.platform == "win32" and ocr_engine.is_available():
                with tempfile.TemporaryDirectory(prefix="schemeproof_tg_demo_") as td:
                    img_bytes = _render_demo_scam_png(Path(td) / "scam.png")
                    b64 = base64.b64encode(img_bytes).decode("ascii")
                    img_update = {
                        "message": {
                            "message_id": 5,
                            "chat": {"id": 101},
                            "photo": [{"file_id": "local_demo_1", "image_base64": b64, "mime_type": "image/png"}],
                        }
                    }
                    t_cold = time.perf_counter()
                    r_cold = handle_telegram_update(session, img_update, ocr_engine=ocr_engine)
                    cold_ms = (time.perf_counter() - t_cold) * 1000.0

                    t_warm = time.perf_counter()
                    r_warm = handle_telegram_update(session, img_update, ocr_engine=ocr_engine)
                    warm_ms = (time.perf_counter() - t_warm) * 1000.0

                    print(
                        f"[Inline PNG OCR COLD] action={r_cold.action} verdict={r_cold.verification.verdict.value if r_cold.verification else None} "
                        f"risk={r_cold.verification.risk_score if r_cold.verification else None} ocr={r_cold.ocr_used} time={cold_ms:.1f}ms"
                    )
                    print(
                        f"[Inline PNG OCR WARM] action={r_warm.action} verdict={r_warm.verification.verdict.value if r_warm.verification else None} "
                        f"risk={r_warm.verification.risk_score if r_warm.verification else None} ocr={r_warm.ocr_used} time={warm_ms:.1f}ms"
                    )
                    print("\nSample formatted Telegram reply (no live Bot API call attempted):")
                    print(r_warm.reply_text)
    finally:
        shutdown_windows_ocr_worker()
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
