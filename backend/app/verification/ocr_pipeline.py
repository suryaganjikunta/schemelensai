"""Screenshot image validation, OCR noise preprocessing, and pluggable OCR adapters (Phase 4)."""

from __future__ import annotations

import atexit
import base64
import json
import logging
import os
import queue
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.core.config import Settings
from app.verification.normalizer import (
    MAX_MESSAGE_LENGTH,
    MIN_MESSAGE_LENGTH,
    _CONTROL_CHARS_KEEP_NL_RE,
    _CONFUSABLE_SPACES_RE,
    _INVISIBLE_EVASION_RE,
    _normalize_styled_ascii_chars,
    normalize_for_analysis,
)
from app.verification.types import VerificationLanguage

logger = logging.getLogger(__name__)

ALLOWED_IMAGE_MEDIA_TYPES: tuple[str, ...] = ("image/png", "image/jpeg", "image/webp")
_MEDIA_TYPE_TO_EXT = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/webp": "webp",
}

MIN_IMAGE_DIMENSION = 32
MAX_IMAGE_DIMENSION = 6000
MAX_IMAGE_PIXELS = 25_000_000
DEFAULT_MAX_SCREENSHOT_BYTES = 5_242_880

# Mobile status-bar / WhatsApp / Telegram UI chrome lines removed safely during OCR preprocessing.
_CHROME_ONLY_LINE_RE = re.compile(
    r"(?i)^\s*(?:"
    r"\d{1,2}:\d{2}(?:\s*[AP]M)?(?:\s*(?:lte|volte|wifi|wi-fi|4g|5g|3g|h\+|\d{1,3}%|[✓✔]+))*|"
    r"(?:lte|volte|wi-fi|wifi|4g|5g|3g)(?:\s+(?:lte|volte|wi-fi|wifi|4g|5g|3g|\d{1,3}%))*|"
    r"\d{1,3}%|"
    r"type\s+a\s+message|write\s+a\s+message|message|online|typing\.\.\.|"
    r"last\s+seen\s+(?:today|yesterday|at)\b[^\n]{0,40}|"
    r"today|yesterday|forwarded(?:\s+many\s+times)?|"
    r"search|mute|unread\s+messages?|"
    r"[✓✔]{1,2}|[←→⋮•·]+|"
    r"(?:mon|tue|wed|thu|fri|sat|sun),?\s+\d{1,2}\s+[a-z]{3,9}"
    r")\s*$"
)
_TRAILING_TIMESTAMP_TICKS_RE = re.compile(r"\s+\d{1,2}:\d{2}(?:\s*[AP]M)?(?:\s*[✓✔]{1,2})?\s*$", re.IGNORECASE)
_EDGE_PIPE_NOISE_RE = re.compile(r"^\s*[\[\]|│¦]+\s*|\s*[\[\]|│¦]+\s*$")
_REPEATED_CURRENCY_NOISE_RE = re.compile(r"₹{2,}")
_REPEATED_DOTS_RE = re.compile(r"\.{4,}")
_OCR_COMMA_GOV_DOMAIN_RE = re.compile(
    r"(?i)\b([a-z0-9-]+)\s*[,;]\s*(gov|nic|org|co|ac|edu)\s*[.,;]\s*(in)\b"
)
_OCR_COMMA_KNOWN_TLD_RE = re.compile(
    r"(?i)\b([a-z0-9-]+)\s*,\s*(com|org|net|info|xyz|top|click|tk|ml|ga|cf|gq|buzz|work|loan|win|icu|vip|site|online|ly|me|gl|io|app|apk|in)(?=/|\s|$)"
)
_SPACED_SCHEME_OCR_RE = re.compile(r"(?i)\bh\s*t\s*t\s*p\s*(s?)\s*:\s*/\s*/\s*")
_SPACED_WWW_OCR_RE = re.compile(r"(?i)\bw\s+w\s+w\s*\.\s*")
_OCR_SPACED_KEYWORDS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)\bO\s+T\s+P\b"), "OTP"),
    (re.compile(r"(?i)\bU\s+P\s+I\b"), "UPI"),
    (re.compile(r"(?i)\bK\s+Y\s+C\b"), "KYC"),
    (re.compile(r"(?i)\be\s*-\s*K\s+Y\s+C\b"), "e-KYC"),
    (re.compile(r"(?i)\bP\s+M\s*-\s*K\s+I\s+S\s+A\s+N\b"), "PM-KISAN"),
)

