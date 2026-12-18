import io
import json
import urllib.error
import urllib.request

import pytest
from pydantic import SecretStr, ValidationError
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai import (
    GeminiRestProvider,
    GroundedFallbackProvider,
    OllamaProvider,
    OpenAICompatibleProvider,
    build_grounding_for_question,
    build_grounding_for_scheme,
    build_provider,
    contains_forbidden_eligibility_verdict,
    detect_question_intent,
    run_grounded_question,
    run_scheme_explanation,
    sanitize_user_question,
)
from app.core.config import Settings
from app.db.seed import seed_database
from app.models import Base


@pytest.fixture
def seeded_session() -> Session:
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
    with factory() as seed_sess:
        seed_database(seed_sess)

    try:
        with factory() as session:
            yield session
    finally:
        engine.dispose()


class _FakeHTTPResponse:
    def __init__(self, payload: dict) -> None:
        self._body = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


def test_ai_config_defaults_and_secret_masking(monkeypatch):
    for key in ("AI_PROVIDER", "AI_MODEL", "AI_BASE_URL", "AI_API_KEY", "AI_TIMEOUT_SECONDS"):
        monkeypatch.delenv(key, raising=False)

    s = Settings(_env_file=None)
    assert s.ai_provider == "fallback"
    assert s.ai_model is None
    assert s.ai_base_url is None
    assert s.ai_api_key is None
    assert s.ai_timeout_seconds == 12.0
    assert isinstance(build_provider(s), GroundedFallbackProvider)

    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("AI_API_KEY", "super-secret-gemini-key")
    monkeypatch.setenv("AI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/")
    s_gemini = Settings(_env_file=None)
    assert s_gemini.ai_provider == "gemini"
    assert s_gemini.ai_base_url == "https://generativelanguage.googleapis.com/v1beta"
    assert "super-secret-gemini-key" not in repr(s_gemini)
    assert "super-secret-gemini-key" not in str(s_gemini.model_dump())

    monkeypatch.setenv("AI_PROVIDER", "invalid-provider")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)

    monkeypatch.setenv("AI_PROVIDER", "ollama")
    monkeypatch.setenv("AI_BASE_URL", "file:///etc/passwd")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_default_fallback_makes_zero_external_http_calls(monkeypatch, seeded_session: Session):
    def _fail_urlopen(*_args, **_kwargs):
        raise AssertionError("External HTTP request should never be made in fallback mode")

    monkeypatch.setattr(urllib.request, "urlopen", _fail_urlopen)

    s = Settings(_env_file=None)
    res = run_grounded_question(
        seeded_session,
        "What benefits does PM-KISAN provide?",
        scheme_slug="pm-kisan",
        app_settings=s,
    )
    assert res.mode == "GROUNDED_FALLBACK"
    assert res.provider_name == "fallback"
    assert "6,000" in res.answer
    assert res.redirect_to_eligibility_checker is False
    assert [src.source_key for src in res.sources] == ["myscheme-pmkisan", "pib-pmkisan", "pmkisan-portal"]

    exp = run_scheme_explanation(seeded_session, "pm-kisan", app_settings=s)
    assert exp is not None
    assert exp.mode == "GROUNDED_FALLBACK"
    assert len(exp.verified_requirements) == 10
    assert exp.unverified_items == ()


def test_context_builder_preserves_verified_and_needs_review_separation(seeded_session: Session):
    pm = build_grounding_for_scheme(seeded_session, "pm-kisan")
    assert pm is not None
    assert len(pm.schemes) == 1
    assert len(pm.schemes[0].verified_rules) == 10
    assert len(pm.schemes[0].unverified_rules) == 0
    assert pm.has_unverified_content is False

    ap = build_grounding_for_scheme(seeded_session, "ap-post-matric-scholarship-rtf-mtf")
    assert ap is not None
    assert len(ap.schemes[0].verified_rules) == 1
    assert len(ap.schemes[0].unverified_rules) == 8
    assert len(ap.schemes[0].verified_documents) == 1
    assert len(ap.schemes[0].unverified_documents) == 5
    assert ap.has_unverified_content is True
    assert any("NEEDS_REVIEW" in w for w in ap.unverified_warnings)

    unlisted = build_grounding_for_question(seeded_session, "What are the benefits of PM Awas Yojana?")
    assert unlisted.schemes == ()
    assert unlisted.sources == ()


