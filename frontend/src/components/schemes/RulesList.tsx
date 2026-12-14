import { ReviewStatusBadge } from "@/components/ui/Badges";
import { pickLocalized } from "@/lib/i18n";
import type { EligibilityRule, Language } from "@/types/api";

export function RulesList({
  rules,
  lang,
}: {
  rules: EligibilityRule[];
  lang: Language;
}) {
  const verified = rules.filter((r) => r.review_status === "VERIFIED");
  const unverified = rules.filter((r) => r.review_status !== "VERIFIED");

  function renderRule(rule: EligibilityRule) {
    const desc = pickLocalized(rule.description, lang);
    return (
      <li key={rule.rule_key} className="rounded-lg border border-slate-200 bg-slate-50/60 p-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1.5 text-xs font-medium">
            <span
              className={`rounded px-2 py-0.5 ${
                rule.is_exclusion
                  ? "bg-rose-100 text-rose-900"
                  : "bg-slate-200 text-slate-800"
              }`}
            >
              {rule.is_exclusion ? "Exclusion" : "Requirement"}
            </span>
            <span className="rounded bg-white px-2 py-0.5 text-slate-600 ring-1 ring-slate-200">
              {rule.is_mandatory ? "Mandatory" : "Optional"}
            </span>
          </div>
          <ReviewStatusBadge status={rule.review_status} />
        </div>

        <p className="mt-2 text-sm text-slate-800">{desc.text}</p>
        {rule.source_excerpt ? (
          <p className="mt-1.5 border-l-2 border-slate-300 pl-2.5 text-xs italic text-slate-600">
            {rule.source_excerpt}
          </p>
        ) : null}
        <p className="mt-1.5 text-xs text-slate-500">
          Field: <code className="rounded bg-slate-100 px-1 py-0.5">{rule.field_name}</code> · Source
          key: {rule.source_key}
        </p>
      </li>
    );
  }

  return (
    <section
      aria-labelledby="rules-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
    >
      <h2 id="rules-heading" className="text-base font-semibold text-[#0f2744]">
        Eligibility Criteria ({rules.length})
      </h2>

      {verified.length > 0 ? (
        <div className="mt-4">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-emerald-800">
            Verified Rules ({verified.length})
          </h3>
          <ul className="mt-2 space-y-2.5">{verified.map(renderRule)}</ul>
        </div>
      ) : null}

      {unverified.length > 0 ? (
        <div className="mt-5">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-amber-900">
            Pending Official Confirmation ({unverified.length})
          </h3>
          <p className="mt-1 text-xs text-slate-600">
            These rules are marked NEEDS_REVIEW or OUTDATED and are never used to make definitive
            eligibility decisions.
          </p>
          <ul className="mt-2 space-y-2.5">{unverified.map(renderRule)}</ul>
        </div>
      ) : null}
    </section>
  );
}
