import { TeluguSpeechControls } from "@/components/eligibility/TeluguSpeechControls";
import {
  OutcomeBadge,
  ReviewStatusBadge,
  RuleEvalStatusBadge,
  VerificationBadge,
} from "@/components/ui/Badges";
import { AlertTriangleIcon, ExternalLinkIcon, ShieldCheckIcon } from "@/components/ui/Icons";
import { pickLocalized } from "@/lib/i18n";
import type { EligibilityAssessment, Language } from "@/types/api";

export function EligibilityResult({
  assessment,
  lang = "en",
}: {
  assessment: EligibilityAssessment;
  lang?: Language;
}) {
  const benefitText = pickLocalized(assessment.benefit_summary, lang);
  const documents = assessment.required_documents ?? [];

  return (
    <section
      aria-live="polite"
      aria-labelledby="assessment-heading"
      className="mt-6 space-y-5 rounded-xl border border-slate-200 bg-white p-5 shadow-xs sm:p-6"
    >
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Deterministic Eligibility Assessment
          </p>
          <h3 id="assessment-heading" className="mt-1 text-lg font-bold text-[#0f2744]">
            {assessment.scheme_name}
          </h3>
        </div>
        <div className="flex flex-col items-start gap-2 sm:items-end">
          <OutcomeBadge outcome={assessment.outcome} />
          <span
            className={`text-xs font-medium ${
              assessment.is_definitive ? "text-slate-700" : "text-amber-800"
            }`}
          >
            {assessment.is_definitive
              ? "Definitive deterministic decision"
              : "Non-definitive outcome (review or more information required)"}
          </span>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600">
        <VerificationBadge status={assessment.scheme_verification_status} />
        <span>
          {assessment.verified_rules_count} verified rule
          {assessment.verified_rules_count === 1 ? "" : "s"} evaluated ·{" "}
          {assessment.unverified_rules_count} unverified rule
          {assessment.unverified_rules_count === 1 ? "" : "s"}
        </span>
        {assessment.last_verified_at ? (
          <span>Last verified: {assessment.last_verified_at.slice(0, 10)}</span>
        ) : null}
        {assessment.official_url ? (
          <a
            href={assessment.official_url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 font-semibold text-[#1d4ed8] hover:underline"
          >
            Official Scheme Portal
            <ExternalLinkIcon className="h-3 w-3" />
          </a>
        ) : null}
      </div>

      <p className="text-sm leading-relaxed text-slate-800">{assessment.summary}</p>

      <TeluguSpeechControls assessment={assessment} lang={lang} />

      {benefitText.text ? (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 p-4 text-sm text-emerald-950">
          <p className="font-semibold">
            {lang === "te" ? "పథకం ప్రయోజనాలు (Verified Benefits)" : "Scheme Benefits"}
          </p>
          <p className="mt-1 text-xs leading-relaxed text-emerald-900">{benefitText.text}</p>
        </div>
      ) : null}

      {assessment.missing_fields.length > 0 ? (
        <div className="rounded-lg border border-sky-200 bg-sky-50 p-4 text-sm text-sky-950">
          <p className="font-semibold">Missing Required Information</p>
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
            Conflicting Information Detected ({assessment.conflicts.length})
          </div>
          <ul className="mt-2 space-y-2 text-xs">
            {assessment.conflicts.map((conflict, idx) => (
              <li key={`${conflict.fields.join("-")}-${idx}`}>
                <p className="font-medium">{conflict.reason}</p>
                <p className="mt-0.5 text-amber-900">
                  Fields: {conflict.fields.join(", ")} · Values:{" "}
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
          Rule-by-Rule Evaluation ({assessment.rule_results.length})
        </h4>
        <ul className="mt-3 space-y-3">
          {assessment.rule_results.map((rule) => (
            <li
              key={rule.rule_key}
              className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5 text-sm"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <RuleEvalStatusBadge status={rule.status} />
                  <ReviewStatusBadge status={rule.review_status} />
                </div>
                <span className="text-xs text-slate-500">
                  {rule.is_exclusion ? "Exclusion" : "Inclusion"} ·{" "}
                  {rule.is_mandatory ? "Mandatory" : "Optional"}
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
            {lang === "te"
              ? `అవసరమైన పత్రాలు (${documents.length})`
              : `Required Documents (${documents.length})`}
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
                      <ReviewStatusBadge status={doc.review_status} />
                      <span className="text-slate-500">
                        {doc.is_mandatory ? "Mandatory" : "Optional"}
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
            Official Government Sources ({assessment.sources.length})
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
                  className="inline-flex items-center gap-1 font-semibold text-[#1d4ed8] hover:underline"
                >
                  Open Source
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
            <p className="font-semibold text-slate-800">Official Verification Disclaimer</p>
            <p className="mt-1">{assessment.disclaimer}</p>
          </div>
        </div>
      </div>
    </section>
  );
}
