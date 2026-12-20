import Link from "next/link";

import { EligibilityResultActions } from "@/components/eligibility/EligibilityResultActions";
import { TeluguSpeechControls } from "@/components/eligibility/TeluguSpeechControls";
import {
  OutcomeBadge,
  ReviewStatusBadge,
  RuleEvalStatusBadge,
  VerificationBadge,
} from "@/components/ui/Badges";
import { AlertTriangleIcon, ExternalLinkIcon, ShieldCheckIcon } from "@/components/ui/Icons";
import { pickLocalized, UI_COPY, withLang } from "@/lib/i18n";
import type { EligibilityAssessment, Language } from "@/types/api";

export function EligibilityResult({
  assessment,
  lang = "en",
}: {
  assessment: EligibilityAssessment;
  lang?: Language;
}) {
  const copy = UI_COPY[lang];
  const benefitText = pickLocalized(assessment.benefit_summary, lang);
  const processText = pickLocalized(assessment.application_process, lang);
  const documents = assessment.required_documents ?? [];
  const alternatives = assessment.alternative_schemes ?? [];
  const passedCount = assessment.rule_results.filter((r) => r.status === "PASSED").length;
  const failedCount = assessment.rule_results.filter((r) => r.status === "FAILED").length;
  const missingCount = assessment.rule_results.filter((r) => r.status === "MISSING_DATA").length;
  const reviewCount = assessment.rule_results.filter(
    (r) => r.status === "UNVERIFIED_RULE" || r.status === "MANUAL_REVIEW" || r.status === "CONFLICTING_DATA",
  ).length;
  const applyHref = assessment.application_url || assessment.official_url;

  return (
    <section
      aria-live="polite"
      aria-labelledby="assessment-heading"
      className="mt-6 space-y-5 rounded-xl border border-slate-200 bg-white p-5 shadow-xs sm:p-6"
    >
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            {copy.resultHeading}
          </p>
          <h3 id="assessment-heading" className="mt-1 text-lg font-bold text-[#0f2744]">
            {assessment.scheme_name}
          </h3>
        </div>
        <div className="flex flex-col items-start gap-2 sm:items-end">
          <OutcomeBadge outcome={assessment.outcome} lang={lang} />
          <span
            className={`text-xs font-medium ${
              assessment.is_definitive ? "text-slate-700" : "text-amber-800"
            }`}
          >
            {assessment.is_definitive ? copy.definitiveDecision : copy.nonDefinitiveDecision}
          </span>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600">
        <VerificationBadge status={assessment.scheme_verification_status} lang={lang} />
        <span>
          {assessment.verified_rules_count} {copy.verifiedRulesWord} ·{" "}
          {assessment.unverified_rules_count} {copy.needsReviewWord}
        </span>
        {assessment.last_verified_at ? (
          <span>
            {copy.lastVerifiedLabel} {assessment.last_verified_at.slice(0, 10)}
          </span>
        ) : null}
        {assessment.official_url ? (
          <a
            href={assessment.official_url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex min-h-[32px] items-center gap-1 font-semibold text-[#1d4ed8] hover:underline"
          >
            {copy.officialPortalLabel}
            <ExternalLinkIcon className="h-3 w-3" />
          </a>
        ) : null}
      </div>

      <p className="text-sm leading-relaxed text-slate-800">{assessment.summary}</p>

      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
        <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 px-3 py-2 text-center">
          <p className="text-lg font-bold text-emerald-900">{passedCount}</p>
          <p className="text-[11px] font-medium text-emerald-800">{copy.ruleSummaryPassed}</p>
        </div>
        <div className="rounded-lg border border-rose-200 bg-rose-50/70 px-3 py-2 text-center">
          <p className="text-lg font-bold text-rose-900">{failedCount}</p>
          <p className="text-[11px] font-medium text-rose-800">{copy.ruleSummaryFailed}</p>
        </div>
        <div className="rounded-lg border border-sky-200 bg-sky-50/70 px-3 py-2 text-center">
          <p className="text-lg font-bold text-sky-900">{missingCount}</p>
          <p className="text-[11px] font-medium text-sky-800">{copy.ruleSummaryMissing}</p>
        </div>
        <div className="rounded-lg border border-amber-200 bg-amber-50/70 px-3 py-2 text-center">
          <p className="text-lg font-bold text-amber-950">{reviewCount}</p>
          <p className="text-[11px] font-medium text-amber-900">{copy.ruleSummaryReview}</p>
        </div>
      </div>

      <EligibilityResultActions assessment={assessment} lang={lang} />

      <TeluguSpeechControls assessment={assessment} lang={lang} />

      {benefitText.text ? (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 p-4 text-sm text-emerald-950">
          <p className="font-semibold">{copy.schemeBenefitsTitle}</p>
          <p className="mt-1 text-xs leading-relaxed text-emerald-900">{benefitText.text}</p>
        </div>
      ) : null}

      {processText.text ? (
        <div className="rounded-lg border border-blue-200 bg-blue-50/60 p-4 text-sm text-[#0f2744]">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="font-semibold">{copy.applicationProcessTitle}</p>
            {applyHref ? (
              <a
                href={applyHref}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex min-h-[32px] items-center gap-1 rounded-md bg-[#1d4ed8] px-3 py-1 text-xs font-semibold text-white hover:bg-blue-800"
              >
                {copy.applyOfficialPortalBtn}
                <ExternalLinkIcon className="h-3 w-3" />
              </a>
            ) : null}
          </div>
          <p className="mt-1.5 text-xs leading-relaxed text-slate-700">{processText.text}</p>
        </div>
      ) : null}

      {alternatives.length > 0 ? (
        <div className="rounded-lg border border-indigo-200 bg-indigo-50/60 p-4">
          <h4 className="text-sm font-bold text-[#0f2744]">{copy.alternativesTitle}</h4>
          <p className="mt-0.5 text-xs text-slate-600">{copy.alternativesSubtitle}</p>
          <div className="mt-3 grid gap-2.5 sm:grid-cols-2">
            {alternatives.map((alt) => (
              <article key={alt.slug} className="rounded-lg border border-indigo-100 bg-white p-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-1.5">
                  <Link
                    href={withLang(alt.checker_path, lang)}
                    className="font-bold text-[#0f2744] hover:text-[#1d4ed8] hover:underline"
                  >
                    {pickLocalized(alt.name, lang).text}
                  </Link>
                  <VerificationBadge status={alt.verification_status} lang={lang} />
                </div>
                <p className="mt-1 text-slate-600">{alt.reason}</p>
                <div className="mt-2 flex items-center justify-between gap-2">
                  <OutcomeBadge outcome={alt.outcome} lang={lang} />
                  <Link
                    href={withLang(alt.checker_path, lang)}
                    className="font-semibold text-[#1d4ed8] hover:underline"
                  >
                    {copy.checkEligibility} →
                  </Link>
                </div>
              </article>
            ))}
          </div>
        </div>
      ) : null}

      {assessment.missing_fields.length > 0 ? (
        <div className="rounded-lg border border-sky-200 bg-sky-50 p-4 text-sm text-sky-950">
          <p className="font-semibold">{copy.missingInfoTitle}</p>
          <ul className="mt-1.5 list-inside list-disc text-xs">
            {assessment.missing_fields.map((field) => (
              <li key={field}>
                <code>{field}</code>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {assessment.conflicts.length > 0 ? (
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">
          <div className="flex items-center gap-2 font-semibold">
            <AlertTriangleIcon className="h-4 w-4 shrink-0" />
            {copy.conflictsTitle} ({assessment.conflicts.length})
          </div>
          <ul className="mt-2 space-y-2 text-xs">
            {assessment.conflicts.map((conflict, idx) => (
              <li key={`${conflict.fields.join("-")}-${idx}`}>
                <p className="font-medium">{conflict.reason}</p>
                <p className="mt-0.5 text-amber-900">
                  {conflict.fields.join(", ")} ·{" "}
                  {Object.entries(conflict.values)
                    .map(([k, v]) => `${k}=${v}`)
                    .join(", ")}
                </p>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <div>
        <h4 className="text-sm font-semibold text-[#0f2744]">
          {copy.ruleEvaluationTitle} ({assessment.rule_results.length})
        </h4>
        <ul className="mt-3 space-y-3">
          {assessment.rule_results.map((rule) => (
            <li
              key={rule.rule_key}
              className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5 text-sm"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <RuleEvalStatusBadge status={rule.status} lang={lang} />
                  <ReviewStatusBadge status={rule.review_status} lang={lang} />
                </div>
                <span className="text-xs text-slate-500">
                  {rule.is_exclusion ? copy.exclusionLabel : copy.requirementLabel} ·{" "}
                  {rule.is_mandatory ? copy.mandatoryLabel : copy.optionalLabel}
                </span>
              </div>

              <p className="mt-2 text-sm text-slate-800">{rule.explanation}</p>

              {rule.source_excerpt ? (
                <p className="mt-1.5 border-l-2 border-slate-300 pl-2.5 text-xs italic text-slate-600">
                  {rule.source_excerpt}
                </p>
              ) : null}

              <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
                <span>{rule.source.authority}</span>
                <a
                  href={rule.source.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 font-medium text-[#1d4ed8] hover:underline"
                >
                  {rule.source.title}
                  <ExternalLinkIcon className="h-3 w-3" />
                </a>
              </div>
            </li>
          ))}
        </ul>
      </div>

      {documents.length > 0 ? (
        <div>
          <h4 className="text-sm font-semibold text-[#0f2744]">
            {copy.requiredDocumentsTitle} ({documents.length})
          </h4>
          <ul className="mt-3 space-y-2.5">
            {documents.map((doc) => {
              const docName = pickLocalized(doc.name, lang);
              const docDesc = pickLocalized(doc.description, lang);
              return (
                <li
                  key={doc.document_key}
                  className="rounded-lg border border-slate-200 bg-slate-50/70 p-3 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-[#0f2744]">{docName.text}</span>
                    <div className="flex items-center gap-2">
                      <ReviewStatusBadge status={doc.review_status} lang={lang} />
                      <span className="text-slate-500">
                        {doc.is_mandatory ? copy.mandatoryLabel : copy.optionalLabel}
                      </span>
                    </div>
                  </div>
                  {docDesc.text ? <p className="mt-1 text-slate-600">{docDesc.text}</p> : null}
                </li>
              );
            })}
          </ul>
        </div>
      ) : null}

      {assessment.sources.length > 0 ? (
        <div>
          <h4 className="text-sm font-semibold text-[#0f2744]">
            {copy.officialSourcesTitle} ({assessment.sources.length})
          </h4>
          <ul className="mt-2.5 space-y-2 text-xs">
            {assessment.sources.map((src) => (
              <li
                key={src.source_key}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50/50 px-3 py-2"
              >
                <div>
                  <span className="font-medium text-slate-800">{src.title}</span>
                  <span className="ml-2 text-slate-500">({src.authority})</span>
                </div>
                <a
                  href={src.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex min-h-[32px] items-center gap-1 font-semibold text-[#1d4ed8] hover:underline"
                >
                  {copy.officialPortalLabel}
                  <ExternalLinkIcon className="h-3 w-3" />
                </a>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-xs leading-relaxed text-slate-600">
        <div className="flex items-start gap-2">
          <ShieldCheckIcon className="mt-0.5 h-4 w-4 shrink-0 text-[#0f2744]" />
          <div>
            <p className="font-semibold text-slate-800">{copy.officialDisclaimerTitle}</p>
            <p className="mt-1">{assessment.disclaimer}</p>
          </div>
        </div>
      </div>
    </section>
  );
}