_WINDOWS_OCR_PS_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$b64 = [Console]::In.ReadToEnd()
if ([string]::IsNullOrWhiteSpace($b64)) {
    throw "Empty image payload."
}
$bytes = [Convert]::FromBase64String($b64.Trim())
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Storage.Streams, ContentType=WindowsRuntime]
$null = [Windows.Storage.Streams.DataWriter, Windows.Storage.Streams, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]
function Invoke-WinRtAsync($op, [Type]$resultType) {
    $task = $asTaskGeneric.MakeGenericMethod($resultType).Invoke($null, @($op))
    return $task.GetAwaiter().GetResult()
}
$mem = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
$writer = New-Object Windows.Storage.Streams.DataWriter($mem.GetOutputStreamAt(0))
$writer.WriteBytes($bytes)
$null = Invoke-WinRtAsync ($writer.StoreAsync()) ([uint32])
$mem.Seek(0)
$decoder = Invoke-WinRtAsync ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($mem)) ([Windows.Graphics.Imaging.BitmapDecoder])
$sbmp = Invoke-WinRtAsync ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $engine) {
    $langs = [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages
    if ($langs.Count -gt 0) {
        $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($langs[0])
    }
}
if ($null -eq $engine) {
    throw "No Windows OCR recognizer language is available."
}
$ocrResult = Invoke-WinRtAsync ($engine.RecognizeAsync($sbmp)) ([Windows.Media.Ocr.OcrResult])
if ($ocrResult.Lines.Count -gt 0) {
    ($ocrResult.Lines | ForEach-Object { $_.Text }) -join "`n"
} else {
    $ocrResult.Text
}
"""


class ImageValidationError(ValueError):
    """Typed upload validation error mapping cleanly to HTTP 400/413/415/422."""

    def __init__(self, message: str, *, status_code: int = 422, code: str = "validation_error") -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code


class OcrUnavailableError(RuntimeError):
    """Raised when screenshot OCR is requested without a working local OCR engine."""

    def __init__(self, message: str, *, setup_hint: str) -> None:
        super().__init__(message)
        self.setup_hint = setup_hint


class OcrLanguageUnsupportedError(OcrUnavailableError):
    """Raised when OCR engine is installed but lacks the requested script pack (e.g., tel/hin)."""


class OcrExtractionError(RuntimeError):
    """Raised when an available OCR engine fails while reading a valid image."""


@dataclass(frozen=True)
class ValidatedImage:
    data: bytes
    media_type: str
    extension: str
    width: int
    height: int
    size_bytes: int
    filename: str | None = None


@dataclass(frozen=True)
class OcrPreprocessResult:
    raw_ocr_text: str
    normalized_ocr_text: str
    removed_chrome_lines: tuple[str, ...]
    repairs_applied: tuple[str, ...]


@dataclass(frozen=True)
class OcrExtractionResult:
    raw_text: str
    engine_name: str
    detected_languages: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    duration_ms: float = 0.0


@dataclass(frozen=True)
class OcrPrewarmStatus:
    ready: bool
    engine_name: str
    supported_languages: tuple[str, ...]
    startup_ms: float
    error: str | None = None


@dataclass(frozen=True)
class OcrCapabilityStatus:
    available: bool
    engine: str
    supported_formats: tuple[str, ...]
    supported_languages: tuple[str, ...]
    max_upload_bytes: int
    setup_hint: str | None = None
    ocr_ready: bool = False
    startup_prewarm_ms: float | None = None
    missing_languages: tuple[str, ...] = ()


class OcrEngine(Protocol):
    name: str

    def is_available(self) -> bool:
        ...

    def supported_languages(self) -> tuple[str, ...]:
        ...

    def extract_text(
        self,
        image: ValidatedImage,
        *,
        language: VerificationLanguage = "en",
    ) -> OcrExtractionResult:
        ...


def _normalize_declared_content_type(content_type: str | None) -> str | None:
    if not content_type:
        return None
    base = content_type.split(";", 1)[0].strip().lower()
    if not base:
        return None
    if base == "image/jpg":
        return "image/jpeg"
    return base


def _parse_png_dimensions(data: bytes) -> tuple[int, int]:
    if len(data) < 45 or not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ImageValidationError("Malformed or truncated PNG image.", status_code=422, code="invalid_image")

    offset = 8
    width: int | None = None
    height: int | None = None
    has_idat = False
    has_iend = False

    while offset + 12 <= len(data):
        chunk_len = struct.unpack(">I", data[offset : offset + 4])[0]
        chunk_type = data[offset + 4 : offset + 8]
        data_start = offset + 8
        data_end = data_start + chunk_len
        if data_end + 4 > len(data):
            raise ImageValidationError("Truncated PNG chunk structure.", status_code=422, code="invalid_image")

        if offset == 8:
            if chunk_type != b"IHDR" or chunk_len != 13:
                raise ImageValidationError("PNG missing valid IHDR header.", status_code=422, code="invalid_image")
            width, height = struct.unpack(">II", data[data_start : data_start + 8])
        elif chunk_type == b"IDAT":
            has_idat = True
        elif chunk_type == b"IEND":
            has_iend = True
            break

        offset = data_end + 4

    if width is None or height is None or not has_idat or not has_iend:
        raise ImageValidationError("Corrupted or incomplete PNG image.", status_code=422, code="invalid_image")
    return width, height


def _parse_jpeg_dimensions(data: bytes) -> tuple[int, int]:
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        raise ImageValidationError("Malformed JPEG image.", status_code=422, code="invalid_image")

    idx = 2
    size = len(data)
    sof_markers = {
        0xC0, 0xC1, 0xC2, 0xC3,
        0xC5, 0xC6, 0xC7,
        0xC9, 0xCA, 0xCB,
        0xCD, 0xCE, 0xCF,
    }
    width: int | None = None
    height: int | None = None
    saw_sos = False

    while idx < size:
        if data[idx] != 0xFF:
            raise ImageValidationError("Corrupted JPEG marker stream.", status_code=422, code="invalid_image")
        while idx < size and data[idx] == 0xFF:
            idx += 1
        if idx >= size:
            break
        marker = data[idx]
        idx += 1

        if marker == 0x00 or (0xD0 <= marker <= 0xD7) or marker == 0x01:
            continue
        if marker == 0xD9:
            break
        if idx + 2 > size:
            raise ImageValidationError("Truncated JPEG segment.", status_code=422, code="invalid_image")
        seg_len = struct.unpack(">H", data[idx : idx + 2])[0]
        if seg_len < 2 or idx + seg_len > size:
            raise ImageValidationError("Invalid JPEG segment length.", status_code=422, code="invalid_image")
        if marker in sof_markers:
            if seg_len < 7:
                raise ImageValidationError("Invalid JPEG SOF frame.", status_code=422, code="invalid_image")
            height, width = struct.unpack(">HH", data[idx + 3 : idx + 7])
        if marker == 0xDA:
            saw_sos = True
            break
        idx += seg_len

    if width is None or height is None or not saw_sos or b"\xff\xd9" not in data[idx:]:
        raise ImageValidationError("Corrupted or incomplete JPEG image.", status_code=422, code="invalid_image")
    return width, height


def _parse_webp_dimensions(data: bytes) -> tuple[int, int]:
    if len(data) < 25 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise ImageValidationError("Malformed WebP image.", status_code=422, code="invalid_image")

    chunk_id = data[12:16]
    if chunk_id == b"VP8 " and len(data) >= 30:
        if data[23:26] != b"\x9d\x01\x2a":
            raise ImageValidationError("Invalid WebP VP8 bitstream.", status_code=422, code="invalid_image")
        raw_w, raw_h = struct.unpack("<HH", data[26:30])
        return raw_w & 0x3FFF, raw_h & 0x3FFF

    if chunk_id == b"VP8L" and len(data) >= 25:
        if data[20] != 0x2F:
            raise ImageValidationError("Invalid WebP VP8L bitstream.", status_code=422, code="invalid_image")
        bits = struct.unpack("<I", data[21:25])[0]
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1

    if chunk_id == b"VP8X" and len(data) >= 30:
        width = int.from_bytes(data[24:27], "little") + 1
        height = int.from_bytes(data[27:30], "little") + 1
        return width, height

    raise ImageValidationError("Unsupported or malformed WebP container.", status_code=422, code="invalid_image")


def _sniff_image_format(data: bytes) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    raise ImageValidationError(
        "Unsupported image format. Only PNG, JPEG, and WebP screenshots are accepted.",
        status_code=415,
        code="unsupported_media_type",
    )


def validate_uploaded_image(
    data: bytes,
    *,
    content_type: str | None = None,
    filename: str | None = None,
    max_bytes: int = DEFAULT_MAX_SCREENSHOT_BYTES,
) -> ValidatedImage:
    """Validate screenshot bytes by magic header, declared MIME, size, and safe dimensions."""
    if not isinstance(data, (bytes, bytearray)) or len(data) == 0:
        raise ImageValidationError("Screenshot upload is empty.", status_code=400, code="bad_request")

    raw_bytes = bytes(data)
    if len(raw_bytes) > max_bytes:
        raise ImageValidationError(
            f"Screenshot size ({len(raw_bytes)} bytes) exceeds maximum allowed {max_bytes} bytes.",
            status_code=413,
            code="payload_too_large",
        )

    declared = _normalize_declared_content_type(content_type)
    if declared is not None and declared not in ALLOWED_IMAGE_MEDIA_TYPES:
        raise ImageValidationError(
            "Unsupported image Content-Type. Accepted types: image/png, image/jpeg, image/webp.",
            status_code=415,
            code="unsupported_media_type",
        )

    sniffed = _sniff_image_format(raw_bytes)
    if declared is not None and declared != sniffed:
        raise ImageValidationError(
            f"Declared media type '{declared}' does not match detected image format '{sniffed}'.",
            status_code=415,
            code="unsupported_media_type",
        )

    if sniffed == "image/png":
        width, height = _parse_png_dimensions(raw_bytes)
    elif sniffed == "image/jpeg":
        width, height = _parse_jpeg_dimensions(raw_bytes)
    else:
        width, height = _parse_webp_dimensions(raw_bytes)

    if (
        width < MIN_IMAGE_DIMENSION
        or height < MIN_IMAGE_DIMENSION
        or width > MAX_IMAGE_DIMENSION
        or height > MAX_IMAGE_DIMENSION
        or width * height > MAX_IMAGE_PIXELS
    ):
        raise ImageValidationError(
            (
                f"Screenshot dimensions {width}x{height} are outside allowed bounds "
                f"({MIN_IMAGE_DIMENSION}..{MAX_IMAGE_DIMENSION}px, max {MAX_IMAGE_PIXELS} pixels)."
            ),
            status_code=422,
            code="invalid_image_dimensions",
        )

    safe_filename = Path(filename).name[:120] if filename else None
    return ValidatedImage(
        data=raw_bytes,
        media_type=sniffed,
        extension=_MEDIA_TYPE_TO_EXT[sniffed],
        width=width,
        height=height,
        size_bytes=len(raw_bytes),
        filename=safe_filename,
    )


def preprocess_ocr_text(raw_ocr_text: str) -> OcrPreprocessResult:
    """Clean screenshot UI chrome and OCR artifacts while keeping raw OCR text separate."""
    if not isinstance(raw_ocr_text, str):
        raise ImageValidationError("OCR output must be text.", status_code=422, code="ocr_no_readable_text")

    raw_preserved = _CONTROL_CHARS_KEEP_NL_RE.sub(" ", raw_ocr_text).replace("\r\n", "\n").replace("\r", "\n").strip()
    if not raw_preserved:
        raise ImageValidationError(
            "No readable text was detected in the screenshot.",
            status_code=422,
            code="ocr_no_readable_text",
        )

    repairs_applied: list[str] = []
    removed_chrome: list[str] = []

    cleaned = _INVISIBLE_EVASION_RE.sub("", raw_preserved)
    if cleaned != raw_preserved:
        repairs_applied.append("stripped_zero_width_chars")
    cleaned = _CONFUSABLE_SPACES_RE.sub(" ", cleaned)
    styled_fixed = _normalize_styled_ascii_chars(cleaned)
    if styled_fixed != cleaned:
        repairs_applied.append("normalized_styled_unicode")
    cleaned = styled_fixed

    kept_lines: list[str] = []
    for line in cleaned.splitlines():
        compact = " ".join(line.split())
        if not compact:
            continue
        if _CHROME_ONLY_LINE_RE.fullmatch(compact):
            removed_chrome.append(compact)
            continue
        stripped_ticks = _TRAILING_TIMESTAMP_TICKS_RE.sub("", compact).strip()
        stripped_edges = _EDGE_PIPE_NOISE_RE.sub("", stripped_ticks).strip()
        if not stripped_edges or _CHROME_ONLY_LINE_RE.fullmatch(stripped_edges):
            removed_chrome.append(compact)
            continue
        kept_lines.append(stripped_edges)

    if removed_chrome:
        repairs_applied.append("removed_messenger_ui_chrome")

    if not kept_lines:
        raise ImageValidationError(
            "Screenshot did not contain readable message text after removing UI chrome.",
            status_code=422,
            code="ocr_no_readable_text",
        )

    text = "\n".join(kept_lines)

    repaired = _SPACED_SCHEME_OCR_RE.sub(lambda m: f"http{m.group(1)}://", text)
    repaired = _SPACED_WWW_OCR_RE.sub("www.", repaired)
    repaired = _OCR_COMMA_GOV_DOMAIN_RE.sub(lambda m: f"{m.group(1)}.{m.group(2)}.{m.group(3)}", repaired)
    repaired = _OCR_COMMA_KNOWN_TLD_RE.sub(lambda m: f"{m.group(1)}.{m.group(2)}", repaired)
    if repaired != text:
        repairs_applied.append("repaired_ocr_url_tokens")
    text = repaired

    keyword_repaired = text
    for pattern, replacement in _OCR_SPACED_KEYWORDS:
        keyword_repaired = pattern.sub(replacement, keyword_repaired)
    if keyword_repaired != text:
        repairs_applied.append("repaired_spaced_keywords")
    text = keyword_repaired

    punct_repaired = _REPEATED_CURRENCY_NOISE_RE.sub("₹", text)
    punct_repaired = _REPEATED_DOTS_RE.sub("...", punct_repaired)
    if punct_repaired != text:
        repairs_applied.append("collapsed_ocr_punctuation_noise")

    final_normalized = normalize_for_analysis(punct_repaired)
    if len(final_normalized.strip()) < MIN_MESSAGE_LENGTH:
        raise ImageValidationError(
            "Screenshot did not contain enough readable message text after removing UI chrome.",
            status_code=422,
            code="ocr_no_readable_text",
        )
    if len(final_normalized) > MAX_MESSAGE_LENGTH:
        final_normalized = final_normalized[:MAX_MESSAGE_LENGTH].rstrip()
        repairs_applied.append("truncated_to_max_message_length")

    return OcrPreprocessResult(
        raw_ocr_text=raw_preserved,
        normalized_ocr_text=final_normalized,
        removed_chrome_lines=tuple(removed_chrome),
        repairs_applied=tuple(repairs_applied),
    )


_DEFAULT_TESSDATA_DIR = Path(__file__).resolve().parents[2] / ".tessdata"
_TESSERACT_LANGS_CACHE: dict[tuple[str, str | None], tuple[str, ...]] = {}
_REQUIRED_SCRIPT_MAP: dict[VerificationLanguage, str] = {"en": "eng", "te": "tel", "hi": "hin"}


def _has_language_support(langs: tuple[str, ...], language: VerificationLanguage) -> bool:
    if language == "en":
        return any(code.lower().startswith("en") for code in langs)
    if language == "te":
        return any(code.lower().startswith("te") for code in langs)
    return any(code.lower().startswith("hi") for code in langs)


class TesseractCliOcrEngine:
    """Subprocess-backed Tesseract CLI adapter supporting custom tessdata_dir and eng/tel/hin packs."""

    name = "tesseract"

    def __init__(
        self,
        cmd: str = "tesseract",
        timeout_seconds: float = 15.0,
        tessdata_dir: str | None = None,
    ) -> None:
        self.cmd = cmd
        self.timeout_seconds = timeout_seconds
        self.tessdata_dir = tessdata_dir

    def _resolve_tessdata_dir(self) -> str | None:
        if self.tessdata_dir:
            candidate = Path(self.tessdata_dir)
            if candidate.is_dir():
                return str(candidate)
        if _DEFAULT_TESSDATA_DIR.is_dir() and any(_DEFAULT_TESSDATA_DIR.glob("*.traineddata")):
            return str(_DEFAULT_TESSDATA_DIR)
        return None

    def _resolve_binary(self) -> str | None:
        resolved = shutil.which(self.cmd)
        if resolved:
            return resolved
        if self.cmd == "tesseract" and sys.platform == "win32":
            candidates = (
                Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
                Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Tesseract-OCR" / "tesseract.exe",
            )
            for candidate in candidates:
                if candidate.is_file():
                    return str(candidate)
        return None

    def is_available(self) -> bool:
        return self._resolve_binary() is not None

    def supported_languages(self) -> tuple[str, ...]:
        binary = self._resolve_binary()
        if not binary:
            return ()
        resolved_td = self._resolve_tessdata_dir()
        cache_key = (binary, resolved_td)
        cached = _TESSERACT_LANGS_CACHE.get(cache_key)
        if cached is not None:
            return cached

        cmd = [binary]
        if resolved_td:
            cmd.extend(["--tessdata-dir", resolved_td])
        cmd.append("--list-langs")
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=min(self.timeout_seconds, 8.0),
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return ()
        if proc.returncode != 0:
            return ()
        langs = tuple(line.strip() for line in proc.stdout.splitlines()[1:] if line.strip())
        if langs:
            _TESSERACT_LANGS_CACHE[cache_key] = langs
        return langs

    def supports_language(self, language: VerificationLanguage) -> bool:
        return _has_language_support(self.supported_languages(), language)

    def extract_text(
        self,
        image: ValidatedImage,
        *,
        language: VerificationLanguage = "en",
    ) -> OcrExtractionResult:
        binary = self._resolve_binary()
        if not binary:
            raise OcrUnavailableError(
                "Tesseract OCR executable was not found.",
                setup_hint="Install Tesseract OCR (with eng, tel, hin language packs) and ensure it is on PATH.",
            )

        resolved_td = self._resolve_tessdata_dir()
        available_langs = set(self.supported_languages())
        required_code = _REQUIRED_SCRIPT_MAP[language]
        if available_langs and required_code not in available_langs:
            raise OcrLanguageUnsupportedError(
                f"Tesseract OCR is missing the '{required_code}' language pack required for '{language}' screenshots.",
                setup_hint=(
                    f"Download {required_code}.traineddata from https://github.com/tesseract-ocr/tessdata_fast "
                    "into backend/.tessdata/ (or set OCR_TESSDATA_DIR) or paste the message text directly."
                ),
            )

        desired = {"en": ["eng"], "te": ["tel", "eng"], "hi": ["hin", "eng"]}[language]
        chosen = [code for code in desired if not available_langs or code in available_langs]
        if not chosen:
            chosen = [required_code]

        lang_arg = "+".join(chosen)
        t0 = time.perf_counter()
        with tempfile.TemporaryDirectory(prefix="schemeproof_ocr_") as tmp_dir:
            img_path = Path(tmp_dir) / f"upload.{image.extension}"
            img_path.write_bytes(image.data)
            cmd = [binary]
            if resolved_td:
                cmd.extend(["--tessdata-dir", resolved_td])
            cmd.extend([str(img_path), "stdout", "--psm", "6", "-l", lang_arg])
            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=self.timeout_seconds,
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise OcrExtractionError("Tesseract OCR timed out while processing the screenshot.") from exc
            except OSError as exc:
                raise OcrExtractionError("Failed to invoke Tesseract OCR executable.") from exc

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if proc.returncode != 0:
            raise OcrExtractionError("Tesseract OCR could not read text from the screenshot.")

        return OcrExtractionResult(
            raw_text=proc.stdout,
            engine_name=self.name,
            detected_languages=tuple(chosen),
            warnings=(),
            duration_ms=elapsed_ms,
        )


_WINDOWS_OCR_LANGS_CACHE: tuple[str, ...] | None = None

_WINDOWS_OCR_LOOP_PS_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Storage.Streams, ContentType=WindowsRuntime]
$null = [Windows.Storage.Streams.DataWriter, Windows.Storage.Streams, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]
function Invoke-WinRtAsync($op, [Type]$resultType) {
    $task = $asTaskGeneric.MakeGenericMethod($resultType).Invoke($null, @($op))
    return $task.GetAwaiter().GetResult()
}
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $engine) {
    $langs = [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages
    if ($langs.Count -gt 0) {
        $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($langs[0])
    }
}
if ($null -eq $engine) {
    throw "No Windows OCR recognizer language is available."
}
while ($true) {
    $line = [Console]::In.ReadLine()
    if ($null -eq $line -or $line -eq '__EXIT__') {
        break
    }
    $trimmed = $line.Trim()
    if ([string]::IsNullOrWhiteSpace($trimmed)) {
        continue
    }
    try {
        $bytes = [Convert]::FromBase64String($trimmed)
        $mem = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
        $writer = New-Object Windows.Storage.Streams.DataWriter($mem.GetOutputStreamAt(0))
        $writer.WriteBytes($bytes)
        $null = Invoke-WinRtAsync ($writer.StoreAsync()) ([uint32])
        $mem.Seek(0)
        $decoder = Invoke-WinRtAsync ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($mem)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $sbmp = Invoke-WinRtAsync ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
        $ocrResult = Invoke-WinRtAsync ($engine.RecognizeAsync($sbmp)) ([Windows.Media.Ocr.OcrResult])
        $extracted = if ($ocrResult.Lines.Count -gt 0) {
            ($ocrResult.Lines | ForEach-Object { $_.Text }) -join "`n"
        } else {
            $ocrResult.Text
        }
        $payload = @{ ok = $true; text = [string]$extracted } | ConvertTo-Json -Compress
        [Console]::Out.WriteLine($payload)
        [Console]::Out.Flush()
    } catch {
        $payload = @{ ok = $false; error = $_.Exception.Message } | ConvertTo-Json -Compress
        [Console]::Out.WriteLine($payload)
        [Console]::Out.Flush()
    }
}
"""


class _WindowsWinRtWorker:
    """Thread-safe persistent PowerShell worker eliminating per-request WinRT cold-start overhead."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[str] | None = None
        self._stdout_queue: queue.Queue[str | None] | None = None

    def _start_locked(self) -> None:
        proc = subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", _WINDOWS_OCR_LOOP_PS_SCRIPT],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        out_q: queue.Queue[str | None] = queue.Queue()

        def _reader() -> None:
            assert proc.stdout is not None
            try:
                for line in proc.stdout:
                    out_q.put(line)
            finally:
                out_q.put(None)

        thread = threading.Thread(target=_reader, daemon=True, name="schemeproof-winrt-ocr-reader")
        thread.start()
        self._proc = proc
        self._stdout_queue = out_q

    def _stop_locked(self) -> None:
        proc = self._proc
        self._proc = None
        self._stdout_queue = None
        if proc is None:
            return
        try:
            if proc.poll() is None:
                try:
                    if proc.stdin is not None:
                        proc.stdin.write("__EXIT__\n")
                        proc.stdin.flush()
                except OSError:
                    pass
                proc.terminate()
                try:
                    proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    proc.kill()
        except OSError:
            pass

    def recognize(self, b64_payload: str, *, timeout_seconds: float) -> str:
        with self._lock:
            if self._proc is None or self._proc.poll() is not None or self._stdout_queue is None:
                self._stop_locked()
                self._start_locked()

            assert self._proc is not None and self._proc.stdin is not None and self._stdout_queue is not None
            try:
                self._proc.stdin.write(b64_payload + "\n")
                self._proc.stdin.flush()
            except OSError as exc:
                self._stop_locked()
                raise OcrExtractionError("Windows OCR worker pipe closed unexpectedly.") from exc

            try:
                raw_line = self._stdout_queue.get(timeout=timeout_seconds)
            except queue.Empty as exc:
                self._stop_locked()
                raise OcrExtractionError("Windows OCR timed out while processing the screenshot.") from exc

            if raw_line is None:
                self._stop_locked()
                raise OcrExtractionError("Windows OCR worker exited unexpectedly.")

            try:
                data = json.loads(raw_line)
            except json.JSONDecodeError as exc:
                self._stop_locked()
                raise OcrExtractionError("Windows OCR worker returned malformed output.") from exc

            if not isinstance(data, dict) or not data.get("ok"):
                err_msg = data.get("error", "Unknown OCR failure") if isinstance(data, dict) else "Invalid OCR reply"
                logger.warning("Windows OCR worker reported error: %s", err_msg)
                raise OcrExtractionError("Windows OCR could not extract text from the uploaded screenshot.")

            text = data.get("text")
            return str(text) if text is not None else ""

    def shutdown(self) -> None:
        with self._lock:
            self._stop_locked()


_WINDOWS_OCR_WORKER = _WindowsWinRtWorker()


def shutdown_windows_ocr_worker() -> None:
    """Terminate the persistent Windows WinRT OCR worker cleanly."""
    _WINDOWS_OCR_WORKER.shutdown()


atexit.register(shutdown_windows_ocr_worker)


class WindowsWinRtOcrEngine:
    """Native Windows 10/11 WinRT OCR engine using in-memory bitmap decoding (no temp files)."""

    name = "windows_winrt_ocr"

    def __init__(self, timeout_seconds: float = 15.0) -> None:
        self.timeout_seconds = timeout_seconds

    def _query_languages(self) -> tuple[str, ...]:
        global _WINDOWS_OCR_LANGS_CACHE
        if sys.platform != "win32":
            return ()
        if _WINDOWS_OCR_LANGS_CACHE is not None:
            return _WINDOWS_OCR_LANGS_CACHE
        cmd = (
            "Add-Type -AssemblyName System.Runtime.WindowsRuntime; "
            "$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]; "
            "[Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | Select-Object -ExpandProperty LanguageTag"
        )
        try:
            proc = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", cmd],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=min(self.timeout_seconds, 15.0),
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            # Do not permanently cache transient startup timeouts or errors.
            return ()

        if proc.returncode != 0:
            return ()

        langs = tuple(line.strip() for line in proc.stdout.splitlines() if line.strip())
        if langs:
            _WINDOWS_OCR_LANGS_CACHE = langs
        return langs

    def is_available(self) -> bool:
        return bool(self._query_languages())

    def supported_languages(self) -> tuple[str, ...]:
        return self._query_languages()

    def extract_text(
        self,
        image: ValidatedImage,
        *,
        language: VerificationLanguage = "en",
    ) -> OcrExtractionResult:
        langs = self._query_languages()
        if not langs:
            raise OcrUnavailableError(
                "Windows built-in OCR recognizer languages are unavailable.",
                setup_hint="Install Tesseract OCR or Windows OCR language packs.",
            )

        if language in {"te", "hi"} and not _has_language_support(langs, language):
            pack = _REQUIRED_SCRIPT_MAP[language]
            lang_label = "Telugu" if language == "te" else "Hindi"
            raise OcrLanguageUnsupportedError(
                f"Windows built-in OCR does not have a {lang_label} language pack installed.",
                setup_hint=(
                    f"Install Tesseract OCR with '{pack}.traineddata' (into backend/.tessdata/ or OCR_TESSDATA_DIR) "
                    f"or enable the {lang_label} Windows OCR pack, or paste the message text directly."
                ),
            )

        b64_payload = base64.b64encode(image.data).decode("ascii")
        t0 = time.perf_counter()
        raw_text = _WINDOWS_OCR_WORKER.recognize(b64_payload, timeout_seconds=self.timeout_seconds)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        return OcrExtractionResult(
            raw_text=raw_text,
            engine_name=self.name,
            detected_languages=langs,
            warnings=(),
            duration_ms=elapsed_ms,
        )


class UnavailableOcrEngine:
    """Explicit disabled/unavailable OCR adapter returning clean setup guidance."""

    name = "unavailable"

    def __init__(self, reason: str, setup_hint: str) -> None:
        self.reason = reason
        self.setup_hint = setup_hint

    def is_available(self) -> bool:
        return False

    def supported_languages(self) -> tuple[str, ...]:
        return ()

    def extract_text(
        self,
        image: ValidatedImage,
        *,
        language: VerificationLanguage = "en",
    ) -> OcrExtractionResult:
        raise OcrUnavailableError(self.reason, setup_hint=self.setup_hint)


_DEFAULT_OCR_SETUP_HINT = (
    "Install Tesseract OCR (with eng, tel, hin language packs) and set OCR_TESSERACT_CMD if needed, "
    "or enable Windows OCR language packs on Windows hosts."
)


class CompositeMultilingualOcrEngine:
    """Routes English to fast prewarmed WinRT OCR and Telugu/Hindi to Tesseract (or WinRT if installed)."""

    def __init__(
        self,
        windows_engine: WindowsWinRtOcrEngine,
        tesseract_engine: TesseractCliOcrEngine,
    ) -> None:
        self.windows_engine = windows_engine
        self.tesseract_engine = tesseract_engine

    @property
    def name(self) -> str:
        win_ok = self.windows_engine.is_available()
        tess_ok = self.tesseract_engine.is_available()
        if win_ok and tess_ok:
            return "windows_winrt_ocr+tesseract"
        if tess_ok:
            return self.tesseract_engine.name
        if win_ok:
            return self.windows_engine.name
        return "unavailable"

    def is_available(self) -> bool:
        return self.windows_engine.is_available() or self.tesseract_engine.is_available()

    def supported_languages(self) -> tuple[str, ...]:
        combined: list[str] = []
        seen: set[str] = set()
        for src in (
            self.windows_engine.supported_languages() if self.windows_engine.is_available() else (),
            self.tesseract_engine.supported_languages() if self.tesseract_engine.is_available() else (),
        ):
            for code in src:
                if code not in seen:
                    seen.add(code)
                    combined.append(code)
        return tuple(combined)

    def extract_text(
        self,
        image: ValidatedImage,
        *,
        language: VerificationLanguage = "en",
    ) -> OcrExtractionResult:
        win_ok = self.windows_engine.is_available()
        tess_ok = self.tesseract_engine.is_available()

        if language == "en":
            if win_ok:
                return self.windows_engine.extract_text(image, language="en")
            if tess_ok:
                return self.tesseract_engine.extract_text(image, language="en")
            raise OcrUnavailableError(
                "No local OCR engine is currently available.",
                setup_hint=_DEFAULT_OCR_SETUP_HINT,
            )

        # Telugu / Hindi: prefer native WinRT if pack installed, else Tesseract with exact pack, else explicit error.
        if win_ok and _has_language_support(self.windows_engine.supported_languages(), language):
            return self.windows_engine.extract_text(image, language=language)
        if tess_ok and self.tesseract_engine.supports_language(language):
            return self.tesseract_engine.extract_text(image, language=language)

        pack = _REQUIRED_SCRIPT_MAP[language]
        lang_label = "Telugu" if language == "te" else "Hindi"
        raise OcrLanguageUnsupportedError(
            f"No OCR language pack is installed for {lang_label} ('{pack}').",
            setup_hint=(
                f"Install Tesseract OCR and place '{pack}.traineddata' in backend/.tessdata/ "
                f"(or set OCR_TESSDATA_DIR) from https://github.com/tesseract-ocr/tessdata_fast, "
                "or paste the message text directly."
            ),
        )


def _make_warmup_png_bytes() -> bytes:
    """Create a tiny valid 32x32 white PNG purely in stdlib for OCR worker startup prewarming."""
    import zlib

    width, height = 32, 32
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)

    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    raw = (b"\x00" + (b"\xff\xff\xff" * width)) * height
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw)) + _chunk(b"IEND", b"")


def prewarm_ocr_engine(app_settings: Settings) -> OcrPrewarmStatus:
    """Prewarm OCR language caches and persistent Windows WinRT worker at server startup."""
    t0 = time.perf_counter()
    engine = resolve_ocr_engine(app_settings)
    if app_settings.ocr_engine == "disabled":
        return OcrPrewarmStatus(
            ready=True,
            engine_name=engine.name,
            supported_languages=(),
            startup_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )

    if not engine.is_available():
        return OcrPrewarmStatus(
            ready=False,
            engine_name=engine.name,
            supported_languages=(),
            startup_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            error="No local OCR engine available.",
        )

    langs = engine.supported_languages()
    error_msg: str | None = None
    ready = True

    uses_windows = isinstance(engine, WindowsWinRtOcrEngine) or (
        isinstance(engine, CompositeMultilingualOcrEngine) and engine.windows_engine.is_available()
    )
    if uses_windows:
        warmup_b64 = base64.b64encode(_make_warmup_png_bytes()).decode("ascii")
        try:
            _WINDOWS_OCR_WORKER.recognize(warmup_b64, timeout_seconds=max(15.0, app_settings.ocr_timeout_seconds))
        except OcrExtractionError as exc:
            ready = False
            error_msg = str(exc)

    return OcrPrewarmStatus(
        ready=ready,
        engine_name=engine.name,
        supported_languages=langs,
        startup_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        error=error_msg,
    )


def resolve_ocr_engine(app_settings: Settings) -> OcrEngine:
    """Resolve the active OCR engine from Settings without fabricating OCR availability."""
    mode = app_settings.ocr_engine
    if mode == "disabled":
        return UnavailableOcrEngine(
            "Screenshot OCR is disabled in server configuration (OCR_ENGINE=disabled).",
            setup_hint=_DEFAULT_OCR_SETUP_HINT,
        )

    tesseract_engine = TesseractCliOcrEngine(
        cmd=app_settings.ocr_tesseract_cmd,
        timeout_seconds=app_settings.ocr_timeout_seconds,
        tessdata_dir=app_settings.ocr_tessdata_dir,
    )
    windows_engine = WindowsWinRtOcrEngine(timeout_seconds=app_settings.ocr_timeout_seconds)

    if mode == "tesseract":
        if tesseract_engine.is_available():
            return tesseract_engine
        return UnavailableOcrEngine(
            "Configured Tesseract OCR binary was not found.",
            setup_hint=_DEFAULT_OCR_SETUP_HINT,
        )

    if mode == "windows_ocr":
        if windows_engine.is_available():
            return windows_engine
        return UnavailableOcrEngine(
            "Windows built-in OCR is unavailable in this environment.",
            setup_hint=_DEFAULT_OCR_SETUP_HINT,
        )

    # auto mode: combine fast prewarmed WinRT OCR (en) + Tesseract (eng/tel/hin) when available.
    win_ok = windows_engine.is_available()
    tess_ok = tesseract_engine.is_available()
    if win_ok and tess_ok:
        return CompositeMultilingualOcrEngine(windows_engine, tesseract_engine)
    if tess_ok:
        return tesseract_engine
    if win_ok:
        return windows_engine

    return UnavailableOcrEngine(
        "No local OCR engine (Tesseract or Windows WinRT OCR) is currently available.",
        setup_hint=_DEFAULT_OCR_SETUP_HINT,
    )


def get_ocr_capability_status(
    engine: OcrEngine,
    app_settings: Settings,
    *,
    prewarm_status: OcrPrewarmStatus | None = None,
) -> OcrCapabilityStatus:
    """Return honest OCR capability metadata for GET /api/v1/verify/ocr/status."""
    available = engine.is_available()
    langs = engine.supported_languages() if available else ()
    missing = tuple(
        lang_code
        for lang_code in ("en", "te", "hi")
        if not _has_language_support(langs, lang_code)  # type: ignore[arg-type]
    )
    hint = getattr(engine, "setup_hint", None) if not available else None
    if available and missing and hint is None:
        packs = ", ".join(_REQUIRED_SCRIPT_MAP[m] for m in missing)  # type: ignore[index]
        hint = (
            f"Missing OCR pack(s) for {', '.join(missing)} ({packs}). "
            "Place traineddata files from tesseract-ocr/tessdata_fast into backend/.tessdata/."
        )
    ocr_ready = prewarm_status.ready if prewarm_status is not None else available
    startup_ms = prewarm_status.startup_ms if prewarm_status is not None else None
    return OcrCapabilityStatus(
        available=available,
        engine=engine.name,
        supported_formats=ALLOWED_IMAGE_MEDIA_TYPES,
        supported_languages=langs,
        max_upload_bytes=app_settings.max_screenshot_upload_bytes,
        setup_hint=hint,
        ocr_ready=ocr_ready,
        startup_prewarm_ms=startup_ms,
        missing_languages=missing,
    )