def test_unlisted_scheme_and_deadlines_honestly_report_unavailability(seeded_session: Session):
    unlisted = run_grounded_question(seeded_session, "What are the benefits of PM Awas Yojana?")
    assert unlisted.mode == "GROUNDED_FALLBACK"
    assert unlisted.matched_scheme_slugs == ()
    assert unlisted.sources == ()
    assert "No matching scheme was found" in unlisted.answer

    deadline = run_grounded_question(
        seeded_session,
        "What is the application deadline for PM-KISAN?",
        scheme_slug="pm-kisan",
    )
    assert deadline.mode == "GROUNDED_FALLBACK"
    assert "not recorded in the verified registry" in deadline.answer
    assert deadline.sources


@pytest.mark.parametrize(
    "question",
    [
        "What are the income limits for Ayushman Bharat?",
        "What are the benefits of PM Awas Yojana?",
        "Tell me about Pradhan Mantri Matru Vandana Yojana",
        "What is Andhra Pradesh Amma Vodi scheme?",
        "What is the bank transfer schedule for Rythu Bharosa?",
        "What is the weather in Hyderabad today?",
    ],
)
def test_unrelated_and_unlisted_questions_never_match_registered_schemes(
    seeded_session: Session, question: str
):
    bundle = build_grounding_for_question(seeded_session, question)
    assert bundle.schemes == ()
    assert bundle.sources == ()

    res = run_grounded_question(seeded_session, question)
    assert res.mode == "GROUNDED_FALLBACK"
    assert res.matched_scheme_slugs == ()
    assert res.sources == ()
    assert "No matching scheme was found" in res.answer


@pytest.mark.parametrize(
    "question,expected_subset",
    [
        ("PM-KISAN benefits", ("pm-kisan",)),
        ("pmkisan portal", ("pm-kisan",)),
        ("farmer agriculture support", ("pm-kisan", "ap-annadata-sukhibhava")),
        ("కిసాన్ పథకం వివరాలు", ("pm-kisan",)),
        ("AP Post-Matric Scholarship rules", ("ap-post-matric-scholarship-rtf-mtf",)),
        ("jnanabhumi documents", ("ap-post-matric-scholarship-rtf-mtf",)),
        ("RTF MTF scholarship", ("ap-post-matric-scholarship-rtf-mtf",)),
        ("స్కాలర్‌షిప్ పత్రాలు", ("ap-post-matric-scholarship-rtf-mtf",)),
        ("What schemes are available?", ("ap-post-matric-scholarship-rtf-mtf", "pm-kisan")),
        ("నమోదైన పథకాలు ఏమిటి?", ("ap-post-matric-scholarship-rtf-mtf", "pm-kisan")),
    ],
)
def test_pm_kisan_and_ap_scholarship_matching_preserved(
    seeded_session: Session, question: str, expected_subset: tuple[str, ...]
):
    bundle = build_grounding_for_question(seeded_session, question)
    matched_slugs = {ctx.slug for ctx in bundle.schemes}
    for expected in expected_subset:
        assert expected in matched_slugs


@pytest.mark.parametrize(
    "question,language",
    [
        ("Am I eligible for PM-KISAN?", "en"),
        ("Do I qualify if I pay income tax?", "en"),
        ("Can I apply with my monthly pension of 12000?", "en"),
        ("నాకు ఈ పథకానికి అర్హత ఉందా?", "te"),
        ("నేను దరఖాస్తు చేయవచ్చా నాకు వస్తుందా?", "te"),
    ],
)
def test_en_and_te_personal_eligibility_intents_redirect_without_external_ai(
    monkeypatch, seeded_session: Session, question: str, language: str
):
    def _fail_urlopen(*_args, **_kwargs):
        raise AssertionError("Eligibility questions must NEVER invoke external AI providers")

    monkeypatch.setattr(urllib.request, "urlopen", _fail_urlopen)

    intent = detect_question_intent(question)
    assert intent.is_personal_eligibility is True

    configured = Settings(
        _env_file=None,
        ai_provider="gemini",
        ai_api_key=SecretStr("secret-unused-here"),
    )
    res = run_grounded_question(
        seeded_session,
        question,
        scheme_slug="pm-kisan",
        language=language,  # type: ignore[arg-type]
        app_settings=configured,
    )
    assert res.mode == "ELIGIBILITY_REDIRECT"
    assert res.redirect_to_eligibility_checker is True
    assert res.eligibility_checker_paths == ("/schemes/pm-kisan",)
    assert res.provider_name == "fallback"


