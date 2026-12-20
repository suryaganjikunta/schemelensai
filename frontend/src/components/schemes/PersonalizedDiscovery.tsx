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

const EDUCATION_LEVELS = [
  { value: "", label: "Skip / Not applicable" },
  { value: "school", label: "School (Classes 1–12)" },
  { value: "iti_polytechnic", label: "ITI / Polytechnic" },
  { value: "undergraduate", label: "Undergraduate (UG)" },
  { value: "postgraduate", label: "Postgraduate (PG)" },
  { value: "phd", label: "PhD / Research" },
  { value: "none", label: "None / Prefer not to say" },
] as const;

const CASTE_CATEGORIES = [
  { value: "", label: "Skip / Prefer not to say" },
  { value: "SC", label: "SC" },
  { value: "ST", label: "ST" },
  { value: "BC", label: "BC" },
  { value: "OBC", label: "OBC" },
  { value: "EBC", label: "EBC" },
  { value: "EWS", label: "EWS" },
  { value: "KAPU", label: "Kapu" },
  { value: "MINORITY", label: "Minority" },
  { value: "GENERAL", label: "General" },
] as const;

const HOUSING_TYPES = [
  { value: "", label: "Skip / Prefer not to say" },
  { value: "owned_pucca", label: "Owned house (suitable for solar/roof)" },
  { value: "kutcha_or_homeless", label: "Kutcha / Temporary housing" },
  { value: "rented", label: "Rented accommodation" },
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

  const steps = [
    { id: 1, title: copy.recStep1Title },
    { id: 2, title: copy.recStep2Title },
    { id: 3, title: copy.recStep3Title },
    { id: 4, title: copy.recStep4Title },
  ] as const;

  const [open, setOpen] = useState(false);
  const [step, setStep] = useState(1);

  const [age, setAge] = useState("");
  const [stateCode, setStateCode] = useState("");
  const [district, setDistrict] = useState("");
  const [gender, setGender] = useState("");

  const [occupation, setOccupation] = useState("");
  const [isStudent, setIsStudent] = useState("");
  const [educationLevel, setEducationLevel] = useState("");
  const [isFarmer, setIsFarmer] = useState("");
  const [hasGirlChild, setHasGirlChild] = useState(false);

  const [income, setIncome] = useState("");
  const [casteCategory, setCasteCategory] = useState("");
  const [hasDisability, setHasDisability] = useState("");
  const [housingType, setHousingType] = useState("");
  const [isRural, setIsRural] = useState("");
  const [hasBplCard, setHasBplCard] = useState(false);

  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [result, setResult] = useState<SchemeRecommendResponse | null>(null);

  function buildPayload(): Record<string, unknown> {
    const payload: Record<string, unknown> = {
      language: toVerifyApiLanguage(lang),
    };
    if (age.trim() !== "") {
      const parsedAge = Number.parseInt(age, 10);
      if (!Number.isNaN(parsedAge) && parsedAge >= 0 && parsedAge <= 120) payload.age = parsedAge;
    }
    if (stateCode.trim() !== "") payload.state_code = stateCode.trim().toUpperCase();
    if (district.trim().length >= 2) payload.district = district.trim();
    if (occupation !== "") payload.occupation = occupation;
    if (gender !== "") payload.gender = gender;
    if (isStudent === "true") payload.is_student = true;
    if (isStudent === "false") payload.is_student = false;
    if (educationLevel !== "") payload.education_level = educationLevel;
    if (isFarmer === "true") payload.is_farmer = true;
    if (isFarmer === "false") payload.is_farmer = false;
    if (income.trim() !== "") {
      const parsedIncome = Number.parseInt(income, 10);
      if (!Number.isNaN(parsedIncome) && parsedIncome >= 0) payload.annual_income_inr = parsedIncome;
    }
    if (casteCategory !== "") payload.caste_category = casteCategory;
    if (hasDisability === "true") payload.has_disability = true;
    if (hasDisability === "false") payload.has_disability = false;
    if (housingType !== "") payload.housing_type = housingType;
    if (isRural === "true") payload.is_rural = true;
    if (isRural === "false") payload.is_rural = false;
    if (hasGirlChild) payload.has_girl_child = true;
    if (hasBplCard) payload.has_bpl_or_rice_card = true;
    return payload;
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (step < 4) {
      setStep((prev) => Math.min(4, prev + 1));
      return;
    }
    setLoading(true);
    setErrorMsg(null);
    setResult(null);

    try {
      const res = await fetch("/api/schemes/recommend", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(buildPayload()),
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

  const summaryItems = [
    age ? { label: "Age", value: age, step: 1 } : null,
    stateCode ? { label: "State", value: stateCode, step: 1 } : null,
    district ? { label: "District", value: district, step: 1 } : null,
    gender ? { label: "Gender", value: gender, step: 1 } : null,
    occupation ? { label: "Occupation", value: occupation, step: 2 } : null,
    isStudent ? { label: "Student", value: isStudent === "true" ? "Yes" : "No", step: 2 } : null,
    educationLevel ? { label: "Education", value: educationLevel, step: 2 } : null,
    isFarmer ? { label: "Farmer", value: isFarmer === "true" ? "Yes" : "No", step: 2 } : null,
    hasGirlChild ? { label: "Girl child", value: "Yes", step: 2 } : null,
    income ? { label: "Annual Income (INR)", value: `₹${income}`, step: 3 } : null,
    casteCategory ? { label: "Category", value: casteCategory, step: 3 } : null,
    hasDisability ? { label: "Disability", value: hasDisability === "true" ? "Yes" : "No", step: 3 } : null,
    housingType ? { label: "Housing", value: housingType, step: 3 } : null,
    isRural ? { label: "Area", value: isRural === "true" ? "Rural" : "Urban", step: 3 } : null,
    hasBplCard ? { label: "BPL / Rice Card", value: "Yes", step: 3 } : null,
  ].filter((x): x is { label: string; value: string; step: number } => x !== null);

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
          className="inline-flex min-h-[40px] shrink-0 items-center rounded-lg border border-[#0f2744]/20 bg-white px-3.5 text-xs font-semibold text-[#0f2744] hover:bg-blue-50 sm:text-sm"
        >
          {open ? copy.recHideFormBtn : copy.recFindBtn}
        </button>
      </div>

      {open ? (
        <form onSubmit={handleSubmit} className="mt-4 space-y-4 border-t border-blue-100 pt-4">
          {/* Progress indicator */}
          <div className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-semibold text-[#0f2744]">
              <span>
                {copy.onboardingStepLabel} {step} / {steps.length}: {steps[step - 1].title}
              </span>
              <span className="text-slate-500">{copy.recOptionalHint}</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
              <div
                className="h-full rounded-full bg-[#1d4ed8] transition-all"
                style={{ width: `${(step / steps.length) * 100}%` }}
              />
            </div>
            <div className="flex flex-wrap gap-1.5">
              {steps.map((s) => (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => setStep(s.id)}
                  className={`min-h-[36px] rounded-md px-2.5 py-1 text-[11px] font-medium transition-colors ${
                    step === s.id
                      ? "bg-[#0f2744] text-white"
                      : "border border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
                  }`}
                >
                  {s.id}. {s.title}
                </button>
              ))}
            </div>
          </div>

          {step === 1 ? (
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
                State (optional)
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
                District (optional)
                <input
                  type="text"
                  maxLength={80}
                  value={district}
                  onChange={(e) => setDistrict(e.target.value)}
                  placeholder="e.g. Guntur"
                  className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                />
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
          ) : null}

          {step === 2 ? (
            <div className="space-y-3">
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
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
                  Currently a Student?
                  <select
                    value={isStudent}
                    onChange={(e) => setIsStudent(e.target.value)}
                    className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                  >
                    <option value="">Skip</option>
                    <option value="true">Yes</option>
                    <option value="false">No</option>
                  </select>
                </label>
                <label className="block text-xs font-medium text-slate-700">
                  Education Level
                  <select
                    value={educationLevel}
                    onChange={(e) => setEducationLevel(e.target.value)}
                    className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                  >
                    {EDUCATION_LEVELS.map((el) => (
                      <option key={el.value} value={el.value}>
                        {el.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="block text-xs font-medium text-slate-700">
                  Landholding Farmer?
                  <select
                    value={isFarmer}
                    onChange={(e) => setIsFarmer(e.target.value)}
                    className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                  >
                    <option value="">Skip</option>
                    <option value="true">Yes</option>
                    <option value="false">No</option>
                  </select>
                </label>
              </div>
              <label className="inline-flex min-h-[38px] items-center gap-2 text-xs font-medium text-slate-700">
                <input
                  type="checkbox"
                  checked={hasGirlChild}
                  onChange={(e) => setHasGirlChild(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-300"
                />
                Girl child in family (matches Sukanya Samriddhi Yojana screening)
              </label>
            </div>
          ) : null}

          {step === 3 ? (
            <div className="space-y-3">
              <p className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-[11px] text-slate-600">
                {copy.recPrivacyNote}
              </p>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <label className="block text-xs font-medium text-slate-700">
                  Annual Family Income (INR)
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
                <label className="block text-xs font-medium text-slate-700">
                  Caste / Social Category (optional)
                  <select
                    value={casteCategory}
                    onChange={(e) => setCasteCategory(e.target.value)}
                    className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                  >
                    {CASTE_CATEGORIES.map((c) => (
                      <option key={c.value} value={c.value}>
                        {c.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="block text-xs font-medium text-slate-700">
                  Disability Status (optional)
                  <select
                    value={hasDisability}
                    onChange={(e) => setHasDisability(e.target.value)}
                    className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                  >
                    <option value="">Skip / Prefer not to say</option>
                    <option value="true">Yes</option>
                    <option value="false">No</option>
                  </select>
                </label>
                <label className="block text-xs font-medium text-slate-700">
                  Housing Condition (optional)
                  <select
                    value={housingType}
                    onChange={(e) => setHousingType(e.target.value)}
                    className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                  >
                    {HOUSING_TYPES.map((h) => (
                      <option key={h.value} value={h.value}>
                        {h.label}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <div className="flex flex-wrap items-center gap-4">
                <label className="block min-w-[160px] text-xs font-medium text-slate-700">
                  Residence Area (optional)
                  <select
                    value={isRural}
                    onChange={(e) => setIsRural(e.target.value)}
                    className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                  >
                    <option value="">Skip</option>
                    <option value="true">Rural</option>
                    <option value="false">Urban</option>
                  </select>
                </label>
                <label className="mt-4 inline-flex min-h-[38px] items-center gap-2 text-xs font-medium text-slate-700">
                  <input
                    type="checkbox"
                    checked={hasBplCard}
                    onChange={(e) => setHasBplCard(e.target.checked)}
                    className="h-4 w-4 rounded border-slate-300"
                  />
                  Holds BPL / Rice Card
                </label>
              </div>
            </div>
          ) : null}

          {step === 4 ? (
            <div className="rounded-xl border border-slate-200 bg-white p-4 text-xs">
              <p className="font-semibold text-[#0f2744]">{copy.recReviewTitle}</p>
              {summaryItems.length === 0 ? (
                <p className="mt-1.5 text-slate-600">{copy.recReviewEmpty}</p>
              ) : (
                <ul className="mt-2.5 flex flex-wrap gap-2">
                  {summaryItems.map((item) => (
                    <li
                      key={item.label}
                      className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-3 py-1"
                    >
                      <span className="font-medium text-slate-600">{item.label}:</span>
                      <span className="font-semibold text-[#0f2744]">{item.value}</span>
                      <button
                        type="button"
                        onClick={() => setStep(item.step)}
                        className="ml-1 text-[10px] font-semibold text-[#1d4ed8] hover:underline"
                      >
                        {copy.recEditBtn}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          ) : null}

          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
            <button
              type="button"
              disabled={step === 1 || loading}
              onClick={() => setStep((prev) => Math.max(1, prev - 1))}
              className="min-h-[40px] rounded-md border border-slate-300 bg-white px-3.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              {copy.previousBtn}
            </button>
            <div className="flex flex-wrap items-center gap-2">
              {step < 4 ? (
                <button
                  type="button"
                  onClick={() => setStep((prev) => Math.min(4, prev + 1))}
                  className="min-h-[40px] rounded-md border border-slate-300 bg-white px-3.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
                >
                  {copy.recSkipStepBtn}
                </button>
              ) : null}
              <button
                type="submit"
                disabled={loading}
                className="inline-flex min-h-[40px] items-center rounded-lg bg-[#0f2744] px-4 text-sm font-semibold text-white transition-colors hover:bg-[#1d4ed8] disabled:opacity-60"
              >
                {loading
                  ? copy.evaluatingBtn
                  : step < 4
                    ? copy.nextQuestionBtn
                    : copy.recFindBtn}
              </button>
            </div>
          </div>

          {errorMsg ? (
            <StateBanner tone="error" title={copy.recErrorTitle} description={errorMsg} />
          ) : null}

          {result ? (
            <div className="space-y-3 pt-2">
              {result.profile_conflicts && result.profile_conflicts.length > 0 ? (
                <StateBanner
                  tone="warning"
                  title="Profile inconsistency detected"
                  description={result.profile_conflicts.join(" ")}
                />
              ) : null}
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
                        <VerificationBadge status={rec.verification_status} lang={lang} />
                      </div>
                      <div className="mt-2 flex flex-wrap items-center gap-2">
                        <span
                          className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${OUTCOME_BADGE[rec.outcome] || "border-slate-300 bg-slate-100 text-slate-800"}`}
                        >
                          {rec.outcome}
                        </span>
                        <span className="text-[11px] text-slate-500">
                          {rec.passed_rules_count ?? 0}✓ · {rec.failed_rules_count ?? 0}✗ ·{" "}
                          {rec.missing_rules_count ?? 0}? · {rec.required_documents_count} docs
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
                      <div className="mt-3 flex items-center justify-between gap-2 border-t border-slate-100 pt-2">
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
              {result.excluded_schemes && result.excluded_schemes.length > 0 ? (
                <details className="rounded-lg border border-slate-200 bg-white p-3 text-xs text-slate-600">
                  <summary className="cursor-pointer font-semibold text-slate-700">
                    {result.excluded_schemes.length} {copy.recExcludedSummary}
                  </summary>
                  <ul className="mt-2 list-disc space-y-1 pl-4">
                    {result.excluded_schemes.map((ex) => (
                      <li key={ex.slug}>
                        <strong>{pickLocalized(ex.name, lang).text}:</strong> {ex.reason}
                      </li>
                    ))}
                  </ul>
                </details>
              ) : null}
            </div>
          ) : null}
        </form>
      ) : null}
    </section>
  );
}
