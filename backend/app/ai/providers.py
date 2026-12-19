"""AI provider abstractions, grounded offline fallback, optional REST providers, and safe runner."""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from typing import Any, Protocol

from pydantic import SecretStr
from sqlalchemy.orm import Session

from app.ai.context_builder import (
    build_grounding_for_question,
    build_grounding_for_scheme,
    pick_localized_field,
)
from app.ai.guardrails import (
    build_ask_user_prompt,
    build_explain_user_prompt,
    build_grounded_system_prompt,
    detect_question_intent,
    sanitize_user_question,
    validate_assistant_draft,
    validate_explanation_draft,
)
from app.ai.types import (
    AssistantAnswerDraft,
    ExplanationFocus,
    GroundedSchemeContext,
    GroundingBundle,
    IntentDetectionResult,
    Language,
    SchemeExplanationDraft,
    ValidatedAssistantOutput,
    ValidatedSchemeExplanation,
)
from app.core.config import Settings, settings

logger = logging.getLogger(__name__)

_DEADLINE_KEYWORDS = (
    "deadline",
    "last date",
    "closing date",
    "due date",
    "cut-off",
    "cutoff",
    "చివరి తేదీ",
    "గడువు",
    "अंतिम तिथि",
    "आखिरी तारीख",
    "समय सीमा",
)


class ProviderError(RuntimeError):
    """Sanitized error raised when an external AI provider cannot complete a request."""


class AIProvider(Protocol):
    """Interface implemented by GroundedFallbackProvider and optional external LLM providers."""

    name: str
    is_external: bool

    def answer_question(
        self,
        question: str,
        bundle: GroundingBundle,
        *,
        language: Language,
        intent: IntentDetectionResult,
    ) -> AssistantAnswerDraft: ...

    def explain_scheme(
        self,
        scheme: GroundedSchemeContext,
        *,
        focus: ExplanationFocus,
        language: Language,
    ) -> SchemeExplanationDraft: ...


