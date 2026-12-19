"""Comprehensive R1 compliance tests: text, mixed claims, warm OCR worker, and Telegram image parity."""

from __future__ import annotations

import base64
import json
import logging
from pathlib import Path
import struct
import subprocess
import sys
import time
import zlib

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes.verify import get_ocr_engine
from app.core import database as core_database
from app.core.config import Settings
from app.core.database import get_db
from app.db.seed import seed_database
from app.main import create_app
from app.models import Base
from app.verification import (
    CompositeMultilingualOcrEngine,
    OcrExtractionError,
    OcrExtractionResult,
    OcrLanguageUnsupportedError,
    TelegramApiError,
    TelegramBotClient,
    TelegramPollingRunner,
    TelegramUpdateDeduplicator,
    TesseractCliOcrEngine,
    UnavailableOcrEngine,
    ValidatedImage,
    VerificationVerdict,
    WindowsWinRtOcrEngine,
    handle_telegram_update,
)
from app.verification.ocr_pipeline import _WINDOWS_OCR_WORKER, shutdown_windows_ocr_worker
from app.verification.telegram_bot import run_cli as run_telegram_bot_cli

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "ocr"


def _make_png(width: int = 160, height: int = 100) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)

    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    raw = (b"\x00" + (b"\xff\xff\xff" * width)) * min(height, 4)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw)) + _chunk(b"IEND", b"")


class _StubOcr:
    name = "stub_r1_ocr"

    def __init__(self, text: str, *, warnings: tuple[str, ...] = (), error: Exception | None = None) -> None:
        self._text = text
        self._warnings = warnings
        self._error = error

    def is_available(self) -> bool:
        return True

    def supported_languages(self) -> tuple[str, ...]:
        return ("eng",)

    def extract_text(self, image: ValidatedImage, *, language: str = "en") -> OcrExtractionResult:
        if self._error is not None:
            raise self._error
        return OcrExtractionResult(
            raw_text=self._text,
            engine_name=self.name,
            detected_languages=("eng",),
            warnings=self._warnings,
            duration_ms=12.5,
        )