def test_informational_rule_question_is_not_blocked_as_personal_eligibility(seeded_session: Session):
    for q in (
        "What are the eligibility rules for PM-KISAN?",
        "PM-KISAN అర్హత నియమాలు ఏమిటి?",
    ):
        assert detect_question_intent(q).is_personal_eligibility is False

    res = run_grounded_question(
        seeded_session,
        "What are the eligibility criteria for AP Post-Matric Scholarship?",
        scheme_slug="ap-post-matric-scholarship-rtf-mtf",
    )
    assert res.mode == "GROUNDED_FALLBACK"
    assert res.redirect_to_eligibility_checker is False
    assert "[VERIFIED]" in res.answer
    assert "[NEEDS_REVIEW]" in res.answer


def test_telugu_fallback_notice_when_legal_rules_lack_telugu_translation(seeded_session: Session):
    exp = run_scheme_explanation(
        seeded_session,
        "ap-post-matric-scholarship-rtf-mtf",
        language="te",
    )
    assert exp is not None
    assert "ఆంధ్రప్రదేశ్ పోస్ట్-మెట్రిక్ స్కాలర్‌షిప్‌లు" in exp.scheme_name
    assert exp.fallback_notice is not None
    assert "ఇంగ్లీష్‌లో" in exp.fallback_notice
    assert len(exp.verified_requirements) == 1
    assert len(exp.unverified_items) == 13  # 8 NEEDS_REVIEW rules + 5 NEEDS_REVIEW documents


def test_question_sanitization_bounds():
    with pytest.raises(ValueError):
        sanitize_user_question("hi")
    with pytest.raises(ValueError):
        sanitize_user_question("a" * 501)
    assert sanitize_user_question("  Tell me \x00 about\tPM-KISAN  ") == "Tell me about PM-KISAN"


