"""Phase 4 tests: Screenshot OCR preprocessing, image validation, and Telegram/WhatsApp adapters."""

from __future__ import annotations

import base64
import struct
import subprocess
import sys
import time
import urllib.request
import zlib

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes.verify import get_ocr_engine
from app.core.config import Settings
from app.core.database import get_db
from app.db.seed import seed_database
from app.main import create_app
from app.models import Base
from app.verification import (
    ImageValidationError,
    OcrExtractionError,
    OcrExtractionResult,
    UnavailableOcrEngine,
    ValidatedImage,
    VerificationVerdict,
    WindowsWinRtOcrEngine,
    handle_telegram_update,
    handle_whatsapp_payload,
    preprocess_ocr_text,
    validate_uploaded_image,
)


def _make_minimal_png(width: int = 120, height: int = 80) -> bytes:
    ihdr_data = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)

    def _chunk(tag: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    raw_scanline = b"\x00" + (b"\xff\xff\xff" * width)
    idat_data = zlib.compress(raw_scanline * min(height, 4))
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr_data) + _chunk(b"IDAT", idat_data) + _chunk(b"IEND", b"")


def _make_minimal_jpeg(width: int = 160, height: int = 90) -> bytes:
    sof0_payload = struct.pack(">BHHB", 8, height, width, 1) + b"\x01\x11\x00"
    sof0 = b"\xff\xc0" + struct.pack(">H", len(sof0_payload) + 2) + sof0_payload
    sos = b"\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00"
    return b"\xff\xd8" + sof0 + sos + b"\x00\x00\xff\xd9"


def _make_minimal_webp(width: int = 200, height: int = 120) -> bytes:
    # Minimal valid VP8L lossless bitstream header inside RIFF WEBP container.
    bits = ((width - 1) & 0x3FFF) | (((height - 1) & 0x3FFF) << 14)
    vp8l_payload = b"\x2f" + struct.pack("<I", bits) + b"\x00\x00\x00"
    chunk = b"VP8L" + struct.pack("<I", len(vp8l_payload)) + vp8l_payload
    if len(vp8l_payload) % 2 == 1:
        chunk += b"\x00"
    riff_size = 4 + len(chunk)
    return b"RIFF" + struct.pack("<I", riff_size) + b"WEBP" + chunk


class _StubOcrEngine:
    name = "stub_ocr_engine"

    def __init__(self, raw_text: str, *, fail_with: Exception | None = None) -> None:
        self.raw_text = raw_text
        self.fail_with = fail_with
        self.calls = 0

    def is_available(self) -> bool:
        return True

    def supported_languages(self) -> tuple[str, ...]:
        return ("eng", "tel", "hin")

    def extract_text(self, image: ValidatedImage, *, language: str = "en") -> OcrExtractionResult:
        self.calls += 1
        if self.fail_with is not None:
            raise self.fail_with
        return OcrExtractionResult(
            raw_text=self.raw_text,
            engine_name=self.name,
            detected_languages=("eng",),
            warnings=(),
        )