def _post_json(
    url: str,
    payload: dict[str, Any],
    *,
    headers: dict[str, str],
    timeout_seconds: float,
    provider_name: str,
) -> dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req_headers = {"Content-Type": "application/json", **headers}
    request = urllib.request.Request(url=url, data=body, headers=req_headers, method="POST")

    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        raise ProviderError(f"{provider_name} returned HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise ProviderError(f"{provider_name} connection failed") from exc
    except TimeoutError as exc:
        raise ProviderError(f"{provider_name} request timed out") from exc
    except OSError as exc:
        raise ProviderError(f"{provider_name} network error") from exc

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ProviderError(f"{provider_name} returned non-JSON HTTP body") from exc

    if not isinstance(parsed, dict):
        raise ProviderError(f"{provider_name} returned unexpected JSON shape")
    return parsed


def _extract_json_object(raw_text: str, provider_name: str) -> dict[str, Any]:
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if len(lines) >= 3 and lines[-1].strip().startswith("```"):
            text = "\n".join(lines[1:-1]).strip()

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end <= start:
            raise ProviderError(f"{provider_name} did not return valid JSON output")
        try:
            parsed = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise ProviderError(f"{provider_name} returned malformed JSON output") from exc

    if not isinstance(parsed, dict):
        raise ProviderError(f"{provider_name} JSON payload must be an object")
    return parsed


def _coerce_string_tuple(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(str(item).strip() for item in value if isinstance(item, str) and item.strip())


def _fallback_tracks_english(flags: list[bool]) -> bool:
    return any(flags)


class GroundedFallbackProvider:
    """Offline, zero-cost, deterministic explainer grounded strictly in DB records."""

    name = "fallback"
    is_external = False

    def __init__(self) -> None:
        self.last_used_english_fallback = False

    def _pick(self, en: str | None, te: str | None, language: Language, tracker: list[bool]) -> str:
        text, fell_back = pick_localized_field(en, te, language)
        if fell_back:
            tracker.append(True)
        return text

    def answer_question(
        self,
        question: str,
        bundle: GroundingBundle,
        *,
        language: Language,
        intent: IntentDetectionResult,
    ) -> AssistantAnswerDraft:
        tracker: list[bool] = []
        self.last_used_english_fallback = False

        if intent.is_personal_eligibility:
            scheme_names = [
                self._pick(s.name_en, s.name_te, language, tracker) for s in bundle.schemes
            ]
            self.last_used_english_fallback = _fallback_tracks_english(tracker)
            if language == "te":
                target = ", ".join(scheme_names) if scheme_names else "నమోదైన పథకాలు"
                answer = (
                    f"AI సహాయకుడు వ్యక్తిగత అర్హతను నిర్ణయించదు ({target}). "
                    "ఖచ్చితమైన నిర్ధారిత ఫలితం కోసం దయచేసి పథకం పేజీలోని అర్హత తనిఖీ (Eligibility Checker) సాధనాన్ని ఉపయోగించండి."
                )
            elif language == "hi":
                target = ", ".join(scheme_names) if scheme_names else "पंजीकृत योजनाएँ"
                answer = (
                    f"AI सहायक व्यक्तिगत पात्रता का निर्णय नहीं करता ({target})। "
                    "सटीक नियम-आधारित परिणाम के लिए कृपया योजना पृष्ठ पर दिए गए पात्रता जांच (Eligibility Checker) उपकरण का उपयोग करें।"
                )
            else:
                target = ", ".join(scheme_names) if scheme_names else "registered schemes"
                answer = (
                    f"SchemeProof AI cannot determine personal eligibility via AI chat ({target}). "
                    "Please use the deterministic Eligibility Checker on the scheme page, which evaluates "
                    "only verified rules and never guesses missing information."
                )
            return AssistantAnswerDraft(
                answer=answer,
                cited_source_keys=tuple(s.source_key for s in bundle.sources),
                verified_facts_used=tuple(
                    f"{ctx.slug}: verification_status={ctx.verification_status}"
                    for ctx in bundle.schemes
                ),
                provider_name=self.name,
            )

        if not bundle.schemes:
            if language == "te":
                answer = (
                    "మీ ప్రశ్నకు సరిపోయే ధృవీకరించబడిన పథకం ప్రస్తుతం SchemeProof AI డేటాబేస్‌లో లేదు. "
                    "ధృవీకరించని పథకాల వివరాలను నేను ఊహించి చెప్పలేను. దయచేసి 'పథకాలు చూడండి' పేజీలో నమోదైన పథకాలను పరిశీలించండి."
                )
            elif language == "hi":
                answer = (
                    "आपके प्रश्न से मेल खाने वाली कोई सत्यापित योजना वर्तमान में SchemeProof AI डेटाबेस में नहीं मिली। "
                    "मैं बिना रिकॉर्ड वाली योजनाओं, आय सीमाओं या तिथियों का अनुमान नहीं लगाऊंगा। कृपया 'योजनाएं खोजें' पृष्ठ देखें।"
                )
            else:
                answer = (
                    "No matching scheme was found in the verified SchemeProof AI registry for your question. "
                    "I will not invent unrecorded schemes, income limits, benefits, or deadlines. "
                    "Browse the Discover Schemes page to view currently registered schemes."
                )
            return AssistantAnswerDraft(
                answer=answer,
                cited_source_keys=(),
                verified_facts_used=(),
                provider_name=self.name,
            )

        lowered_q = question.lower()
        asks_deadline = any(kw in lowered_q for kw in _DEADLINE_KEYWORDS)

        sections: list[str] = []
        facts: list[str] = []
        for ctx in bundle.schemes:
            name = self._pick(ctx.name_en, ctx.name_te, language, tracker)
            short_desc = self._pick(ctx.short_description_en, ctx.short_description_te, language, tracker)
            benefit = self._pick(ctx.benefit_summary_en, ctx.benefit_summary_te, language, tracker)
            dept = self._pick(ctx.department_en, ctx.department_te, language, tracker)

            verified_date_str = ctx.last_verified_at.date().isoformat() if ctx.last_verified_at else None
            header = f"{name} [{ctx.verification_status}]"
            if verified_date_str:
                header += f" (last verified {verified_date_str})"
            lines: list[str] = [header]
            if asks_deadline:
                if language == "te":
                    lines.append(
                        "• గడువు తేదీలు / దరఖాస్తు చివరి తేదీలు ప్రస్తుతం ధృవీకరించబడిన రికార్డులలో అందుబాటులో లేవు. "
                        "దయచేసి దిగువ ఇచ్చిన అధికారిక ప్రభుత్వ పోర్టల్‌లో తాజా తేదీలను తనిఖీ చేయండి."
                    )
                elif language == "hi":
                    lines.append(
                        "• आवेदन की अंतिम तिथियां सत्यापित रजिस्ट्री में दर्ज नहीं हैं; कृपया नीचे दिए गए आधिकारिक सरकारी पोर्टल पर देखें।"
                    )
                else:
                    lines.append(
                        "• Application deadlines or cut-off dates are not recorded in the verified registry; "
                        "check the official government portal cited below for current dates."
                    )

            if intent.intent == "benefits":
                if benefit:
                    lines.append(f"• Benefit (Verified Summary): {benefit}")
                    facts.append(f"{ctx.slug}: benefit summary cited")
                else:
                    lines.append(f"• Overview: {short_desc}")
                    facts.append(f"{ctx.slug}: short description cited")
            elif intent.intent == "documents":
                if ctx.verified_documents:
                    lines.append("• Verified Required Documents:")
                    for doc in ctx.verified_documents:
                        doc_name = self._pick(doc.name_en, doc.name_te, language, tracker)
                        lines.append(f"  - [VERIFIED] {doc_name}")
                        facts.append(f"{ctx.slug}: verified doc {doc.document_key}")
                if ctx.unverified_documents:
                    lines.append("• Documents Pending Review (NEEDS_REVIEW — confirm on official portal):")
                    for doc in ctx.unverified_documents:
                        doc_name = self._pick(doc.name_en, doc.name_te, language, tracker)
                        lines.append(f"  - [NEEDS_REVIEW] {doc_name}")
            elif intent.intent == "rules":
                if ctx.verified_rules:
                    lines.append(f"• Verified Eligibility Criteria ({len(ctx.verified_rules)}):")
                    for rule in ctx.verified_rules:
                        desc = self._pick(rule.description_en, rule.description_te, language, tracker)
                        lines.append(f"  - [VERIFIED] {desc}")
                        facts.append(f"{ctx.slug}: verified rule {rule.rule_key}")
                if ctx.unverified_rules:
                    lines.append(
                        f"• Criteria Pending Official G.O. Confirmation ({len(ctx.unverified_rules)} NEEDS_REVIEW):"
                    )
                    for rule in ctx.unverified_rules:
                        desc = self._pick(rule.description_en, rule.description_te, language, tracker)
                        lines.append(f"  - [NEEDS_REVIEW] {desc}")
            elif intent.intent == "sources":
                lines.append(f"• Administering Authority: {dept}")
                if ctx.official_url:
                    lines.append(f"• Official Portal: {ctx.official_url}")
                for src in ctx.sources:
                    lines.append(f"• Cited Source ({src.source_key}): {src.title} — {src.url}")
                    facts.append(f"{ctx.slug}: source {src.source_key}")
            else:
                lines.append(f"• Overview: {short_desc}")
                if benefit:
                    lines.append(f"• Benefit: {benefit}")
                lines.append(f"• Administering Department: {dept}")
                lines.append(
                    f"• Rule Coverage: {len(ctx.verified_rules)} VERIFIED rule(s), "
                    f"{len(ctx.unverified_rules)} NEEDS_REVIEW rule(s); "
                    f"{len(ctx.verified_documents)} VERIFIED document(s), "
                    f"{len(ctx.unverified_documents)} NEEDS_REVIEW document(s)."
                )
                facts.append(f"{ctx.slug}: {ctx.verification_status} overview")

            sections.append("\n".join(lines))

        self.last_used_english_fallback = _fallback_tracks_english(tracker)
        return AssistantAnswerDraft(
            answer="\n\n".join(sections),
            cited_source_keys=tuple(src.source_key for src in bundle.sources),
            verified_facts_used=tuple(dict.fromkeys(facts)),
            provider_name=self.name,
        )

    def explain_scheme(
        self,
        scheme: GroundedSchemeContext,
        *,
        focus: ExplanationFocus,
        language: Language,
    ) -> SchemeExplanationDraft:
        tracker: list[bool] = []
        self.last_used_english_fallback = False

        name = self._pick(scheme.name_en, scheme.name_te, language, tracker)
        short_desc = self._pick(scheme.short_description_en, scheme.short_description_te, language, tracker)
        benefit = self._pick(scheme.benefit_summary_en, scheme.benefit_summary_te, language, tracker)
        dept = self._pick(scheme.department_en, scheme.department_te, language, tracker)

        if focus == "benefits" and benefit:
            summary = f"{name}: {benefit}"
        elif focus == "documents":
            summary = (
                f"{name} ({dept}): {len(scheme.verified_documents)} verified document(s) and "
                f"{len(scheme.unverified_documents)} NEEDS_REVIEW document(s) listed in official records."
            )
        elif focus == "rules":
            summary = (
                f"{name} ({scheme.verification_status}): {len(scheme.verified_rules)} verified rule(s) "
                f"and {len(scheme.unverified_rules)} rule(s) marked NEEDS_REVIEW."
            )
        else:
            summary = f"{name} ({dept}): {short_desc}"

        key_benefits: list[str] = []
        if benefit:
            key_benefits.append(benefit)
        elif short_desc:
            key_benefits.append(short_desc)

        verified_reqs = [
            f"[VERIFIED] {self._pick(r.description_en, r.description_te, language, tracker)}"
            for r in scheme.verified_rules
        ]
        unverified_items = [
            f"[NEEDS_REVIEW] {self._pick(r.description_en, r.description_te, language, tracker)}"
            for r in scheme.unverified_rules
        ]
        for doc in scheme.unverified_documents:
            doc_name = self._pick(doc.name_en, doc.name_te, language, tracker)
            unverified_items.append(f"[NEEDS_REVIEW Document] {doc_name}")

        self.last_used_english_fallback = _fallback_tracks_english(tracker)
        return SchemeExplanationDraft(
            simple_summary=summary,
            key_benefits=tuple(key_benefits),
            verified_requirements=tuple(verified_reqs),
            unverified_items=tuple(unverified_items),
            cited_source_keys=tuple(src.source_key for src in scheme.sources),
            provider_name=self.name,
        )


class _BaseExternalProvider:
    """Shared JSON chat execution and response parsing for optional external LLM providers."""

    name: str = "external"
    is_external: bool = True

    def _complete_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        raise NotImplementedError

    def answer_question(
        self,
        question: str,
        bundle: GroundingBundle,
        *,
        language: Language,
        intent: IntentDetectionResult,
    ) -> AssistantAnswerDraft:
        del intent
        system_prompt = build_grounded_system_prompt(language)
        user_prompt = build_ask_user_prompt(question, bundle, language)
        data = self._complete_json(system_prompt, user_prompt)
        answer = str(data.get("answer") or "").strip()
        if not answer:
            raise ProviderError(f"{self.name} returned an empty answer")
        return AssistantAnswerDraft(
            answer=answer,
            cited_source_keys=_coerce_string_tuple(data.get("cited_source_keys")),
            verified_facts_used=_coerce_string_tuple(data.get("verified_facts_used")),
            provider_name=self.name,
        )

    def explain_scheme(
        self,
        scheme: GroundedSchemeContext,
        *,
        focus: ExplanationFocus,
        language: Language,
    ) -> SchemeExplanationDraft:
        system_prompt = build_grounded_system_prompt(language)
        user_prompt = build_explain_user_prompt(scheme, focus, language)
        data = self._complete_json(system_prompt, user_prompt)
        summary = str(data.get("simple_summary") or "").strip()
        if not summary:
            raise ProviderError(f"{self.name} returned an empty explanation summary")
        return SchemeExplanationDraft(
            simple_summary=summary,
            key_benefits=_coerce_string_tuple(data.get("key_benefits")),
            verified_requirements=_coerce_string_tuple(data.get("verified_requirements")),
            unverified_items=_coerce_string_tuple(data.get("unverified_items")),
            cited_source_keys=_coerce_string_tuple(data.get("cited_source_keys")),
            provider_name=self.name,
        )


class OllamaProvider(_BaseExternalProvider):
    """Optional free local Ollama chat provider (requires local Ollama server)."""

    name = "ollama"

    def __init__(
        self,
        *,
        base_url: str = "http://localhost:11434",
        model: str = "llama3.2",
        timeout_seconds: float = 12.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds

    def _complete_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        payload = {
            "model": self.model,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.1},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        response = _post_json(
            f"{self.base_url}/api/chat",
            payload,
            headers={},
            timeout_seconds=self.timeout_seconds,
            provider_name=self.name,
        )
        message = response.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise ProviderError("ollama response missing message.content")
        return _extract_json_object(content, self.name)


class OpenAICompatibleProvider(_BaseExternalProvider):
    """Optional OpenAI-compatible REST provider (works with Groq / OpenRouter free tiers)."""

    name = "openai_compatible"

    def __init__(
        self,
        *,
        base_url: str | None,
        api_key: SecretStr | None,
        model: str = "llama-3.1-8b-instant",
        timeout_seconds: float = 12.0,
    ) -> None:
        self.base_url = base_url.rstrip("/") if base_url else None
        self._api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds

    def _complete_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        if not self.base_url:
            raise ProviderError("openai_compatible requires AI_BASE_URL")
        if self._api_key is None or not self._api_key.get_secret_value().strip():
            raise ProviderError("openai_compatible requires AI_API_KEY")

        payload = {
            "model": self.model,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        response = _post_json(
            f"{self.base_url}/chat/completions",
            payload,
            headers={"Authorization": f"Bearer {self._api_key.get_secret_value().strip()}"},
            timeout_seconds=self.timeout_seconds,
            provider_name=self.name,
        )
        choices = response.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ProviderError("openai_compatible response missing choices")
        first = choices[0]
        message = first.get("message") if isinstance(first, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise ProviderError("openai_compatible response missing message.content")
        return _extract_json_object(content, self.name)


class GeminiRestProvider(_BaseExternalProvider):
    """Optional Google AI Studio Gemini REST provider (API key kept in x-goog-api-key header)."""

    name = "gemini"

    def __init__(
        self,
        *,
        api_key: SecretStr | None,
        model: str = "gemini-2.0-flash",
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
        timeout_seconds: float = 12.0,
    ) -> None:
        self._api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def _complete_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        if self._api_key is None or not self._api_key.get_secret_value().strip():
            raise ProviderError("gemini requires AI_API_KEY")

        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
            },
        }
        url = f"{self.base_url}/models/{self.model}:generateContent"
        response = _post_json(
            url,
            payload,
            headers={"x-goog-api-key": self._api_key.get_secret_value().strip()},
            timeout_seconds=self.timeout_seconds,
            provider_name=self.name,
        )
        candidates = response.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            raise ProviderError("gemini response missing candidates")
        content = candidates[0].get("content") if isinstance(candidates[0], dict) else None
        parts = content.get("parts") if isinstance(content, dict) else None
        text = parts[0].get("text") if isinstance(parts, list) and parts and isinstance(parts[0], dict) else None
        if not isinstance(text, str):
            raise ProviderError("gemini response missing candidate text")
        return _extract_json_object(text, self.name)


def build_provider(app_settings: Settings = settings) -> AIProvider:
    """Instantiate the configured AI provider; defaults strictly to offline GroundedFallbackProvider."""
    provider_name = app_settings.ai_provider
    if provider_name == "ollama":
        return OllamaProvider(
            base_url=app_settings.ai_base_url or "http://localhost:11434",
            model=app_settings.ai_model or "llama3.2",
            timeout_seconds=app_settings.ai_timeout_seconds,
        )
    if provider_name == "openai_compatible":
        return OpenAICompatibleProvider(
            base_url=app_settings.ai_base_url,
            api_key=app_settings.ai_api_key,
            model=app_settings.ai_model or "llama-3.1-8b-instant",
            timeout_seconds=app_settings.ai_timeout_seconds,
        )
    if provider_name == "gemini":
        return GeminiRestProvider(
            api_key=app_settings.ai_api_key,
            model=app_settings.ai_model or "gemini-2.0-flash",
            base_url=app_settings.ai_base_url or "https://generativelanguage.googleapis.com/v1beta",
            timeout_seconds=app_settings.ai_timeout_seconds,
        )
    return GroundedFallbackProvider()


def run_grounded_question(
    session: Session,
    question: str,
    *,
    scheme_slug: str | None = None,
    language: Language = "en",
    app_settings: Settings = settings,
    provider: AIProvider | None = None,
) -> ValidatedAssistantOutput:
    """Answer a citizen question safely with DB grounding, eligibility redirect, and automatic fallback."""
    cleaned_question = sanitize_user_question(question)
    bundle = build_grounding_for_question(session, cleaned_question, scheme_slug=scheme_slug)
    intent = detect_question_intent(cleaned_question)

    active_provider = provider if provider is not None else build_provider(app_settings)
    fallback_provider = GroundedFallbackProvider()

    # Personal eligibility decisions and ungrounded/fallback requests NEVER invoke external LLMs.
    if intent.is_personal_eligibility:
        draft = fallback_provider.answer_question(
            cleaned_question, bundle, language=language, intent=intent
        )
        return validate_assistant_draft(
            draft,
            bundle,
            language=language,
            mode="ELIGIBILITY_REDIRECT",
            intent=intent,
            used_english_fallback=fallback_provider.last_used_english_fallback,
        )

    if not active_provider.is_external or not bundle.schemes:
        draft = fallback_provider.answer_question(
            cleaned_question, bundle, language=language, intent=intent
        )
        return validate_assistant_draft(
            draft,
            bundle,
            language=language,
            mode="GROUNDED_FALLBACK",
            intent=intent,
            used_english_fallback=fallback_provider.last_used_english_fallback,
        )

    try:
        draft = active_provider.answer_question(
            cleaned_question, bundle, language=language, intent=intent
        )
        return validate_assistant_draft(
            draft,
            bundle,
            language=language,
            mode="AI_GENERATED",
            intent=intent,
        )
    except (ProviderError, ValueError) as exc:
        logger.warning(
            "AI provider '%s' failed; falling back to grounded responder (%s)",
            active_provider.name,
            type(exc).__name__,
        )
        fallback_reason = (
            "External AI service unavailable; showing verified database-grounded answer instead."
            if language == "en"
            else "బాహ్య AI సేవ అందుబాటులో లేదు; డేటాబేస్ ఆధారిత ధృవీకరించబడిన సమాచారం చూపబడుతోంది."
        )
        fb_draft = fallback_provider.answer_question(
            cleaned_question, bundle, language=language, intent=intent
        )
        fb_draft_with_notice = AssistantAnswerDraft(
            answer=fb_draft.answer,
            cited_source_keys=fb_draft.cited_source_keys,
            verified_facts_used=fb_draft.verified_facts_used,
            provider_name=fallback_provider.name,
            fallback_reason=fallback_reason,
        )
        return validate_assistant_draft(
            fb_draft_with_notice,
            bundle,
            language=language,
            mode="GROUNDED_FALLBACK",
            intent=intent,
            used_english_fallback=fallback_provider.last_used_english_fallback,
        )


def run_scheme_explanation(
    session: Session,
    slug: str,
    *,
    focus: ExplanationFocus = "overview",
    language: Language = "en",
    app_settings: Settings = settings,
    provider: AIProvider | None = None,
) -> ValidatedSchemeExplanation | None:
    """Generate a plain-language DB-grounded explanation for one scheme, or None if unknown."""
    bundle = build_grounding_for_scheme(session, slug)
    if bundle is None or not bundle.schemes:
        return None
    scheme = bundle.schemes[0]

    active_provider = provider if provider is not None else build_provider(app_settings)
    fallback_provider = GroundedFallbackProvider()

    if not active_provider.is_external:
        draft = fallback_provider.explain_scheme(scheme, focus=focus, language=language)
        return validate_explanation_draft(
            draft,
            scheme,
            language=language,
            mode="GROUNDED_FALLBACK",
            used_english_fallback=fallback_provider.last_used_english_fallback,
        )

    try:
        draft = active_provider.explain_scheme(scheme, focus=focus, language=language)
        return validate_explanation_draft(
            draft,
            scheme,
            language=language,
            mode="AI_GENERATED",
        )
    except (ProviderError, ValueError) as exc:
        logger.warning(
            "AI provider '%s' failed during scheme explanation; using grounded fallback (%s)",
            active_provider.name,
            type(exc).__name__,
        )
        fallback_reason = (
            "External AI service unavailable; showing verified database-grounded explanation instead."
            if language == "en"
            else "బాహ్య AI సేవ అందుబాటులో లేదు; డేటాబేస్ ఆధారిత వివరణ చూపబడుతోంది."
        )
        fb_draft = fallback_provider.explain_scheme(scheme, focus=focus, language=language)
        fb_draft_with_notice = SchemeExplanationDraft(
            simple_summary=fb_draft.simple_summary,
            key_benefits=fb_draft.key_benefits,
            verified_requirements=fb_draft.verified_requirements,
            unverified_items=fb_draft.unverified_items,
            cited_source_keys=fb_draft.cited_source_keys,
            provider_name=fallback_provider.name,
            fallback_reason=fallback_reason,
        )
        return validate_explanation_draft(
            fb_draft_with_notice,
            scheme,
            language=language,
            mode="GROUNDED_FALLBACK",
            used_english_fallback=fallback_provider.last_used_english_fallback,
        )