def test_mocked_external_providers_and_hallucinated_source_filtering(monkeypatch, seeded_session: Session):
    captured_requests: list[urllib.request.Request] = []

    def _mock_urlopen(req: urllib.request.Request, timeout: float = 0):
        del timeout
        captured_requests.append(req)
        url = req.full_url
        if "/api/chat" in url:
            return _FakeHTTPResponse(
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "answer": "PM-KISAN provides ₹6,000 annually in three ₹2,000 DBT installments.",
                                "cited_source_keys": ["pmkisan-portal", "fabricated-blog"],
                                "verified_facts_used": ["₹6,000 annual DBT benefit"],
                            }
                        )
                    }
                }
            )
        if "/chat/completions" in url:
            return _FakeHTTPResponse(
                {
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {
                                        "simple_summary": "PM-KISAN gives ₹6,000/year directly to farmer bank accounts.",
                                        "key_benefits": ["₹6,000/year in 3 installments"],
                                        "verified_requirements": ["Landholding farmer family with e-KYC"],
                                        "unverified_items": [],
                                        "cited_source_keys": ["pib-pmkisan", "hallucinated-source"],
                                    }
                                )
                            }
                        }
                    ]
                }
            )
        if ":generateContent" in url:
            return _FakeHTTPResponse(
                {
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "text": json.dumps(
                                            {
                                                "answer": "Required documents include Aadhaar Card and landholding papers.",
                                                "cited_source_keys": ["pmkisan-portal", "fake-source"],
                                                "verified_facts_used": ["Aadhaar Card verified mandatory"],
                                            }
                                        )
                                    }
                                ]
                            }
                        }
                    ]
                }
            )
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(urllib.request, "urlopen", _mock_urlopen)

    # 1. Ollama
    ollama = OllamaProvider()
    res_ollama = run_grounded_question(
        seeded_session,
        "What is PM-KISAN?",
        scheme_slug="pm-kisan",
        provider=ollama,
    )
    assert res_ollama.mode == "AI_GENERATED"
    assert res_ollama.provider_name == "ollama"
    assert [s.source_key for s in res_ollama.sources] == ["pmkisan-portal"]

    # 2. OpenAI-compatible explanation
    openai_compat = OpenAICompatibleProvider(
        base_url="https://api.groq.com/openai/v1",
        api_key=SecretStr("groq-secret-123"),
    )
    exp_openai = run_scheme_explanation(
        seeded_session,
        "pm-kisan",
        provider=openai_compat,
    )
    assert exp_openai is not None
    assert exp_openai.mode == "AI_GENERATED"
    assert exp_openai.provider_name == "openai_compatible"
    assert [s.source_key for s in exp_openai.sources] == ["pib-pmkisan"]

    # 3. Gemini REST (API key must stay in header, NEVER in URL)
    gemini = GeminiRestProvider(api_key=SecretStr("gemini-secret-xyz"))
    res_gemini = run_grounded_question(
        seeded_session,
        "What documents are needed for PM-KISAN?",
        scheme_slug="pm-kisan",
        provider=gemini,
    )
    assert res_gemini.mode == "AI_GENERATED"
    assert res_gemini.provider_name == "gemini"
    assert [s.source_key for s in res_gemini.sources] == ["pmkisan-portal"]
    gemini_req = captured_requests[-1]
    assert "gemini-secret-xyz" not in gemini_req.full_url
    assert gemini_req.headers.get("X-goog-api-key") == "gemini-secret-xyz"


def test_external_provider_failures_and_unsafe_verdicts_fallback_safely(
    monkeypatch, seeded_session: Session
):
    # 1. Missing API key falls back without crashing or leaking secret markers.
    no_key_gemini = GeminiRestProvider(api_key=None)
    res_missing = run_grounded_question(
        seeded_session,
        "What documents are needed for PM-KISAN?",
        scheme_slug="pm-kisan",
        provider=no_key_gemini,
    )
    assert res_missing.mode == "GROUNDED_FALLBACK"
    assert res_missing.provider_name == "fallback"
    assert res_missing.fallback_notice is not None

    # 2. HTTP 429 / network error falls back cleanly without exposing API key.
    def _raise_http_error(*_args, **_kwargs):
        raise urllib.error.HTTPError(
            url="https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent",
            code=429,
            msg="Too Many Requests",
            hdrs={},  # type: ignore[arg-type]
            fp=io.BytesIO(b"rate limit"),
        )

    monkeypatch.setattr(urllib.request, "urlopen", _raise_http_error)
    gemini = GeminiRestProvider(api_key=SecretStr("super-secret-token-999"))
    res_err = run_grounded_question(
        seeded_session,
        "Explain PM-KISAN benefits",
        scheme_slug="pm-kisan",
        provider=gemini,
    )
    assert res_err.mode == "GROUNDED_FALLBACK"
    assert "super-secret-token-999" not in res_err.answer
    assert "super-secret-token-999" not in (res_err.fallback_notice or "")

    # 3. Post-generation verdict filter rejects LLM claiming "You are eligible".
    def _unsafe_verdict(*_args, **_kwargs):
        return _FakeHTTPResponse(
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "answer": "You are eligible for PM-KISAN and will receive ₹6,000.",
                                            "cited_source_keys": ["pmkisan-portal"],
                                            "verified_facts_used": [],
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            }
        )

    monkeypatch.setattr(urllib.request, "urlopen", _unsafe_verdict)
    res_unsafe = run_grounded_question(
        seeded_session,
        "What is PM-KISAN?",
        scheme_slug="pm-kisan",
        provider=gemini,
    )
    assert res_unsafe.mode == "GROUNDED_FALLBACK"
    assert not contains_forbidden_eligibility_verdict(res_unsafe.answer)