def _build_phase4_app(settings_override: Settings | None = None):
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fks(dbapi_conn, _record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as seed_session:
        seed_database(seed_session)

    app = create_app(settings_override or Settings(_env_file=None))

    def _override_get_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    return engine, factory, app


@pytest.fixture
def phase4_env():
    engine, factory, app = _build_phase4_app()
    try:
        yield TestClient(app), factory, app
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_ocr_preprocessing_removes_chrome_repairs_urls_and_preserves_raw_text():
    noisy_ocr = (
        "9:41 5G 84%\n"
        "Forwarded many times\n"
        "Today\n"
        "| U R G E N T  P M - K I S A N Diwali Bonus ₹₹ 6,000! |\n"
        "Pay ₹199 processing fee via U P I and share O T P 482913 or Aadhaar 1234 5678 9012\n"
        "h t t p s : / / pmkisan-bonus , xyz / apply\n"
        "10:42 AM ✓✓\n"
        "Type a message\n"
    )
    prep = preprocess_ocr_text(noisy_ocr)

    # Raw text preserved separately before chrome stripping & URL repairs.
    assert "Forwarded many times" in prep.raw_ocr_text
    assert "h t t p s : / / pmkisan-bonus , xyz / apply" in prep.raw_ocr_text

    # Normalized text cleaned of chrome lines & repaired for analyzers.
    assert "Type a message" not in prep.normalized_ocr_text
    assert "Forwarded many times" not in prep.normalized_ocr_text
    assert "https://pmkisan-bonus.xyz/apply" in prep.normalized_ocr_text
    assert "PM-KISAN" in prep.normalized_ocr_text
    assert "UPI" in prep.normalized_ocr_text
    assert "OTP" in prep.normalized_ocr_text
    assert "removed_messenger_ui_chrome" in prep.repairs_applied
    assert "repaired_ocr_url_tokens" in prep.repairs_applied

    with pytest.raises(ImageValidationError) as exc_info:
        preprocess_ocr_text("9:41\nToday\nType a message")
    assert exc_info.value.status_code == 422


def test_image_validation_accepts_png_jpeg_webp_and_rejects_invalid_uploads():
    png_ok = validate_uploaded_image(_make_minimal_png(140, 90), content_type="image/png", filename="shot.png")
    assert png_ok.media_type == "image/png"
    assert (png_ok.width, png_ok.height) == (140, 90)

    jpg_ok = validate_uploaded_image(_make_minimal_jpeg(240, 120), content_type="image/jpg", filename="shot.jpg")
    assert jpg_ok.media_type == "image/jpeg"
    assert (jpg_ok.width, jpg_ok.height) == (240, 120)

    webp_ok = validate_uploaded_image(_make_minimal_webp(320, 180), content_type="image/webp")
    assert webp_ok.media_type == "image/webp"
    assert (webp_ok.width, webp_ok.height) == (320, 180)

    # Empty upload -> 400
    with pytest.raises(ImageValidationError) as empty_err:
        validate_uploaded_image(b"")
    assert empty_err.value.status_code == 400

    # Oversized upload -> 413
    with pytest.raises(ImageValidationError) as size_err:
        validate_uploaded_image(_make_minimal_png(100, 100), max_bytes=40)
    assert size_err.value.status_code == 413

    # HTML/SVG spoofed as .png -> 415
    with pytest.raises(ImageValidationError) as html_err:
        validate_uploaded_image(b"<html><body>Not an image</body></html>", content_type="image/png", filename="fake.png")
    assert html_err.value.status_code == 415

    # MIME mismatch (PNG bytes declared as JPEG) -> 415
    with pytest.raises(ImageValidationError) as mismatch_err:
        validate_uploaded_image(_make_minimal_png(100, 100), content_type="image/jpeg")
    assert mismatch_err.value.status_code == 415

    # Truncated PNG -> 422
    with pytest.raises(ImageValidationError) as corrupt_err:
        validate_uploaded_image(b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR" + b"\x00" * 30)
    assert corrupt_err.value.status_code == 422

    # Too small / extreme dimensions -> 422
    with pytest.raises(ImageValidationError) as tiny_err:
        validate_uploaded_image(_make_minimal_png(10, 10))
    assert tiny_err.value.status_code == 422

    with pytest.raises(ImageValidationError) as huge_err:
        validate_uploaded_image(_make_minimal_png(7000, 7000))
    assert huge_err.value.status_code == 422


def test_screenshot_verify_endpoint_supports_json_raw_multipart_and_redacts_pii(phase4_env):
    client, _, app = phase4_env
    stub = _StubOcrEngine(
        "9:41 5G 90%\n"
        "Forwarded many times\n"
        "URGENT PM-KISAN update! Pay ₹199 processing fee via U P I.\n"
        "Send OTP 654321 and mobile 9876543210 on h t t p : / / pmkisan-claim , xyz / pay\n"
        "Type a message"
    )
    app.dependency_overrides[get_ocr_engine] = lambda: stub

    status_res = client.get("/api/v1/verify/ocr/status")
    assert status_res.status_code == 200
    assert status_res.json()["data"]["available"] is True
    assert status_res.json()["data"]["engine"] == "stub_ocr_engine"

    png_bytes = _make_minimal_png(240, 140)

    # 1. JSON base64 upload
    res_json = client.post(
        "/api/v1/verify/screenshot",
        json={
            "image_base64": "data:image/png;base64," + base64.b64encode(png_bytes).decode("ascii"),
            "filename": "whatsapp_scam.png",
            "language": "en",
        },
    )
    assert res_json.status_code == 200
    assert res_json.headers["cache-control"] == "no-store"
    body = res_json.json()["data"]
    assert body["ocr"]["engine"] == "stub_ocr_engine"
    assert body["ocr"]["image_media_type"] == "image/png"
    assert body["ocr"]["image_width"] == 240
    assert "654321" not in res_json.text
    assert "9876543210" not in res_json.text
    assert "[redacted-code]" in body["ocr"]["normalized_ocr_text"]
    assert "[redacted-digits]" in body["ocr"]["normalized_ocr_text"]
    assert "Type a message" not in body["ocr"]["normalized_ocr_text"]
    assert "Type a message" in body["ocr"]["removed_chrome_lines"]
    assert body["verification"]["channel"] == "OCR_TEXT"
    assert body["verification"]["verdict"] == "LIKELY_FAKE"
    assert body["verification"]["risk_score"] >= 50
    assert body["verification"]["confidence_level"] in {"HIGH", "MEDIUM"}
    assert len(body["verification"]["highlight_spans"]) >= 1

    # 2. Raw binary image/png upload
    res_raw = client.post(
        "/api/v1/verify/screenshot?language=en",
        content=png_bytes,
        headers={"Content-Type": "image/png"},
    )
    assert res_raw.status_code == 200
    assert res_raw.json()["data"]["verification"]["verdict"] == "LIKELY_FAKE"

    # 3. Multipart upload without python-multipart dependency
    boundary = "----SchemeProofBoundary741"
    multipart_body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="language"\r\n\r\nen\r\n'
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="capture.png"\r\n'
        f"Content-Type: image/png\r\n\r\n"
    ).encode("utf-8") + png_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")
    res_mp = client.post(
        "/api/v1/verify/screenshot",
        content=multipart_body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    assert res_mp.status_code == 200
    assert res_mp.json()["data"]["verification"]["verdict"] == "LIKELY_FAKE"
    assert stub.calls == 3


def test_screenshot_endpoint_error_paths_and_scoped_size_limit(phase4_env):
    client, _, app = phase4_env
    png_bytes = _make_minimal_png(120, 90)

    # 1. Unavailable OCR returns 503 honestly instead of fabricating text.
    unavailable = UnavailableOcrEngine(
        "No local OCR engine is installed.",
        setup_hint="Install Tesseract OCR.",
    )
    app.dependency_overrides[get_ocr_engine] = lambda: unavailable
    res_unavail = client.post(
        "/api/v1/verify/screenshot",
        content=png_bytes,
        headers={"Content-Type": "image/png"},
    )
    assert res_unavail.status_code == 503
    assert "Tesseract OCR" in res_unavail.json()["error"]["message"]

    # 2. OCR engine extraction error returns 502 cleanly.
    failing = _StubOcrEngine("unused", fail_with=OcrExtractionError("Decoder crash"))
    app.dependency_overrides[get_ocr_engine] = lambda: failing
    res_fail = client.post(
        "/api/v1/verify/screenshot",
        content=png_bytes,
        headers={"Content-Type": "image/png"},
    )
    assert res_fail.status_code == 502

    # 3. Unsupported image media type -> 415
    res_unsupported = client.post(
        "/api/v1/verify/screenshot",
        content=b"<svg></svg>",
        headers={"Content-Type": "image/svg+xml"},
    )
    assert res_unsupported.status_code == 415

    # 4. Non-screenshot routes still enforce the tight default max_request_body_bytes (413).
    oversized_text = client.post(
        "/api/v1/verify",
        json={"message": "PM-KISAN " + ("A" * 70000), "channel": "WHATSAPP", "language": "en"},
    )
    assert oversized_text.status_code == 413


def test_real_windows_winrt_ocr_end_to_end_when_available(tmp_path):
    if sys.platform != "win32":
        pytest.skip("Windows WinRT OCR test only applies on Windows hosts.")
    win_engine = WindowsWinRtOcrEngine()
    if not win_engine.is_available():
        pytest.skip("Windows WinRT OCR recognizer languages unavailable in this environment.")

    png_path = tmp_path / "real_scam_screenshot.png"
    ps_script = (
        "Add-Type -AssemblyName System.Drawing; "
        "$bmp = New-Object System.Drawing.Bitmap 1100, 240; "
        "$g = [System.Drawing.Graphics]::FromImage($bmp); "
        "$g.Clear([System.Drawing.Color]::White); "
        "$font = New-Object System.Drawing.Font('Arial', 24); "
        "$g.DrawString('URGENT PM-KISAN bonus Rs 6000! Pay Rs 199 fee via UPI and share OTP 445566.', "
        "$font, [System.Drawing.Brushes]::Black, 20, 80); "
        f"$bmp.Save('{str(png_path)}', [System.Drawing.Imaging.ImageFormat]::Png); "
        "$g.Dispose(); $bmp.Dispose()"
    )
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_script],
        check=True,
        capture_output=True,
        text=True,
        timeout=15,
    )
    real_png_bytes = png_path.read_bytes()

    engine, _, app = _build_phase4_app(Settings(_env_file=None, ocr_engine="windows_ocr"))
    try:
        client = TestClient(app)
        res = client.post(
            "/api/v1/verify/screenshot",
            content=real_png_bytes,
            headers={"Content-Type": "image/png"},
        )
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["ocr"]["engine"] == "windows_winrt_ocr"
        assert "445566" not in res.text
        assert data["verification"]["channel"] == "OCR_TEXT"
        assert data["verification"]["verdict"] == "LIKELY_FAKE"
        assert data["verification"]["risk_score"] >= 45
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_telegram_adapter_commands_multilingual_pii_and_webhook_security(monkeypatch):
    def _fail_urlopen(*_args, **_kwargs):
        raise AssertionError("Telegram adapter/webhook must never make outbound network calls.")

    monkeypatch.setattr(urllib.request, "urlopen", _fail_urlopen)

    # 1. Unit tests for Telegram update adapter (help, /verify, TE, HI, unsupported media, validation error)
    engine, factory, app = _build_phase4_app()
    try:
        with factory() as session:
            help_reply = handle_telegram_update(
                session,
                {"message": {"message_id": 10, "chat": {"id": 9001}, "text": "/start", "from": {"language_code": "en"}}},
            )
            assert help_reply.action == "help"
            assert "/verify" in help_reply.reply_text

            photo_only = handle_telegram_update(
                session,
                {"message": {"message_id": 11, "chat": {"id": 9001}, "photo": [{"file_id": "abc"}]}},
            )
            assert photo_only.action == "unsupported"
            assert "/api/v1/verify/screenshot" in photo_only.reply_text

            short_reply = handle_telegram_update(
                session,
                {"message": {"message_id": 12, "chat": {"id": 9001}, "text": "/verify hi"}},
            )
            assert short_reply.action == "validation_error"

            scam_reply = handle_telegram_update(
                session,
                {
                    "message": {
                        "message_id": 13,
                        "chat": {"id": 9001},
                        "text": (
                            "/verify PM-KISAN bonus! Pay ₹199 processing fee via UPI, "
                            "send OTP 998877 & phone 9876543210 to http://pmkisan-gift.xyz/win"
                        ),
                    }
                },
            )
            assert scam_reply.action == "verified"
            assert scam_reply.verification is not None
            assert scam_reply.verification.verdict == VerificationVerdict.LIKELY_FAKE
            assert "998877" not in scam_reply.reply_text
            assert "9876543210" not in scam_reply.reply_text
            assert "Risk Score:" in scam_reply.reply_text
            assert len(scam_reply.reply_text) <= 4096

            te_reply = handle_telegram_update(
                session,
                {
                    "message": {
                        "message_id": 14,
                        "chat": {"id": 9001},
                        "text": "/verify_te పీఎం కిసాన్ అర్హత కలిగిన రైతు కుటుంబాలకు సంవత్సరానికి రూ. 6,000 అందిస్తుంది. https://pmkisan.gov.in/",
                    }
                },
            )
            assert te_reply.action == "verified"
            assert te_reply.language == "te"
            assert te_reply.verification is not None
            assert te_reply.verification.verdict == VerificationVerdict.LIKELY_GENUINE
            assert "https://pmkisan.gov.in/" in te_reply.reply_text

            hi_reply = handle_telegram_update(
                session,
                {
                    "message": {
                        "message_id": 15,
                        "chat": {"id": 9001},
                        "text": "/verify_hi पीएम किसान बोनस पाने के लिए अभी 199 रुपये फीस भरें और OTP बताएं http://pmkisan-gift.xyz/",
                    }
                },
            )
            assert hi_reply.action == "verified"
            assert hi_reply.language == "hi"
            assert hi_reply.verification is not None
            assert hi_reply.verification.verdict == VerificationVerdict.LIKELY_FAKE
    finally:
        app.dependency_overrides.clear()
        engine.dispose()

    # 2. Unconfigured webhook -> 503
    unconf_engine, _, unconf_app = _build_phase4_app(Settings(_env_file=None))
    try:
        unconf_client = TestClient(unconf_app)
        res_503 = unconf_client.post(
            "/api/v1/verify/telegram/webhook",
            json={"message": {"chat": {"id": 1}, "text": "/start"}},
        )
        assert res_503.status_code == 503
    finally:
        unconf_app.dependency_overrides.clear()
        unconf_engine.dispose()

    # 3. Configured webhook validates secret token without leaking secret and avoids network calls.
    secret_val = "tg-webhook-secret-check-value"
    conf_engine, _, conf_app = _build_phase4_app(
        Settings(
            _env_file=None,
            telegram_bot_token="123456:TEST_BOT_TOKEN_PLACEHOLDER",
            telegram_webhook_secret=secret_val,
        )
    )
    try:
        conf_client = TestClient(conf_app)
        bad_secret = conf_client.post(
            "/api/v1/verify/telegram/webhook",
            headers={"X-Telegram-Bot-Api-Secret-Token": "wrong-token"},
            json={"message": {"chat": {"id": 1}, "text": "/start"}},
        )
        assert bad_secret.status_code == 403
        assert secret_val not in bad_secret.text

        ok_res = conf_client.post(
            "/api/v1/verify/telegram/webhook",
            headers={"X-Telegram-Bot-Api-Secret-Token": secret_val},
            json={
                "message": {
                    "message_id": 22,
                    "chat": {"id": 4455},
                    "text": "PM-KISAN gives Rs 6,000 per year in 3 installments. Official site: https://pmkisan.gov.in/",
                }
            },
        )
        assert ok_res.status_code == 200
        assert ok_res.headers["cache-control"] == "no-store"
        payload = ok_res.json()["data"]
        assert payload["action"] == "verified"
        assert payload["verdict"] == "LIKELY_GENUINE"
        assert payload["outbound_delivery"] == "not_attempted_local_mode"
        assert secret_val not in ok_res.text
        assert "TEST_BOT_TOKEN_PLACEHOLDER" not in ok_res.text
    finally:
        conf_app.dependency_overrides.clear()
        conf_engine.dispose()