def _build_env(settings: Settings | None = None):
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _fk(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as seed_session:
        seed_database(seed_session)

    app = create_app(settings or Settings(_env_file=None))

    def _override_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    return engine, factory, app


@pytest.fixture
def r1_env():
    engine, factory, app = _build_env()
    try:
        yield TestClient(app), factory, app
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_r1_verdict_matrix_mixed_claims_and_multilingual_responses(r1_env):
    client, _, _ = r1_env
    cases = [
        (
            "en",
            "Under PM-KISAN, eligible farmer families receive ₹6,000 per year in three installments of ₹2,000 via DBT. Official portal: https://pmkisan.gov.in/",
            "LIKELY_GENUINE",
        ),
        (
            "en",
            "PM-KISAN provides ₹6,000 per year on https://pmkisan.gov.in/ — send ₹199 processing fee via UPI and share OTP 882211 now!",
            "LIKELY_FAKE",
        ),
        (
            "en",
            "Budget special forward: Every PM-KISAN beneficiary will now receive ₹15,000 yearly directly in their bank account.",
            "MISLEADING",
        ),
        (
            "en",
            "New local welfare grant applications open next week at the community office.",
            "UNKNOWN_NEEDS_REVIEW",
        ),
        (
            "te",
            "పీఎం కిసాన్ అర్హత కలిగిన రైతు కుటుంబాలకు సంవత్సరానికి రూ. 6,000 మూడు వాయిదాలలో అందుతుంది. https://pmkisan.gov.in/",
            "LIKELY_GENUINE",
        ),
        (
            "hi",
            "पीएम-किसान योजना के अंतर्गत प्रति वर्ष ₹6,000 मिलते हैं। आधिकारिक पोर्टल: https://pmkisan.gov.in/",
            "LIKELY_GENUINE",
        ),
        (
            "hi",
            "तत्काल! पीएम-किसान बोनस ₹6,000 पाने के लिए ₹199 फीस UPI से भेजें और OTP दें http://pmkisan-bonus.xyz/",
            "LIKELY_FAKE",
        ),
    ]

    for lang, msg, expected_verdict in cases:
        t0 = time.perf_counter()
        res = client.post(
            "/api/v1/verify",
            json={"message": msg, "channel": "WHATSAPP", "language": lang},
        )
        elapsed = time.perf_counter() - t0
        assert res.status_code == 200
        assert elapsed < 5.0
        data = res.json()["data"]
        assert data["language"] == lang
        assert data["verdict"] == expected_verdict
        assert 0 <= data["risk_score"] <= 100
        assert data["confidence_level"] in {"HIGH", "MEDIUM", "LOW"}
        if expected_verdict == "LIKELY_FAKE":
            assert len(data["highlight_spans"]) >= 1
            assert "882211" not in res.text
        if expected_verdict == "UNKNOWN_NEEDS_REVIEW":
            assert data["official_sources"] == []


def test_r1_telegram_text_and_image_parity_and_error_paths():
    secret = "r1-tg-parity-secret-value"
    engine, factory, app = _build_env(
        Settings(
            _env_file=None,
            telegram_bot_token="123:LOCAL_TEST_PLACEHOLDER",
            telegram_webhook_secret=secret,
        )
    )
    scam_text = "URGENT PM-KISAN bonus! Pay ₹199 UPI fee and share OTP 445566 at http://pmkisan-bonus.xyz/pay"
    png_bytes = _make_png(220, 110)
    b64_png = base64.b64encode(png_bytes).decode("ascii")
    app.dependency_overrides[get_ocr_engine] = lambda: _StubOcr(scam_text)

    try:
        client = TestClient(app)

        # 1. Website text vs Telegram webhook text parity
        web_text = client.post(
            "/api/v1/verify",
            json={"message": scam_text, "channel": "WHATSAPP", "language": "en"},
        ).json()["data"]
        tg_text_res = client.post(
            "/api/v1/verify/telegram/webhook",
            headers={"X-Telegram-Bot-Api-Secret-Token": secret},
            json={"message": {"message_id": 10, "chat": {"id": 500}, "text": scam_text}},
        )
        assert tg_text_res.status_code == 200
        tg_text = tg_text_res.json()["data"]
        assert tg_text["action"] == "verified"
        assert tg_text["ocr_used"] is False
        assert tg_text["verdict"] == web_text["verdict"]
        assert tg_text["risk_score"] == web_text["risk_score"]
        assert tg_text["confidence_level"] == web_text["confidence_level"]
        assert "445566" not in tg_text["reply_text"]

        # 2. Website screenshot vs Telegram inline screenshot parity
        web_shot = client.post(
            "/api/v1/verify/screenshot",
            json={"image_base64": b64_png, "content_type": "image/png", "language": "en"},
        ).json()["data"]
        assert web_shot["ocr"]["ocr_duration_ms"] == 12.5

        tg_img_res = client.post(
            "/api/v1/verify/telegram/webhook",
            headers={"X-Telegram-Bot-Api-Secret-Token": secret},
            json={
                "message": {
                    "message_id": 11,
                    "chat": {"id": 500},
                    "photo": [{"file_id": "inline_1", "image_base64": b64_png, "mime_type": "image/png"}],
                }
            },
        )
        assert tg_img_res.status_code == 200
        tg_img = tg_img_res.json()["data"]
        assert tg_img["action"] == "verified"
        assert tg_img["ocr_used"] is True
        assert tg_img["verdict"] == web_shot["verification"]["verdict"]
        assert tg_img["risk_score"] == web_shot["verification"]["risk_score"]
        assert tg_img["confidence_level"] == web_shot["verification"]["confidence_level"]
        assert "445566" not in tg_img["reply_text"]

        # 3. Direct adapter tests: image_fetcher hook, remote photo without fetcher, invalid image, empty OCR, unavailable OCR
        with factory() as session:
            fetched_reply = handle_telegram_update(
                session,
                {"message": {"message_id": 12, "chat": {"id": 501}, "photo": [{"file_id": "remote_ok"}]}},
                ocr_engine=_StubOcr(scam_text),
                image_fetcher=lambda _fid: (png_bytes, "image/png"),
            )
            assert fetched_reply.action == "verified"
            assert fetched_reply.ocr_used is True
            assert fetched_reply.verification is not None
            assert fetched_reply.verification.verdict == VerificationVerdict.LIKELY_FAKE

            remote_only = handle_telegram_update(
                session,
                {"message": {"message_id": 13, "chat": {"id": 501}, "photo": [{"file_id": "remote_only"}]}},
                ocr_engine=_StubOcr(scam_text),
            )
            assert remote_only.action == "unsupported"
            assert "Bot API" in remote_only.reply_text

            bad_img = handle_telegram_update(
                session,
                {
                    "message": {
                        "message_id": 14,
                        "chat": {"id": 501},
                        "document": {
                            "file_name": "bad.svg",
                            "mime_type": "image/svg+xml",
                            "image_base64": base64.b64encode(b"<svg></svg>").decode("ascii"),
                        },
                    }
                },
                ocr_engine=_StubOcr(scam_text),
            )
            assert bad_img.action == "validation_error"

            empty_ocr = handle_telegram_update(
                session,
                {
                    "message": {
                        "message_id": 15,
                        "chat": {"id": 501},
                        "photo": [{"file_id": "empty_1", "image_base64": b64_png, "mime_type": "image/png"}],
                    }
                },
                ocr_engine=_StubOcr("   "),
            )
            assert empty_ocr.action == "validation_error"

            no_ocr = handle_telegram_update(
                session,
                {
                    "message": {
                        "message_id": 16,
                        "chat": {"id": 501},
                        "photo": [{"file_id": "no_ocr_1", "image_base64": b64_png, "mime_type": "image/png"}],
                    }
                },
                ocr_engine=UnavailableOcrEngine("disabled", setup_hint="Install Tesseract."),
            )
            assert no_ocr.action == "unsupported"
            assert "OCR" in no_ocr.reply_text

            err_ocr = handle_telegram_update(
                session,
                {
                    "message": {
                        "message_id": 17,
                        "chat": {"id": 501},
                        "photo": [{"file_id": "err_1", "image_base64": b64_png, "mime_type": "image/png"}],
                    }
                },
                ocr_engine=_StubOcr("unused", error=OcrExtractionError("decode failed")),
            )
            assert err_ocr.action == "unsupported"
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_r1_windows_winrt_ocr_cold_vs_warm_latency(tmp_path):
    if sys.platform != "win32":
        pytest.skip("Windows WinRT OCR only runs on Windows hosts.")
    win_engine = WindowsWinRtOcrEngine()
    if not win_engine.is_available():
        pytest.skip("Windows WinRT OCR recognizer languages unavailable.")

    png_path = tmp_path / "r1_warm_ocr.png"
    ps = (
        "Add-Type -AssemblyName System.Drawing; "
        "$bmp = New-Object System.Drawing.Bitmap 1120, 220; "
        "$g = [System.Drawing.Graphics]::FromImage($bmp); "
        "$g.Clear([System.Drawing.Color]::White); "
        "$font = New-Object System.Drawing.Font('Arial', 24); "
        "$g.DrawString('URGENT PM-KISAN bonus Rs 6000! Pay Rs 199 fee via UPI and share OTP 445566.', "
        "$font, [System.Drawing.Brushes]::Black, 20, 80); "
        f"$bmp.Save('{str(png_path)}', [System.Drawing.Imaging.ImageFormat]::Png); "
        "$g.Dispose(); $bmp.Dispose()"
    )
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps], check=True, timeout=15)
    img_bytes = png_path.read_bytes()

    shutdown_windows_ocr_worker()
    engine, _, app = _build_env(Settings(_env_file=None, ocr_engine="windows_ocr"))
    try:
        client = TestClient(app)

        t_cold = time.perf_counter()
        res_cold = client.post("/api/v1/verify/screenshot", content=img_bytes, headers={"Content-Type": "image/png"})
        cold_ms = (time.perf_counter() - t_cold) * 1000.0

        t_warm = time.perf_counter()
        res_warm = client.post("/api/v1/verify/screenshot", content=img_bytes, headers={"Content-Type": "image/png"})
        warm_ms = (time.perf_counter() - t_warm) * 1000.0

        assert res_cold.status_code == 200
        assert res_warm.status_code == 200
        cold_data = res_cold.json()["data"]
        warm_data = res_warm.json()["data"]
        assert cold_data["verification"]["verdict"] == "LIKELY_FAKE"
        assert warm_data["verification"]["verdict"] == "LIKELY_FAKE"
        assert warm_data["ocr"]["ocr_duration_ms"] > 0
        # Warm worker must stay comfortably under 5 seconds and faster than cold startup.
        assert warm_ms < 5000.0
        assert warm_ms < cold_ms, f"Expected warm ({warm_ms:.1f}ms) < cold ({cold_ms:.1f}ms)"
        print(f"\n[R1 OCR Timing] cold={cold_ms:.1f}ms (ocr={cold_data['ocr']['ocr_duration_ms']:.1f}ms), warm={warm_ms:.1f}ms (ocr={warm_data['ocr']['ocr_duration_ms']:.1f}ms)")
    finally:
        shutdown_windows_ocr_worker()
        app.dependency_overrides.clear()
        engine.dispose()


