"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import { useLanguage } from "@/components/i18n/LanguageProvider";
import { VerificationBadge } from "@/components/ui/Badges";
import { SparklesIcon } from "@/components/ui/Icons";
import { StateBanner } from "@/components/ui/StateBanner";
import { pickLocalized, toVerifyApiLanguage, UI_COPY, withLang } from "@/lib/i18n";
import type { ApiEnvelope, SchemeRecommendResponse } from "@/types/api";

const OCCUPATIONS = [
  { value: "", label: "Any / Prefer not to say" },
  { value: "farmer", label: "Farmer" },
  { value: "student", label: "Student" },
  { value: "worker", label: "Rural Worker" },
  { value: "street_vendor", label: "Street Vendor" },
  { value: "artisan", label: "Traditional Artisan" },
  { value: "entrepreneur", label: "Small Entrepreneur" },
  { value: "senior_citizen", label: "Senior Citizen" },
  { value: "homemaker", label: "Homemaker" },
] as const;

const OUTCOME_BADGE: Record<string, string> = {
  ELIGIBLE: "border-emerald-300 bg-emerald-50 text-emerald-900",
  POTENTIALLY_ELIGIBLE: "border-sky-300 bg-sky-50 text-sky-900",
  INSUFFICIENT_INFORMATION: "border-amber-300 bg-amber-50 text-amber-950",
  MANUAL_REVIEW: "border-slate-300 bg-slate-100 text-slate-900",
};

