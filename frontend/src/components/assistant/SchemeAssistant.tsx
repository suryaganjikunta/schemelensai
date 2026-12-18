"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import { VerificationBadge } from "@/components/ui/Badges";
import {
  ArrowRightIcon,
  ExternalLinkIcon,
  MessageSquareIcon,
  ShieldCheckIcon,
} from "@/components/ui/Icons";
import { StateBanner } from "@/components/ui/StateBanner";
import { pickLocalized, UI_COPY, withLang } from "@/lib/i18n";
import type {
  ApiEnvelope,
  AssistantAnswer,
  AssistantMode,
  Language,
  SchemeSummary,
} from "@/types/api";

const MODE_LABELS: Record<AssistantMode, { en: string; te: string; classes: string }> = {
  AI_GENERATED: {
    en: "AI Generated (DB-Grounded)",
    te: "AI సమాధానం (డేటాబేస్ ఆధారితం)",
    classes: "border-emerald-200 bg-emerald-50 text-emerald-800",
  },
  GROUNDED_FALLBACK: {
    en: "Grounded Offline Fallback",
    te: "ఆఫ్‌లైన్ గ్రౌండెడ్ మోడ్",
    classes: "border-sky-200 bg-sky-50 text-sky-900",
  },
  ELIGIBILITY_REDIRECT: {
    en: "Deterministic Eligibility Checker Redirect",
    te: "నిర్ధారిత అర్హత తనిఖీ మళ్లింపు",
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
  const [errorState, setErrorState] = useState<{ title: string; description: string } | null>(null);
  const [answer, setAnswer] = useState<AssistantAnswer | null>(null);

  const starterPrompts = fixedSchemeSlug
    ? lang === "te"
      ? [
          "ఈ పథకం ప్రయోజనాలు ఏమిటి?",
          "ఈ పథకానికి అవసరమైన పత్రాలు ఏవి?",
          "నాకు ఈ పథకానికి అర్హత ఉందా?",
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
      : [
          "What schemes are available?",
          "What benefits does PM-KISAN provide?",
          "What are the eligibility criteria for AP Post-Matric Scholarship?",
          "Am I eligible for PM-KISAN?",
        ];

  async function submitQuestion(text: string) {
    const trimmed = text.trim();
    setErrorState(null);
    setAnswer(null);

    if (trimmed.length < 3 || trimmed.length > 500) {
      setErrorState({
        title: lang === "te" ? "సరైన ప్రశ్న నమోదు చేయండి" : "Invalid question length",
        description:
          lang === "te"
            ? "ప్రశ్న కనీసం 3 అక్షరాల నుండి గరిష్టంగా 500 అక్షరాల మధ్య ఉండాలి."
            : "Please enter a question between 3 and 500 characters.",
      });
      return;
    }

    const scopeSlug = fixedSchemeSlug ?? (selectedSlug || null);
    setLoading(true);
    try {
      const res = await fetch("/api/assistant/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: trimmed,
          scheme_slug: scopeSlug,
          language: lang,
        }),
        cache: "no-store",
      });

      const body = (await res.json()) as Partial<ApiEnvelope<AssistantAnswer>>;
      if (res.ok && body.success === true && body.data) {
        setAnswer(body.data);
        return;
      }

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
      setLoading(false);
    }
  }

  function handleFormSubmit(e: FormEvent) {
    e.preventDefault();
    void submitQuestion(question);
  }

  function handleReset() {
    setQuestion("");
    setErrorState(null);
    setAnswer(null);
  }

  return (
    <section
      aria-labelledby="assistant-section-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs sm:p-6"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2
            id="assistant-section-heading"
            className="flex items-center gap-2 text-lg font-bold text-[#0f2744] sm:text-xl"
          >
            <MessageSquareIcon className="h-5 w-5 text-[#1d4ed8]" />
            {fixedSchemeName
              ? lang === "te"
                ? `${fixedSchemeName} — AI సహాయకుడు`
                : `Ask About ${fixedSchemeName}`
              : copy.assistantTitle}
          </h2>
          <p className="mt-1 text-xs leading-relaxed text-slate-600 sm:text-sm">
            {copy.assistantSubtitle}
          </p>
        </div>
      </div>

      <p className="mt-3 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">
        {copy.assistantPrivacyNote}
      </p>

      <div className="mt-4">
        <p className="text-xs font-medium text-slate-600">
          {lang === "te" ? "నమూనా ప్రశ్నలు:" : "Try asking:"}
        </p>
        <div className="mt-2 flex flex-wrap gap-2">
          {starterPrompts.map((prompt) => (
            <button
              key={prompt}
              type="button"
              disabled={loading}
              onClick={() => {
                setQuestion(prompt);
                void submitQuestion(prompt);
              }}
              className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-left text-xs font-medium text-[#0f2744] transition-colors hover:border-blue-300 hover:bg-blue-50/50 disabled:opacity-50"
            >
              {prompt}
            </button>
          ))}
        </div>
      </div>

      <form onSubmit={handleFormSubmit} aria-busy={loading} className="mt-4 space-y-3">
        {!fixedSchemeSlug && availableSchemes.length > 0 ? (
          <div>
            <label htmlFor="assistant-scheme-scope" className="block text-xs font-medium text-slate-700">
              {lang === "te" ? "పథకం పరిధి (ఐచ్ఛికం)" : "Scheme Scope (Optional)"}
            </label>
            <select
              id="assistant-scheme-scope"
              value={selectedSlug}
              onChange={(e) => setSelectedSlug(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 sm:max-w-md"
            >
              <option value="">
                {lang === "te"
                  ? "అన్ని నమోదైన పథకాలు (స్వయంచాలక శోధన)"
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
            <label htmlFor="assistant-question-input" className="block text-xs font-medium text-slate-700">
              {lang === "te" ? "మీ ప్రశ్న" : "Your Question"}
            </label>
            <span className="text-xs text-slate-500">{question.trim().length}/500</span>
          </div>
          <textarea
            id="assistant-question-input"
            rows={3}
            maxLength={500}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder={
              lang === "te"
                ? "పథకం ప్రయోజనాలు, అవసరమైన పత్రాలు లేదా నిబంధనల గురించి అడగండి..."
                : "Ask about scheme benefits, required documents, rules, or sources..."
            }
            className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400"
          />
        </div>

        {errorState ? (
          <StateBanner tone="error" title={errorState.title} description={errorState.description} />
        ) : null}

        <div className="flex flex-wrap items-center gap-3">
          <button
            type="submit"
            disabled={loading}
            className="rounded-md bg-[#1d4ed8] px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {loading
              ? lang === "te"
                ? "సమాధానం సిద్ధమవుతోంది..."
                : "Answering..."
              : lang === "te"
                ? "ప్రశ్న అడగండి"
                : "Ask Assistant"}
          </button>
          <button
            type="button"
            disabled={loading}
            onClick={handleReset}
            className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            {lang === "te" ? "క్లియర్" : "Clear"}
          </button>
        </div>
      </form>

      {answer ? (
        <div aria-live="polite" className="mt-6 space-y-4 border-t border-slate-200 pt-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${MODE_LABELS[answer.mode].classes}`}
            >
              <ShieldCheckIcon className="h-3.5 w-3.5" />
              {lang === "te" ? MODE_LABELS[answer.mode].te : MODE_LABELS[answer.mode].en}
            </span>
          </div>

          {answer.fallback_notice ? (
            <StateBanner
              tone="info"
              title={lang === "te" ? "మోడ్ / భాష గమనిక" : "Notice"}
              description={answer.fallback_notice}
            />
          ) : null}

          {answer.redirect_to_eligibility_checker ? (
            <div className="rounded-lg border border-amber-300 bg-amber-50 p-4">
              <p className="text-sm font-semibold text-amber-950">
                {lang === "te"
                  ? "వ్యక్తిగత అర్హత కోసం నిర్ధారిత తనిఖీ సాధనాన్ని ఉపయోగించండి"
                  : "Use the Deterministic Eligibility Checker"}
              </p>
              <p className="mt-1 text-xs text-amber-900">
                {lang === "te"
                  ? "AI చాట్ వ్యక్తిగత అర్హతను నిర్ణయించదు. ధృవీకరించబడిన నిబంధనలతో ఖచ్చితమైన ఫలితం పొందడానికి క్రింది లింక్‌పై క్లిక్ చేయండి."
                  : "AI never calculates or decides eligibility. Open the deterministic rule checker below to evaluate verified criteria safely."}
              </p>
              <div className="mt-3 flex flex-wrap gap-2">
                {answer.eligibility_checker_paths.map((path) => {
                  const isSamePageAnchor =
                    Boolean(fixedSchemeSlug) && path === `/schemes/${fixedSchemeSlug}`;
                  return (
                    <Link
                      key={path}
                      href={isSamePageAnchor ? "#eligibility-checker" : withLang(path, lang)}
                      className="inline-flex items-center gap-1.5 rounded-md bg-[#0f2744] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-slate-800"
                    >
                      {lang === "te" ? "అర్హత తనిఖీ తెరవండి" : `Open Eligibility Checker (${path})`}
                      <ArrowRightIcon className="h-3.5 w-3.5" />
                    </Link>
                  );
                })}
              </div>
            </div>
          ) : null}

          <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-4">
            <div className="space-y-1.5 text-sm leading-relaxed whitespace-pre-line text-slate-800">
              {answer.answer}
            </div>
          </div>

          {answer.unverified_warnings.length > 0 ? (
            <StateBanner
              tone="warning"
              title={
                lang === "te"
                  ? "కొన్ని నిబంధనలు NEEDS_REVIEW స్థితిలో ఉన్నాయి"
                  : "Verification Warning (NEEDS_REVIEW items present)"
              }
              description={answer.unverified_warnings.join(" ")}
            />
          ) : null}

          {answer.matched_schemes.length > 0 ? (
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                {lang === "te" ? "సంబంధిత పథకాలు" : "Referenced Schemes"}
              </h3>
              <div className="mt-2 flex flex-wrap gap-2">
                {answer.matched_schemes.map((scheme) => (
                  <Link
                    key={scheme.slug}
                    href={withLang(`/schemes/${scheme.slug}`, lang)}
                    className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-[#0f2744] hover:border-blue-300"
                  >
                    <span>{pickLocalized(scheme.name, lang).text}</span>
                    <VerificationBadge status={scheme.verification_status} />
                  </Link>
                ))}
              </div>
            </div>
          ) : null}

          {answer.sources.length > 0 ? (
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                {lang === "te" ? "అధికారిక మూలాలు" : "Official Sources"}
              </h3>
              <ul className="mt-2 space-y-1.5 text-xs">
                {answer.sources.map((src) => (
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

          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
            {answer.disclaimer}
          </div>
        </div>
      ) : null}
    </section>
  );
}