def test_whatsapp_adapter_normalized_and_cloud_api_payloads(phase4_env):
    client, factory, _ = phase4_env
    with factory() as session:
        fake_wa = handle_whatsapp_payload(
            session,
            {
                "from": "919999999999",
                "message_id": "wamid.001",
                "language": "en",
                "text": (
                    "PM-KISAN instant ₹6,000 prize! Pay ₹150 processing fee on http://pmkisan-prize.xyz/ "
                    "and share OTP 112233."
                ),
            },
        )
        assert fake_wa.platform == "whatsapp"
        assert fake_wa.action == "verified"
        assert fake_wa.verification is not None
        assert fake_wa.verification.verdict == VerificationVerdict.LIKELY_FAKE
        assert "112233" not in fake_wa.reply_text
        assert "*SchemeProof AI Verification*" in fake_wa.reply_text

        # Meta Cloud API nested webhook payload shape
        cloud_payload = {
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "messages": [
                                    {
                                        "from": "918888888888",
                                        "id": "wamid.cloud.002",
                                        "type": "text",
                                        "text": {
                                            "body": (
                                                "PM-KISAN provides ₹6,000 per year in three installments of ₹2,000 via DBT. "
                                                "Verify only at https://pmkisan.gov.in/"
                                            )
                                        },
                                    }
                                ]
                            }
                        }
                    ]
                }
            ]
        }
        genuine_wa = handle_whatsapp_payload(session, cloud_payload)
        assert genuine_wa.action == "verified"
        assert genuine_wa.chat_id == "918888888888"
        assert genuine_wa.reply_to_message_id == "wamid.cloud.002"
        assert genuine_wa.verification is not None
        assert genuine_wa.verification.verdict == VerificationVerdict.LIKELY_GENUINE
        assert "https://pmkisan.gov.in/" in genuine_wa.reply_text

        # Unverified vague claim remains UNKNOWN_NEEDS_REVIEW
        unknown_wa = handle_whatsapp_payload(
            session,
            {"text": "New village welfare scholarship grant announced, contact local office next week."},
        )
        assert unknown_wa.action == "verified"
        assert unknown_wa.verification is not None
        assert unknown_wa.verification.verdict == VerificationVerdict.UNKNOWN_NEEDS_REVIEW

        # Non-text image without caption -> unsupported guidance
        media_wa = handle_whatsapp_payload(
            session,
            {
                "entry": [
                    {
                        "changes": [
                            {"value": {"messages": [{"from": "917777777777", "id": "wamid.003", "type": "audio"}]}}
                        ]
                    }
                ]
            },
        )
        assert media_wa.action == "unsupported"

    # Normal text /api/v1/verify remains fast (< 5s).
    t0 = time.perf_counter()
    res = client.post(
        "/api/v1/verify",
        json={
            "message": "PM-KISAN provides ₹6,000 per year via DBT. Check https://pmkisan.gov.in/",
            "channel": "WHATSAPP",
            "language": "en",
        },
    )
    elapsed = time.perf_counter() - t0
    assert res.status_code == 200
    assert elapsed < 5.0


