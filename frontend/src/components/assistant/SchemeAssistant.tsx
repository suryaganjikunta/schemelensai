"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import { VerificationBadge } from "@/components/ui/Badges";
import {
  ArrowRightIcon,
  ExternalLinkIcon,
  SendIcon,
  ShieldCheckIcon,
  SparklesIcon,
  UserIcon,
} from "@/components/ui/Icons";
import { StateBanner } from "@/components/ui/StateBanner";
import { VoiceSpeechControls } from "@/components/ui/VoiceSpeechControls";
import { pickLocalized, toVerifyApiLanguage, UI_COPY, withLang } from "@/lib/i18n";
import { buildAssistantSpeechScript } from "@/lib/speechTts";
import type {
  ApiEnvelope,
  AssistantAnswer,
  AssistantMode,
  Language,
  SchemeSummary,
} from "@/types/api";

type ChatTurn = {
  id: number;
  question: string;
  answer: AssistantAnswer;
};

const MODE_LABELS: Record<AssistantMode, { en: string; te: string; hi: string; classes: string }> = {
  AI_GENERATED: {
    en: "AI Generated (DB-Grounded)",
    te: "AI సమాధానం (డేటాబేస్ ఆధారితం)",
    hi: "AI उत्तर (डेटाबेस आधारित)",
    classes: "border-emerald-200 bg-emerald-50 text-emerald-800",
  },
  GROUNDED_FALLBACK: {
    en: "Grounded Offline Fallback",
    te: "ఆఫ్‌లైన్ గ్రౌండెడ్ మోడ్",
    hi: "ऑफ़लाइन डेटाबेस मोड",
    classes: "border-sky-200 bg-sky-50 text-sky-900",
  },
  ELIGIBILITY_REDIRECT: {
    en: "Deterministic Eligibility Checker Redirect",
    te: "నిర్ధారిత అర్హత తనిఖీ మళ్లింపు",
    hi: "नियम-आधारित पात्रता जांच रीडायरेक्ट",
    classes: "border-amber-200 bg-amber-50 text-amber-950",
  },
};