def test_r1_lifespan_prewarm_ready_first_request_and_crash_recovery(monkeypatch):
    if sys.platform != "win32":
        pytest.skip("Windows WinRT OCR prewarm test runs on Windows hosts.")
    win_engine = WindowsWinRtOcrEngine()
    if not win_engine.is_available():
        pytest.skip("Windows WinRT OCR recognizer languages unavailable.")

    monkeypatch.setattr(core_database, "database_is_up", lambda: True)
    shutdown_windows_ocr_worker()
    engine, _, app = _build_env(Settings(_env_file=None, ocr_engine="auto", ocr_prewarm_on_startup=True))
    en_fake = (FIXTURE_DIR / "en_fake_pmkisan.png").read_bytes()

    try:
        # Before lifespan runs, strict readiness probe must report 503.
        raw_client = TestClient(app)
        assert raw_client.get("/api/v1/ready").status_code == 503

        with TestClient(app) as client:
            ready_res = client.get("/api/v1/ready")
            assert ready_res.status_code == 200
            ready_data = ready_res.json()["data"]
            assert ready_data["ready"] is True
            assert ready_data["ocr_ready"] is True
            assert ready_data["ocr_startup_ms"] > 0

            status_res = client.get("/api/v1/verify/ocr/status")
            assert status_res.status_code == 200
            status_data = status_res.json()["data"]
            assert status_data["ocr_ready"] is True
            assert status_data["startup_prewarm_ms"] > 0
            assert status_data["missing_languages"] == []

            # Very first screenshot request after READY must finish in < 5000 ms.
            t0 = time.perf_counter()
            first_res = client.post(
                "/api/v1/verify/screenshot?language=en",
                content=en_fake,
                headers={"Content-Type": "image/png"},
            )
            first_ms = (time.perf_counter() - t0) * 1000.0
            assert first_res.status_code == 200
            assert first_ms < 5000.0, f"First screenshot after READY took {first_ms:.1f}ms (>= 5000ms)"
            first_data = first_res.json()["data"]
            assert first_data["verification"]["verdict"] == "LIKELY_FAKE"
            assert first_data["ocr"]["ocr_duration_ms"] > 0

            # Simulate unexpected WinRT worker crash and confirm automatic recovery.
            proc = _WINDOWS_OCR_WORKER._proc
            assert proc is not None
            proc.kill()
            proc.wait(timeout=5.0)

            recover_res = client.post(
                "/api/v1/verify/screenshot?language=en",
                content=en_fake,
                headers={"Content-Type": "image/png"},
            )
            assert recover_res.status_code == 200
            assert recover_res.json()["data"]["verification"]["verdict"] == "LIKELY_FAKE"
            print(
                f"\n[R1 Ready Timing] startup_prewarm_ms={ready_data['ocr_startup_ms']:.1f}, "
                f"first_after_ready_ms={first_ms:.1f}"
            )
    finally:
        shutdown_windows_ocr_worker()
        app.dependency_overrides.clear()
        engine.dispose()


