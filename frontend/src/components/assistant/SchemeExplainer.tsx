"use client";

import { useState } from "react";

import { ReviewStatusBadge } from "@/components/ui/Badges";
import { BookOpenIcon, ExternalLinkIcon, ShieldCheckIcon } from "@/components/ui/Icons";
import { StateBanner } from "@/components/ui/StateBanner";
import { pickLocalized, UI_COPY } from "@/lib/i18n";
import type {
  ApiEnvelope,
  ExplanationFocus,
  Language,
  SchemeExplanation,
  VerificationStatus,
} from "@/types/api";

const FOCUS_OPTIONS: Array<{ value: ExplanationFocus; en: string; te: string }> = [
  { value: "overview", en: "Complete Overview", te: "పూర్తి అవలోకనం" },
  { value: "benefits", en: "Benefits Summary", te: "ప్రయోజనాలు" },
  { value: "rules", en: "Eligibility Rules", te: "అర్హత నియమాలు" },
  { value: "documents", en: "Required Documents", te: "అవసరమైన పత్రాలు" },
];

export function SchemeExplainer({
  schemeSlug,
  schemeName,
  verificationStatus,
  lang,
}: {
  schemeSlug: string;
  schemeName: string;
  verificationStatus: VerificationStatus;
  lang: Language;
}) {
  const copy = UI_COPY[lang];
  const [focus, setFocus] = useState<ExplanationFocus>("overview");
  const [loading, setLoading] = useState(false);
  const [errorState, setErrorState] = useState<{ title: string; description: string } | null>(null);
  const [explanation, setExplanation] = useState<SchemeExplanation | null>(null);

  async function handleExplain(nextFocus: ExplanationFocus = focus) {
    setErrorState(null);
    setExplanation(null);
    setLoading(true);
    try {
      const res = await fetch(`/api/schemes/${encodeURIComponent(schemeSlug)}/explain`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ language: lang, focus: nextFocus }),
        cache: "no-store",
      });

      const body = (await res.json()) as Partial<ApiEnvelope<SchemeExplanation>>;
      if (res.ok && body.success === true && body.data) {
        setExplanation(body.data);
        return;
      }

      if (body.success === false && body.error) {
        setErrorState({
          title:
            res.status === 503
              ? "Explanation service unavailable"
              : res.status === 404
                ? "Scheme not found"
                : "Unable to generate explanation",
          description: body.error.message,
        });
        return;
      }

      setErrorState({
        title: "Unexpected API response",
        description: `Explanation endpoint returned HTTP ${res.status}.`,
      });
    } catch {
      setErrorState({
        title: "Network error",
        description: "Unable to reach the explanation service. Please retry.",
      });
    } finally {
      setLoading(false);
    }
  }

  return (
    <section
      aria-labelledby="explainer-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs sm:p-6"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2
            id="explainer-heading"
            className="flex items-center gap-2 text-lg font-bold text-[#0f2744]"
          >
            <BookOpenIcon className="h-5 w-5 text-[#1d4ed8]" />
            {copy.explainerTitle}
          </h2>
          <p className="mt-1 text-xs text-slate-600">{copy.explainerSubtitle}</p>
        </div>

        <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-xs font-medium text-slate-700">
          {verificationStatus}
        </span>
      </div>

      <div className="mt-4 flex flex-wrap items-end gap-3">
        <div>
          <label htmlFor="explain-focus" className="block text-xs font-medium text-slate-700">
            {lang === "te" ? "వివరణ అంశం" : "Explanation Focus"}
          </label>
          <select
            id="explain-focus"
            value={focus}
            onChange={(e) => setFocus(e.target.value as ExplanationFocus)}
            className="mt-1 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
          >
            {FOCUS_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {lang === "te" ? opt.te : opt.en}
              </option>
            ))}
          </select>
        </div>

        <button
          type="button"
          onClick={() => void handleExplain(focus)}
          disabled={loading}
          className="rounded-md bg-[#0f2744] px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {loading
            ? lang === "te"
              ? "వివరణ సిద్ధమవుతోంది..."
              : "Generating..."
            : lang === "te"
              ? `${schemeName} సరళ వివరణ చూడండి`
              : "Explain in Simple Language"}
        </button>
      </div>

      {errorState ? (
        <div className="mt-4">
          <StateBanner tone="error" title={errorState.title} description={errorState.description} />
        </div>
      ) : null}

      {!explanation && !loading && !errorState ? (
        <p className="mt-4 rounded-lg border border-dashed border-slate-200 bg-slate-50/70 p-3.5 text-xs text-slate-600">
          {lang === "te"
            ? "సరళమైన, మూలాధార పథక సారాంశాన్ని పొందడానికి పై బటన్‌ను క్లిక్ చేయండి."
            : "Select a topic and click \"Explain in Simple Language\" for a verified plain-language breakdown."}
        </p>
      ) : null}

      {explanation ? (
        <div aria-live="polite" className="mt-5 space-y-4 border-t border-slate-200 pt-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-xs font-semibold text-[#0f2744]">
              <ShieldCheckIcon className="h-3.5 w-3.5 text-[#1d4ed8]" />
              {explanation.mode === "AI_GENERATED"
                ? "AI Generated (DB-Grounded)"
                : "Grounded Offline Fallback"}
            </span>
            <a
              href="#eligibility-checker"
              className="text-xs font-semibold text-[#1d4ed8] hover:underline"
            >
              {lang === "te" ? "అర్హత తనిఖీకి వెళ్ళండి →" : "Jump to Eligibility Checker →"}
            </a>
          </div>

          {explanation.fallback_notice ? (
            <StateBanner
              tone="info"
              title={lang === "te" ? "మోడ్ / భాష గమనిక" : "Grounding Notice"}
              description={explanation.fallback_notice}
            />
          ) : null}

          <div className="rounded-lg border border-slate-200 bg-slate-50/60 p-4">
            <p className="text-sm leading-relaxed text-slate-800">{explanation.simple_summary}</p>
          </div>

          {explanation.key_benefits.length > 0 ? (
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                {lang === "te" ? "ప్రధాన ప్రయోజనాలు" : "Key Benefits"}
              </h3>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-800">
                {explanation.key_benefits.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </div>
          ) : null}

          {explanation.verified_requirements.length > 0 ? (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50/50 p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-emerald-900">
                {lang === "te"
                  ? `ధృవీకరించబడిన నిబంధనలు (${explanation.verified_requirements.length})`
                  : `Verified Requirements (${explanation.verified_requirements.length})`}
              </h3>
              <ul className="mt-2 space-y-1.5 text-xs leading-relaxed text-emerald-950">
                {explanation.verified_requirements.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </div>
          ) : null}

          {explanation.unverified_items.length > 0 ? (
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-amber-950">
                {lang === "te"
                  ? `అధికారిక నిర్ధారణ పెండింగ్ (${explanation.unverified_items.length} NEEDS_REVIEW)`
                  : `Pending Official Confirmation (${explanation.unverified_items.length} NEEDS_REVIEW)`}
              </h3>
              <ul className="mt-2 space-y-1.5 text-xs leading-relaxed text-amber-950">
                {explanation.unverified_items.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </div>
          ) : null}

          {explanation.required_documents.length > 0 ? (
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                {lang === "te" ? "అవసరమైన పత్రాలు" : "Required Documents"}
              </h3>
              <ul className="mt-2 space-y-2">
                {explanation.required_documents.map((doc) => {
                  const docName = pickLocalized(doc.name, lang);
                  return (
                    <li
                      key={doc.document_key}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-slate-200 bg-white px-3 py-2 text-xs"
                    >
                      <span className="font-medium text-slate-800">{docName.text}</span>
                      <ReviewStatusBadge status={doc.review_status} />
                    </li>
                  );
                })}
              </ul>
            </div>
          ) : null}

          {explanation.sources.length > 0 ? (
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                {lang === "te" ? "అధికారిక మూలాలు" : "Cited Official Sources"}
              </h3>
              <ul className="mt-2 space-y-1.5 text-xs">
                {explanation.sources.map((src) => (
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
                    <span className="text-slate-500">({src.authority})</span>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
            {explanation.disclaimer}
          </div>
        </div>
      ) : null}
    </section>
  );
}