export function SchemeAssistant({
  lang,
  fixedSchemeSlug,
  fixedSchemeName,
  availableSchemes = [],
}: {
  lang: Language;
  fixedSchemeSlug?: string;
  fixedSchemeName?: string;
  availableSchemes?: SchemeSummary[];
}) {
  const copy = UI_COPY[lang];
  const [question, setQuestion] = useState("");
  const [selectedSlug, setSelectedSlug] = useState<string>(fixedSchemeSlug ?? "");
  const [loading, setLoading] = useState(false);
  const [pendingQuestion, setPendingQuestion] = useState<string | null>(null);
  const [errorState, setErrorState] = useState<{ title: string; description: string } | null>(null);
  const [turns, setTurns] = useState<ChatTurn[]>([]);

  const starterPrompts = fixedSchemeSlug
    ? lang === "te"
      ? [
          "ఈ పథకం ప్రయోజనాలు ఏమిటి?",
          "ఈ పథకానికి అవసరమైన పత్రాలు ఏవి?",
          "నాకు ఈ పథకానికి అర్హత ఉందా?",
        ]
      : lang === "hi"
        ? [
            "इस योजना के मुख्य लाभ क्या हैं?",
            "इस योजना के लिए कौन से दस्तावेज़ चाहिए?",
            "क्या मैं इस योजना के लिए पात्र हूँ?",
          ]
        : [
            `What benefits does ${fixedSchemeName ?? "this scheme"} provide?`,
            `What documents are required for ${fixedSchemeName ?? "this scheme"}?`,
            `What are the verified rules for ${fixedSchemeName ?? "this scheme"}?`,
            "Am I eligible for this scheme?",
          ]
    : lang === "te"
      ? [
          "నమోదైన పథకాలు ఏమిటి?",
          "PM-KISAN పథకం ప్రయోజనాలు ఏమిటి?",
          "AP పోస్ట్-మెట్రిక్ స్కాలర్‌షిప్ నియమాలు ఏమిటి?",
          "నాకు PM-KISAN అర్హత ఉందా?",
        ]
      : lang === "hi"
        ? [
            "कौन-कौन सी सरकारी योजनाएँ उपलब्ध हैं?",
            "PM-KISAN योजना के क्या लाभ हैं?",
            "AP पोस्ट-मैट्रिक छात्रवृत्ति के नियम क्या हैं?",
            "क्या मैं PM-KISAN के लिए पात्र हूँ?",
          ]
        : [
            "What schemes are available?",
            "What benefits does PM-KISAN provide?",
            "What are the eligibility criteria for AP Post-Matric Scholarship?",
            "Am I eligible for PM-KISAN?",
          ];

  async function submitQuestion(text: string) {
    const trimmed = text.trim();
    setErrorState(null);

    if (trimmed.length < 3 || trimmed.length > 500) {
      setErrorState({
        title:
          lang === "te"
            ? "సరైన ప్రశ్న నమోదు చేయండి"
            : lang === "hi"
              ? "मान्य प्रश्न दर्ज करें"
              : "Invalid question length",
        description:
          lang === "te"
            ? "ప్రశ్న కనీసం 3 అక్షరాల నుండి గరిష్టంగా 500 అక్షరాల మధ్య ఉండాలి."
            : lang === "hi"
              ? "कृपया 3 से 500 अक्षरों के बीच प्रश्न दर्ज करें।"
              : "Please enter a question between 3 and 500 characters.",
      });
      return;
    }

    const scopeSlug = fixedSchemeSlug ?? (selectedSlug || null);
    setPendingQuestion(trimmed);
    setQuestion("");
    setLoading(true);
    try {
      const res = await fetch("/api/assistant/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: trimmed,
          scheme_slug: scopeSlug,
          language: toVerifyApiLanguage(lang),
        }),
        cache: "no-store",
      });

      const body = (await res.json()) as Partial<ApiEnvelope<AssistantAnswer>>;
      if (res.ok && body.success === true && body.data) {
        const nextAnswer = body.data;
        setTurns((prev) => [...prev, { id: Date.now(), question: trimmed, answer: nextAnswer }]);
        return;
      }

      setQuestion(trimmed);

      if (body.success === false && body.error) {
        const detailMsg = body.error.details?.map((d) => d.msg).join(" ") ?? "";
        setErrorState({
          title:
            res.status === 422
              ? "Please check your question"
              : res.status === 503
                ? "Assistant service unavailable"
                : "Unable to answer question",
          description: detailMsg ? `${body.error.message} ${detailMsg}` : body.error.message,
        });
        return;
      }

      setErrorState({
        title: "Unexpected API response",
        description: `Assistant service returned HTTP ${res.status}.`,
      });
    } catch {
      setErrorState({
        title: "Network error",
        description: "Unable to reach the assistant service. Please check connectivity and retry.",
      });
    } finally {
      setPendingQuestion(null);
      setLoading(false);
    }
  }

  function handleFormSubmit(e: FormEvent) {
    e.preventDefault();
    void submitQuestion(question);
  }

  function handleReset() {
    setQuestion("");
    setPendingQuestion(null);
    setErrorState(null);
    setTurns([]);
  }

  return (
    <section
      aria-labelledby="assistant-section-heading"
      className="surface-card overflow-hidden rounded-2xl"
    >
      <div className="border-b border-slate-200 bg-gradient-to-r from-[#0f2744] to-[#173a6b] px-5 py-4 text-white sm:px-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white/15 text-blue-100">
              <SparklesIcon className="h-4.5 w-4.5" />
            </span>
            <div>
              <h2 id="assistant-section-heading" className="text-base font-bold text-white sm:text-lg">
                {fixedSchemeName
                  ? lang === "te"
                    ? `${fixedSchemeName} — AI సహాయకుడు`
                    : lang === "hi"
                      ? `${fixedSchemeName} — AI सहायक`
                      : `Ask About ${fixedSchemeName}`
                  : copy.assistantTitle}
              </h2>
              <p className="mt-0.5 text-xs text-blue-100">{copy.assistantPrivacyNote}</p>
            </div>
          </div>
        </div>
      </div>

      <div className="space-y-5 bg-slate-50/50 p-5 sm:p-6">
        {lang === "hi" ? (
          <StateBanner tone="info" title={copy.langNoteTitle} description={copy.fallbackNotice} />
        ) : null}

        <div aria-live="polite" className="space-y-5">
          {turns.length === 0 && !pendingQuestion ? (
            <div className="rounded-xl border border-dashed border-slate-300 bg-white p-5">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                {lang === "te"
                  ? "నమూనా ప్రశ్నలు:"
                  : lang === "hi"
                    ? "उदाहरण प्रश्न:"
                    : "Try asking:"}
              </p>
              <div className="mt-3 grid gap-2.5 sm:grid-cols-2">
                {starterPrompts.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    disabled={loading}
                    onClick={() => {
                      void submitQuestion(prompt);
                    }}
                    className="flex min-h-[44px] items-center justify-between gap-2 rounded-xl border border-slate-200 bg-slate-50/70 px-3.5 py-2.5 text-left text-xs font-medium text-[#0f2744] transition-all hover:border-blue-300 hover:bg-blue-50/60 disabled:opacity-50"
                  >
                    <span>{prompt}</span>
                    <ArrowRightIcon className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                  </button>
                ))}
              </div>
            </div>
          ) : null}

          {turns.map((turn) => (
            <div key={turn.id} className="animate-fade-in space-y-3">
              <div className="flex justify-end">
                <div className="flex max-w-[90%] items-start gap-2.5 sm:max-w-[80%]">
                  <div className="rounded-2xl rounded-tr-sm bg-[#0f2744] px-4 py-2.5 text-sm text-white shadow-xs">
                    {turn.question}
                  </div>
                  <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-blue-100 text-[#0f2744]">
                    <UserIcon className="h-4 w-4" />
                  </span>
                </div>
              </div>

              <div className="flex items-start gap-3">
                <span className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-[#0f2744] to-[#1d4ed8] text-white shadow-xs">
                  <SparklesIcon className="h-4 w-4" />
                </span>
                <div className="min-w-0 flex-1 space-y-3.5 rounded-2xl rounded-tl-sm border border-slate-200 bg-white p-4 shadow-xs sm:p-5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span
                      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${MODE_LABELS[turn.answer.mode].classes}`}
                    >
                      <ShieldCheckIcon className="h-3.5 w-3.5" />
                      {MODE_LABELS[turn.answer.mode][lang]}
                    </span>
                  </div>

                  {turn.answer.fallback_notice ? (
                    <StateBanner
                      tone="info"
                      title={copy.langNoteTitle}
                      description={turn.answer.fallback_notice}
                    />
                  ) : null}

                  {turn.answer.redirect_to_eligibility_checker ? (
                    <div className="rounded-xl border border-amber-300 bg-amber-50 p-4">
                      <p className="text-sm font-semibold text-amber-950">
                        {lang === "te"
                          ? "వ్యక్తిగత అర్హత కోసం నిర్ధారిత తనిఖీ సాధనాన్ని ఉపయోగించండి"
                          : lang === "hi"
                            ? "व्यक्तिगत पात्रता के लिए नियम-आधारित जांच उपकरण का उपयोग करें"
                            : "Use the Deterministic Eligibility Checker"}
                      </p>
                      <p className="mt-1 text-xs text-amber-900">
                        {lang === "te"
                          ? "AI చాట్ వ్యక్తిగత అర్హతను నిర్ణయించదు. ధృవీకరించబడిన నిబంధనలతో ఖచ్చితమైన ఫలితం పొందడానికి క్రింది లింక్‌పై క్లిక్ చేయండి."
                          : lang === "hi"
                            ? "AI चैट व्यक्तिगत पात्रता तय नहीं करती। सत्यापित नियमों के साथ सटीक परिणाम के लिए नीचे दिए गए लिंक को खोलें।"
                            : "AI never calculates or decides eligibility. Open the deterministic rule checker below to evaluate verified criteria safely."}
                      </p>
                      <div className="mt-3 flex flex-wrap gap-2">
                        {turn.answer.eligibility_checker_paths.map((path) => {
                          const isSamePageAnchor =
                            Boolean(fixedSchemeSlug) && path === `/schemes/${fixedSchemeSlug}`;
                          return (
                            <Link
                              key={path}
                              href={isSamePageAnchor ? "#eligibility-checker" : withLang(path, lang)}
                              className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg bg-[#0f2744] px-3.5 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-slate-800"
                            >
                              {copy.checkEligibility} ({path})
                              <ArrowRightIcon className="h-3.5 w-3.5" />
                            </Link>
                          );
                        })}
                      </div>
                    </div>
                  ) : null}

                  <div className="space-y-1.5 text-sm leading-relaxed whitespace-pre-line text-slate-800">
                    {turn.answer.answer}
                  </div>

                  <VoiceSpeechControls
                    lang={lang}
                    buildScript={(voiceLang) => buildAssistantSpeechScript(turn.answer, voiceLang)}
                  />

                  {turn.answer.unverified_warnings.length > 0 ? (
                    <StateBanner
                      tone="warning"
                      title={copy.pendingRulesGroup}
                      description={turn.answer.unverified_warnings.join(" ")}
                    />
                  ) : null}

                  {turn.answer.matched_schemes.length > 0 ? (
                    <div>
                      <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                        {copy.navSchemes}
                      </h3>
                      <div className="mt-2 flex flex-wrap gap-2">
                        {turn.answer.matched_schemes.map((scheme) => (
                          <Link
                            key={scheme.slug}
                            href={withLang(`/schemes/${scheme.slug}`, lang)}
                            className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-[#0f2744] transition-colors hover:border-blue-300"
                          >
                            <span>{pickLocalized(scheme.name, lang).text}</span>
                            <VerificationBadge status={scheme.verification_status} lang={lang} />
                          </Link>
                        ))}
                      </div>
                    </div>
                  ) : null}

                  {turn.answer.sources.length > 0 ? (
                    <div className="border-t border-slate-100 pt-3">
                      <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                        {copy.officialSourcesTitle}
                      </h3>
                      <ul className="mt-2 space-y-1.5 text-xs">
                        {turn.answer.sources.map((src) => (
                          <li key={src.source_key}>
                            <a
                              href={src.url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-1 font-medium text-[#1d4ed8] hover:underline"
                            >
                              {src.title}
                              <ExternalLinkIcon className="h-3 w-3" />
                            </a>{" "}
                            <span className="text-slate-500">
                              ({src.authority} · Accessed {src.accessed_at})
                            </span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}

                  <div className="rounded-lg bg-slate-50 px-3 py-2 text-[11px] leading-relaxed text-slate-500">
                    {turn.answer.disclaimer}
                  </div>
                </div>
              </div>
            </div>
          ))}

          {pendingQuestion ? (
            <div className="space-y-3">
              <div className="flex justify-end">
                <div className="flex max-w-[90%] items-start gap-2.5 sm:max-w-[80%]">
                  <div className="rounded-2xl rounded-tr-sm bg-[#0f2744] px-4 py-2.5 text-sm text-white shadow-xs">
                    {pendingQuestion}
                  </div>
                  <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-blue-100 text-[#0f2744]">
                    <UserIcon className="h-4 w-4" />
                  </span>
                </div>
              </div>
              <div className="flex items-center gap-3">
                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-[#0f2744] to-[#1d4ed8] text-white">
                  <SparklesIcon className="h-4 w-4 animate-pulse" />
                </span>
                <div className="rounded-2xl rounded-tl-sm border border-slate-200 bg-white px-4 py-3 text-xs font-medium text-slate-600 shadow-xs">
                  {copy.assistantThinkingBtn}
                </div>
              </div>
            </div>
          ) : null}
        </div>

        <form
          onSubmit={handleFormSubmit}
          aria-busy={loading}
          className="space-y-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs"
        >
          {!fixedSchemeSlug && availableSchemes.length > 0 ? (
            <div>
              <label htmlFor="assistant-scheme-scope" className="block text-xs font-semibold text-slate-700">
                {lang === "te"
                  ? "పథకం పరిధి (ఐచ్ఛికం)"
                  : lang === "hi"
                    ? "योजना का दायरा (वैकल्पिक)"
                    : "Scheme Scope (Optional)"}
              </label>
              <select
                id="assistant-scheme-scope"
                value={selectedSlug}
                onChange={(e) => setSelectedSlug(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-slate-50/70 px-3 py-2 text-sm text-slate-900 transition-colors focus:border-[#1d4ed8] focus:bg-white sm:max-w-md"
              >
                <option value="">
                  {lang === "te"
                    ? "అన్ని నమోదైన పథకాలు (స్వయంచాలక శోధన)"
                    : lang === "hi"
                      ? "सभी पंजीकृत योजनाएँ (स्वचालित मिलान)"
                      : "All registered schemes (auto-match)"}
                </option>
                {availableSchemes.map((scheme) => {
                  const name = pickLocalized(scheme.name, lang).text;
                  return (
                    <option key={scheme.slug} value={scheme.slug}>
                      {name}
                    </option>
                  );
                })}
              </select>
            </div>
          ) : null}

          <div>
            <div className="flex items-center justify-between gap-2">
              <label htmlFor="assistant-question-input" className="block text-xs font-semibold text-slate-700">
                {lang === "te" ? "మీ ప్రశ్న" : lang === "hi" ? "आपका प्रश्न" : "Your Question"}
              </label>
              <span className="text-xs text-slate-400">{question.trim().length}/500</span>
            </div>
            <textarea
              id="assistant-question-input"
              rows={3}
              maxLength={500}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder={copy.assistantPlaceholder}
              className="mt-1 w-full rounded-xl border border-slate-300 bg-slate-50/70 px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 transition-colors focus:border-[#1d4ed8] focus:bg-white"
            />
          </div>

          {errorState ? (
            <StateBanner tone="error" title={errorState.title} description={errorState.description} />
          ) : null}

          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2.5">
              <button
                type="submit"
                disabled={loading}
                className="inline-flex min-h-[44px] items-center gap-2 rounded-lg bg-[#1d4ed8] px-4 py-2 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-60"
              >
                <SendIcon className="h-4 w-4" />
                {loading ? copy.assistantThinkingBtn : copy.assistantAskBtn}
              </button>
              <button
                type="button"
                disabled={loading}
                onClick={handleReset}
                className="min-h-[44px] rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50"
              >
                {copy.resetBtn}
              </button>
            </div>
          </div>
        </form>
      </div>
    </section>
  );
}