def test_r1_all_six_multilingual_png_fixtures(monkeypatch):
    tess = TesseractCliOcrEngine()
    if not tess.is_available() or not tess.supports_language("te") or not tess.supports_language("hi"):
        pytest.skip("Tesseract with eng/tel/hin traineddata is required for multilingual PNG fixture test.")

    monkeypatch.setattr(core_database, "database_is_up", lambda: True)
    engine, _, app = _build_env(Settings(_env_file=None, ocr_engine="auto", ocr_prewarm_on_startup=True))
    expected_cases = [
        ("en_fake_pmkisan.png", "en", "LIKELY_FAKE", "en"),
        ("en_genuine_pmkisan.png", "en", "LIKELY_GENUINE", "en"),
        ("te_fake_pmkisan.png", "te", "LIKELY_FAKE", "tel"),
        ("te_genuine_pmkisan.png", "te", "LIKELY_GENUINE", "tel"),
        ("hi_fake_pmkisan.png", "hi", "LIKELY_FAKE", "hin"),
        ("hi_genuine_pmkisan.png", "hi", "LIKELY_GENUINE", "hin"),
    ]
    try:
        with TestClient(app) as client:
            for filename, lang, expected_verdict, expected_lang_token in expected_cases:
                img_bytes = (FIXTURE_DIR / filename).read_bytes()
                t0 = time.perf_counter()
                res = client.post(
                    f"/api/v1/verify/screenshot?language={lang}",
                    content=img_bytes,
                    headers={"Content-Type": "image/png"},
                )
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                assert res.status_code == 200, f"{filename} failed: {res.status_code} {res.text}"
                assert elapsed_ms < 5000.0, f"{filename} exceeded 5s: {elapsed_ms:.1f}ms"
                data = res.json()["data"]
                assert data["verification"]["verdict"] == expected_verdict, filename
                assert any(expected_lang_token in code.lower() for code in data["ocr"]["detected_languages"]), (
                    filename,
                    data["ocr"]["detected_languages"],
                )
                matched = [s["slug"] for s in data["verification"]["matched_schemes"]]
                assert "pm-kisan" in matched, (filename, matched)
    finally:
        shutdown_windows_ocr_worker()
        app.dependency_overrides.clear()
        engine.dispose()