export function PersonalizedDiscovery() {
  const { lang } = useLanguage();
  const copy = UI_COPY[lang];

  const [open, setOpen] = useState(false);
  const [age, setAge] = useState("");
  const [stateCode, setStateCode] = useState("");
  const [occupation, setOccupation] = useState("");
  const [gender, setGender] = useState("");
  const [income, setIncome] = useState("");
  const [hasGirlChild, setHasGirlChild] = useState(false);
  const [hasBplCard, setHasBplCard] = useState(false);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [result, setResult] = useState<SchemeRecommendResponse | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setLoading(true);
    setErrorMsg(null);
    setResult(null);

    const payload: Record<string, unknown> = {
      language: toVerifyApiLanguage(lang),
    };
    if (age.trim() !== "") {
      const parsedAge = Number.parseInt(age, 10);
      if (!Number.isNaN(parsedAge)) payload.age = parsedAge;
    }
    if (stateCode.trim() !== "") payload.state_code = stateCode.trim().toUpperCase();
    if (occupation !== "") payload.occupation = occupation;
    if (gender !== "") payload.gender = gender;
    if (income.trim() !== "") {
      const parsedIncome = Number.parseInt(income, 10);
      if (!Number.isNaN(parsedIncome)) payload.annual_income_inr = parsedIncome;
    }
    if (hasGirlChild) payload.has_girl_child = true;
    if (hasBplCard) payload.has_bpl_or_rice_card = true;

    try {
      const res = await fetch("/api/schemes/recommend", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        cache: "no-store",
      });
      const body = (await res.json()) as Partial<ApiEnvelope<SchemeRecommendResponse>>;
      if (!res.ok || body.success !== true || !body.data) {
        setErrorMsg(
          body.success === false && body.error?.message
            ? body.error.message
            : "Could not compute scheme recommendations.",
        );
      } else {
        setResult(body.data);
      }
    } catch {
      setErrorMsg("Unable to reach the recommendation service.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="rounded-2xl border border-blue-200/80 bg-gradient-to-br from-blue-50/70 via-white to-slate-50 p-5 shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <h2 className="flex items-center gap-2 text-base font-bold text-[#0f2744] sm:text-lg">
            <SparklesIcon className="h-5 w-5 text-[#1d4ed8]" />
            {copy.recTitle}
          </h2>
          <p className="mt-1 text-xs leading-relaxed text-slate-600 sm:text-sm">
            {copy.recSubtitle}
          </p>
        </div>
        <button
          type="button"
          onClick={() => setOpen((prev) => !prev)}
          className="inline-flex min-h-[38px] shrink-0 items-center rounded-lg border border-[#0f2744]/20 bg-white px-3.5 text-xs font-semibold text-[#0f2744] hover:bg-blue-50 sm:text-sm"
        >
          {open ? "Hide Profile Form" : copy.recFindBtn}
        </button>
      </div>

      {open ? (
        <form onSubmit={handleSubmit} className="mt-4 space-y-4 border-t border-blue-100 pt-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <label className="block text-xs font-medium text-slate-700">
              Age (optional)
              <input
                type="number"
                min={0}
                max={120}
                value={age}
                onChange={(e) => setAge(e.target.value)}
                placeholder="e.g. 32"
                className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              />
            </label>
            <label className="block text-xs font-medium text-slate-700">
              State Code (optional)
              <select
                value={stateCode}
                onChange={(e) => setStateCode(e.target.value)}
                className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              >
                <option value="">All India / Central</option>
                <option value="AP">Andhra Pradesh (AP)</option>
                <option value="TS">Telangana (TS)</option>
                <option value="TN">Tamil Nadu (TN)</option>
                <option value="KA">Karnataka (KA)</option>
                <option value="UP">Uttar Pradesh (UP)</option>
                <option value="MH">Maharashtra (MH)</option>
              </select>
            </label>
            <label className="block text-xs font-medium text-slate-700">
              Occupation (optional)
              <select
                value={occupation}
                onChange={(e) => setOccupation(e.target.value)}
                className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              >
                {OCCUPATIONS.map((occ) => (
                  <option key={occ.value} value={occ.value}>
                    {occ.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="block text-xs font-medium text-slate-700">
              Gender (optional)
              <select
                value={gender}
                onChange={(e) => setGender(e.target.value)}
                className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              >
                <option value="">Prefer not to say</option>
                <option value="female">Female</option>
                <option value="male">Male</option>
                <option value="other">Other</option>
              </select>
            </label>
          </div>

          <div className="flex flex-wrap items-end gap-4">
            <label className="block min-w-[200px] text-xs font-medium text-slate-700">
              Annual Family Income (INR, optional)
              <input
                type="number"
                min={0}
                max={100000000}
                value={income}
                onChange={(e) => setIncome(e.target.value)}
                placeholder="e.g. 120000"
                className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              />
            </label>
            <label className="inline-flex min-h-[40px] items-center gap-2 text-xs font-medium text-slate-700">
              <input
                type="checkbox"
                checked={hasGirlChild}
                onChange={(e) => setHasGirlChild(e.target.checked)}
                className="h-4 w-4 rounded border-slate-300"
              />
              Girl child in family
            </label>
            <label className="inline-flex min-h-[40px] items-center gap-2 text-xs font-medium text-slate-700">
              <input
                type="checkbox"
                checked={hasBplCard}
                onChange={(e) => setHasBplCard(e.target.checked)}
                className="h-4 w-4 rounded border-slate-300"
              />
              Holds BPL / Rice Card
            </label>
            <button
              type="submit"
              disabled={loading}
              className="inline-flex min-h-[40px] items-center rounded-lg bg-[#0f2744] px-4 text-sm font-semibold text-white transition-colors hover:bg-[#1d4ed8] disabled:opacity-60"
            >
              {loading ? copy.evaluatingBtn : copy.recFindBtn}
            </button>
          </div>

          {errorMsg ? (
            <StateBanner tone="error" title="Recommendation Error" description={errorMsg} />
          ) : null}

          {result ? (
            <div className="space-y-3 pt-2">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
                <span>
                  Evaluated <strong>{result.total_evaluated}</strong> schemes ·{" "}
                  <strong>{result.recommended_count}</strong> relevant ·{" "}
                  <strong>{result.excluded_count}</strong> excluded
                </span>
                <span className="text-[11px]">{result.disclaimer}</span>
              </div>
              <div className="grid gap-3 md:grid-cols-2">
                {result.recommendations.slice(0, 8).map((rec) => {
                  const nameText = pickLocalized(rec.name, lang).text;
                  const benefitText = rec.benefit_summary
                    ? pickLocalized(rec.benefit_summary, lang).text
                    : null;
                  return (
                    <article
                      key={rec.slug}
                      className="flex min-w-0 flex-col rounded-xl border border-slate-200 bg-white p-4 shadow-xs"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="min-w-0">
                          <h3 className="text-sm font-bold text-[#0f2744]">{nameText}</h3>
                          <p className="mt-0.5 text-[11px] text-slate-500">
                            {rec.government_level}
                            {rec.state_code ? ` (${rec.state_code})` : ""} · Freshness:{" "}
                            <span className="font-semibold">{rec.source_freshness}</span>
                          </p>
                        </div>
                        <VerificationBadge status={rec.verification_status} />
                      </div>
                      <div className="mt-2 flex flex-wrap items-center gap-2">
                        <span
                          className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${OUTCOME_BADGE[rec.outcome] || "border-slate-300 bg-slate-100 text-slate-800"}`}
                        >
                          {rec.outcome}
                        </span>
                        <span className="text-[11px] text-slate-500">
                          {rec.required_documents_count} docs
                        </span>
                      </div>
                      {benefitText ? (
                        <p className="mt-2 line-clamp-2 text-xs text-slate-700">{benefitText}</p>
                      ) : null}
                      {rec.reasons.length > 0 ? (
                        <ul className="mt-2 list-disc space-y-0.5 pl-4 text-[11px] text-slate-600">
                          {rec.reasons.slice(0, 2).map((reason) => (
                            <li key={reason}>{reason}</li>
                          ))}
                        </ul>
                      ) : null}
                      <div className="mt-3 pt-2 border-t border-slate-100 flex items-center justify-between gap-2">
                        <span className="text-[10px] text-slate-400">
                          Score: {rec.relevance_score}
                        </span>
                        <Link
                          href={withLang(rec.checker_path, lang)}
                          className="text-xs font-semibold text-[#1d4ed8] hover:underline"
                        >
                          {copy.checkEligibility} →
                        </Link>
                      </div>
                    </article>
                  );
                })}
              </div>
            </div>
          ) : null}
        </form>
      ) : null}
    </section>
  );
}