def test_text_and_screenshot_verification_consistency_and_hindi_support(phase4_env):
    client, _, app = phase4_env
    cases = [
        (
            "en",
            "Under PM-KISAN, eligible landholding farmer families receive ₹6,000 per year in three installments of ₹2,000 via DBT. Official portal: https://pmkisan.gov.in/",
            "LIKELY_GENUINE",
        ),
        (
            "hi",
            "तत्काल सूचना! पीएम-किसान बोनस ₹6,000 पाने के लिए अभी ₹199 रजिस्ट्रेशन फीस UPI से भरें और OTP बताएं http://pmkisan-bonus.xyz/pay",
            "LIKELY_FAKE",
        ),
    ]
    png_bytes = _make_minimal_png(240, 120)

    for lang, text, expected_verdict in cases:
        app.dependency_overrides[get_ocr_engine] = lambda t=text: _StubOcrEngine(t)

        t0 = time.perf_counter()
        text_res = client.post(
            "/api/v1/verify",
            json={"message": text, "channel": "WHATSAPP", "language": lang},
        )
        ocr_res = client.post(
            "/api/v1/verify/screenshot",
            json={
                "image_base64": base64.b64encode(png_bytes).decode("ascii"),
                "filename": f"sample_{lang}.png",
                "content_type": "image/png",
                "language": lang,
            },
        )
        elapsed = time.perf_counter() - t0

        assert text_res.status_code == 200
        assert ocr_res.status_code == 200
        assert elapsed < 5.0

        text_data = text_res.json()["data"]
        ocr_data = ocr_res.json()["data"]["verification"]

        assert text_data["language"] == lang
        assert ocr_data["language"] == lang
        assert text_data["verdict"] == expected_verdict
        assert ocr_data["verdict"] == expected_verdict
        assert text_data["risk_score"] == ocr_data["risk_score"]
        assert text_data["confidence_level"] == ocr_data["confidence_level"]
        assert [s["slug"] for s in text_data["matched_schemes"]] == [
            s["slug"] for s in ocr_data["matched_schemes"]
        ]
        assert [s["url"] for s in text_data["official_sources"]] == [
            s["url"] for s in ocr_data["official_sources"]
        ]