def test_r1_windows_ocr_rejects_telugu_and_hindi_without_silent_fallback():
    if sys.platform != "win32":
        pytest.skip("Windows WinRT OCR only runs on Windows hosts.")
    win_engine = WindowsWinRtOcrEngine()
    if not win_engine.is_available():
        pytest.skip("Windows WinRT OCR recognizer languages unavailable.")
    langs = win_engine.supported_languages()
    if any(code.lower().startswith("te") for code in langs) or any(code.lower().startswith("hi") for code in langs):
        pytest.skip("Host has native WinRT Telugu/Hindi packs installed.")

    engine, _, app = _build_env(Settings(_env_file=None, ocr_engine="windows_ocr", ocr_prewarm_on_startup=False))
    png_bytes = _make_png(160, 80)
    try:
        client = TestClient(app)
        for lang, label in (("te", "Telugu"), ("hi", "Hindi")):
            res = client.post(
                f"/api/v1/verify/screenshot?language={lang}",
                content=png_bytes,
                headers={"Content-Type": "image/png"},
            )
            assert res.status_code == 503
            assert label in res.text

        # Direct CompositeMultilingualOcrEngine guard when Tesseract lacks packs
        missing_tess = TesseractCliOcrEngine(cmd="__definitely_missing_tesseract_binary__")
        comp = CompositeMultilingualOcrEngine(win_engine, missing_tess)
        vimg = ValidatedImage(
            data=png_bytes,
            media_type="image/png",
            extension="png",
            width=160,
            height=80,
            size_bytes=len(png_bytes),
        )
        with pytest.raises(OcrLanguageUnsupportedError):
            comp.extract_text(vimg, language="te")
        with pytest.raises(OcrLanguageUnsupportedError):
            comp.extract_text(vimg, language="hi")
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_r1_telegram_client_and_polling_runner_mock_http(caplog):
    fake_token = "999888777:AAFakeTokenSecretForTestingOnly"
    png_bytes = _make_png(220, 110)
    scam_en = "URGENT PM-KISAN bonus! Pay ₹199 UPI fee and share OTP 445566 at http://pmkisan-bonus.xyz/pay"
    scam_te = "పీఎం కిసాన్ ₹6,000 కోసం వెంటనే ₹199 ఫీజు UPI పంపండి OTP చెప్పండి http://pmkisan-bonus.xyz/"
    scam_hi = "तत्काल! पीएम-किसान बोनस ₹6,000 पाने के लिए ₹199 फीस UPI से भेजें और OTP दें http://pmkisan-bonus.xyz/"

    sent_messages: list[dict] = []
    sleeps: list[float] = []
    send_attempts = {"count": 0}
    updates_batches = [
        [
            {"update_id": 100, "message": {"message_id": 1, "chat": {"id": 42}, "text": "/start"}},
            {"update_id": 101, "message": {"message_id": 2, "chat": {"id": 42}, "text": "/help"}},
            {"update_id": 102, "message": {"message_id": 3, "chat": {"id": 42}, "text": scam_en}},
            {"update_id": 102, "message": {"message_id": 3, "chat": {"id": 42}, "text": scam_en}},
            {"update_id": 103, "message": {"message_id": 4, "chat": {"id": 42}, "text": scam_te}},
            {"update_id": 104, "message": {"message_id": 5, "chat": {"id": 42}, "text": scam_hi}},
            {"update_id": 105, "message": {"message_id": 6, "chat": {"id": 42}, "photo": [{"file_id": "ok_img"}]}},
            {"update_id": 106, "message": {"message_id": 7, "chat": {"id": 42}, "photo": [{"file_id": "huge_img"}]}},
        ]
    ]

    def _mock_handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/getMe"):
            return httpx.Response(200, json={"ok": True, "result": {"id": 1, "username": "schemeproof_test_bot"}})
        if path.endswith("/getUpdates"):
            batch = updates_batches.pop(0) if updates_batches else []
            return httpx.Response(200, json={"ok": True, "result": batch})
        if path.endswith("/getFile"):
            fid = request.url.params.get("file_id")
            if fid == "huge_img":
                return httpx.Response(
                    200,
                    json={"ok": True, "result": {"file_id": fid, "file_path": "photos/huge.png", "file_size": 99_999_999}},
                )
            return httpx.Response(
                200,
                json={"ok": True, "result": {"file_id": fid, "file_path": "photos/ok.png", "file_size": len(png_bytes)}},
            )
        if "/file/" in path:
            return httpx.Response(200, content=png_bytes, headers={"Content-Type": "image/png"})
        if path.endswith("/sendMessage"):
            send_attempts["count"] += 1
            if send_attempts["count"] == 1:
                return httpx.Response(
                    429,
                    json={"ok": False, "error_code": 429, "parameters": {"retry_after": 0.1}},
                )
            body = json.loads(request.content.decode("utf-8"))
            sent_messages.append(body)
            return httpx.Response(200, json={"ok": True, "result": {"message_id": 500 + len(sent_messages)}})
        if path.endswith("/failSecret"):
            return httpx.Response(400, json={"ok": False, "description": f"Bad token {fake_token}"})
        return httpx.Response(404, json={"ok": False, "description": "Not found"})

    client = TelegramBotClient(
        SecretStr(fake_token),
        transport=httpx.MockTransport(_mock_handler),
        max_retries=2,
        sleep_fn=sleeps.append,
    )
    engine, factory, app = _build_env(Settings(_env_file=None, telegram_bot_token=fake_token))
    try:
        with caplog.at_level(logging.DEBUG):
            me = client.get_me()
            assert me["username"] == "schemeproof_test_bot"

            # Verify token scrubbing on API errors
            with pytest.raises(TelegramApiError) as exc_info:
                client._request_json("failSecret")
            assert fake_token not in str(exc_info.value)

            # Verify oversized media rejected before downloading
            with pytest.raises(TelegramApiError):
                client.fetch_file_bytes("huge_img")

            runner = TelegramPollingRunner(
                factory,
                Settings(_env_file=None, telegram_bot_token=fake_token, telegram_poll_interval_seconds=0.1),
                _StubOcr(scam_en),
                deduplicator=TelegramUpdateDeduplicator(),
                client=client,
            )
            handled = runner.poll_once(timeout_seconds=1)
            # 8 entries minus 1 duplicate update_id=102 => 7 processed
            assert handled == 7
            assert runner.processed_count == 7
            # 429 Retry-After triggered one retry sleep
            assert sleeps and sleeps[0] == pytest.approx(0.1)
            assert len(sent_messages) == 7

            # Verify website parity & EN/TE/HI replies & OTP redaction
            api_client = TestClient(app)
            web_en = api_client.post("/api/v1/verify", json={"message": scam_en, "channel": "WHATSAPP", "language": "en"}).json()["data"]
            texts = [m["text"] for m in sent_messages]
            assert web_en["verdict"] == "LIKELY_FAKE"
            assert "LIKELY FAKE" in texts[2] and f"{web_en['risk_score']}/100" in texts[2]  # EN text reply
            assert ("పీఎం" in texts[3] or "నకిలీ" in texts[3] or "మోసం" in texts[3]) and "100/100" in texts[3]  # TE reply
            assert ("पीएम" in texts[4] or "नकली" in texts[4] or "धोखा" in texts[4]) and "100/100" in texts[4]  # HI reply
            assert "LIKELY FAKE" in texts[5] and f"{web_en['risk_score']}/100" in texts[5]  # downloaded photo OCR + verify
            assert "445566" not in " ".join(texts)
            assert any(w in texts[6].lower() for w in ("exceeds", "could not", "failed", "bot", "image", "size"))

            # Verify start() and graceful stop()
            runner.start()
            assert runner.is_running is True
            time.sleep(0.15)
            runner.stop(timeout=3.0)
            assert runner.is_running is False

            assert fake_token not in caplog.text
    finally:
        client.close()
        app.dependency_overrides.clear()
        engine.dispose()


def test_r1_telegram_webhook_dedup_and_outbound_sent(monkeypatch):
    secret = "r1-wh-dedup-secret"
    fake_token = "111222333:AAWebhookTokenSecret"
    sent_calls: list[tuple[str | int, str]] = []

    class _FakeBotClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def fetch_file_bytes(self, _file_id: str):
            return _make_png(160, 80), "image/png"

        def send_message(self, chat_id, text, reply_to_message_id=None):
            sent_calls.append((chat_id, text))
            return {"message_id": 1}

        def close(self) -> None:
            pass

    monkeypatch.setattr("app.api.routes.verify.TelegramBotClient", _FakeBotClient)
    engine, _, app = _build_env(
        Settings(
            _env_file=None,
            telegram_mode="webhook",
            telegram_bot_token=fake_token,
            telegram_webhook_secret=secret,
        )
    )
    payload = {
        "update_id": 77701,
        "message": {
            "message_id": 99,
            "chat": {"id": 888},
            "text": "PM-KISAN gives ₹6,000 yearly at https://pmkisan.gov.in/",
        },
    }
    try:
        client = TestClient(app)
        first = client.post(
            "/api/v1/verify/telegram/webhook",
            headers={"X-Telegram-Bot-Api-Secret-Token": secret},
            json=payload,
        )
        assert first.status_code == 200
        assert first.json()["data"]["outbound_delivery"] == "sent"
        assert len(sent_calls) == 1

        dup = client.post(
            "/api/v1/verify/telegram/webhook",
            headers={"X-Telegram-Bot-Api-Secret-Token": secret},
            json=payload,
        )
        assert dup.status_code == 200
        assert dup.json()["data"]["outbound_delivery"] == "duplicate_ignored"
        assert len(sent_calls) == 1
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_telegram_start_welcome_greetings_webhook_cleanup_and_cli(caplog, capsys):
    fake_token = "555666777:AAFakeTokenNeverLeakMe"
    calls: list[tuple[str, str]] = []

    def _mock_handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        calls.append((request.method, path.rsplit("/", 1)[-1]))
        if path.endswith("/getMe"):
            return httpx.Response(200, json={"ok": True, "result": {"id": 42, "username": "Schemeprofbot"}})
        if path.endswith("/getWebhookInfo"):
            return httpx.Response(
                200,
                json={"ok": True, "result": {"url": "https://example.org/hook", "pending_update_count": 3}},
            )
        if path.endswith("/deleteWebhook"):
            body = json.loads(request.content.decode("utf-8"))
            assert body == {"drop_pending_updates": False}
            return httpx.Response(200, json={"ok": True, "result": True})
        if path.endswith("/getUpdates"):
            return httpx.Response(
                409,
                json={
                    "ok": False,
                    "error_code": 409,
                    "description": f"Conflict: terminated by other getUpdates ({fake_token})",
                },
            )
        return httpx.Response(404, json={"ok": False, "description": "Not found"})

    engine, factory, app = _build_env(Settings(_env_file=None, telegram_bot_token=fake_token))
    try:
        # 1. /start welcome and short greetings (EN/TE/HI) while preserving /verify hi -> validation_error
        with factory() as session:
            start_en = handle_telegram_update(
                session,
                {"message": {"message_id": 1, "chat": {"id": 10}, "text": "/start", "from": {"language_code": "en"}}},
            )
            assert start_en.action == "help"
            assert "Welcome to SchemeProof AI!" in start_en.reply_text
            assert "/verify" in start_en.reply_text

            start_te = handle_telegram_update(
                session,
                {"message": {"message_id": 2, "chat": {"id": 10}, "text": "/start", "from": {"language_code": "te"}}},
            )
            assert start_te.action == "help"
            assert start_te.language == "te"
            assert "స్వాగతం" in start_te.reply_text

            start_hi = handle_telegram_update(
                session,
                {"message": {"message_id": 3, "chat": {"id": 10}, "text": "/start", "from": {"language_code": "hi"}}},
            )
            assert start_hi.action == "help"
            assert start_hi.language == "hi"
            assert "स्वागत" in start_hi.reply_text

            for msg_text, expected_lang, marker in (
                ("hello", "en", "Welcome to SchemeProof AI!"),
                ("నమస్తే", "te", "స్వాగతం"),
                ("नमस्ते", "hi", "स्वागत"),
            ):
                greet = handle_telegram_update(
                    session,
                    {"message": {"message_id": 4, "chat": {"id": 10}, "text": msg_text}},
                )
                assert greet.action == "help"
                assert greet.language == expected_lang
                assert marker in greet.reply_text

            short_cmd = handle_telegram_update(
                session,
                {"message": {"message_id": 5, "chat": {"id": 10}, "text": "/verify hi"}},
            )
            assert short_cmd.action == "validation_error"

        # 2. prepare_polling clears webhook without dropping updates; 409 conflict scrubs token
        client = TelegramBotClient(
            SecretStr(fake_token),
            transport=httpx.MockTransport(_mock_handler),
            max_retries=0,
        )
        try:
            runner = TelegramPollingRunner(
                factory,
                Settings(_env_file=None, telegram_bot_token=fake_token),
                _StubOcr("unused"),
                client=client,
            )
            with caplog.at_level(logging.INFO):
                me = runner.prepare_polling()
                assert me["username"] == "Schemeprofbot"
                assert ("GET", "getMe") in calls
                assert ("POST", "deleteWebhook") in calls

                with pytest.raises(TelegramApiError) as exc_info:
                    runner.poll_once(timeout_seconds=1)
                assert exc_info.value.status_code == 409
                assert "Conflict" in str(exc_info.value)
                assert fake_token not in str(exc_info.value)

                assert fake_token not in caplog.text
        finally:
            client.close()

        # 3. Standalone CLI: missing token exits 2; --check-only inspects bot & webhook safely
        rc_missing = run_telegram_bot_cli(
            ["--check-only"],
            app_settings=Settings(_env_file=None, telegram_bot_token=None),
        )
        assert rc_missing == 2
        captured_missing = capsys.readouterr()
        assert "TELEGRAM_BOT_TOKEN" in captured_missing.err

        rc_check = run_telegram_bot_cli(
            ["--check-only"],
            app_settings=Settings(_env_file=None, telegram_bot_token=fake_token),
            transport=httpx.MockTransport(_mock_handler),
        )
        assert rc_check == 0
        captured_check = capsys.readouterr()
        assert "@Schemeprofbot" in captured_check.out
        assert "active" in captured_check.out
        assert "pending_updates=3" in captured_check.out
        assert fake_token not in captured_check.out
        assert fake_token not in captured_check.err
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
