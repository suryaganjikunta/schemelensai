"use client";

import { useMemo, useState, type FormEvent } from "react";

import { EligibilityResult } from "@/components/eligibility/EligibilityResult";
import { StateBanner } from "@/components/ui/StateBanner";
import { deriveEligibilityFormSpec, type DerivedFieldSpec } from "@/lib/formSchema";
import { pickLocalized } from "@/lib/i18n";
import type {
  ApiEnvelope,
  EligibilityAssessment,
  EligibilityCheckRequest,
  EligibilityRule,
  Language,
} from "@/types/api";

export function EligibilityChecker({
  schemeSlug,
  rules,
  lang,
}: {
  schemeSlug: string;
  rules: EligibilityRule[];
  lang: Language;
}) {
  const formSpec = useMemo(() => deriveEligibilityFormSpec(rules), [rules]);

  const [values, setValues] = useState<Record<string, string>>({});
  const [declaredExemptions, setDeclaredExemptions] = useState<Record<string, boolean>>({});
  const [wizardMode, setWizardMode] = useState<boolean>(() => formSpec.fields.length >= 2);
  const [stepIndex, setStepIndex] = useState<number>(0);
  const [submitting, setSubmitting] = useState(false);
  const [errorState, setErrorState] = useState<{ title: string; description: string } | null>(null);
  const [assessment, setAssessment] = useState<EligibilityAssessment | null>(null);

  const totalFields = formSpec.fields.length;
  const clampedStep = totalFields > 0 ? Math.min(stepIndex, totalFields - 1) : 0;
  const answeredCount = formSpec.fields.filter((f) => {
    const val = values[f.fieldName];
    return val !== undefined && val !== "" && val !== "unset";
  }).length;
  const isGuidedView = wizardMode && totalFields >= 2;
  const visibleFields = isGuidedView ? [formSpec.fields[clampedStep]] : formSpec.fields;

  function updateField(fieldName: string, nextValue: string) {
    setValues((prev) => ({ ...prev, [fieldName]: nextValue }));
  }

  function handleSkipCurrentStep() {
    if (!isGuidedView) return;
    const field = formSpec.fields[clampedStep];
    setValues((prev) => ({ ...prev, [field.fieldName]: "" }));
    if (clampedStep < totalFields - 1) {
      setStepIndex(clampedStep + 1);
    }
  }

  function toggleDeclaredExemption(label: string, checked: boolean) {
    setDeclaredExemptions((prev) => ({ ...prev, [label]: checked }));
  }

  function buildRequestPayload(): EligibilityCheckRequest | { validationError: string } {
    const fields: Record<string, unknown> = {};

    for (const field of formSpec.fields) {
      if (field.kind === "manual") continue;
      const raw = values[field.fieldName];
      if (raw === undefined || raw === "" || raw === "unset") continue;

      if (field.kind === "boolean") {
        if (raw === "true") fields[field.fieldName] = true;
        if (raw === "false") fields[field.fieldName] = false;
      } else if (field.kind === "number") {
        const parsed = Number(raw);
        if (!Number.isFinite(parsed)) {
          return { validationError: `Please enter a valid number for "${field.label}".` };
        }
        fields[field.fieldName] = parsed;
      } else if (field.kind === "select") {
        if (raw === "__none_listed__") {
          fields[field.fieldName] = false;
        } else {
          fields[field.fieldName] = raw;
        }
      } else {
        const trimmed = raw.trim();
        if (trimmed) fields[field.fieldName] = trimmed;
      }
    }

    const exemptions = Object.entries(declaredExemptions)
      .filter(([, declared]) => declared)
      .map(([label]) => label);

    return {
      fields,
      document_fields: {},
      exemptions,
      verified_exemptions: [],
      language: lang,
    };
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setErrorState(null);
    setAssessment(null);

    const built = buildRequestPayload();
    if ("validationError" in built) {
      setErrorState({ title: "Invalid input", description: built.validationError });
      return;
    }

    setSubmitting(true);
    try {
      const res = await fetch(`/api/schemes/${encodeURIComponent(schemeSlug)}/eligibility`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(built),
        cache: "no-store",
      });

      const body = (await res.json()) as Partial<ApiEnvelope<EligibilityAssessment>>;

      if (res.ok && body.success === true && body.data) {
        setAssessment(body.data);
        return;
      }

      if (body.success === false && body.error) {
        const detailMsg = body.error.details?.map((d) => d.msg).join(" ") ?? "";
        setErrorState({
          title:
            res.status === 422
              ? "Please check your answers"
              : res.status === 503
                ? "Service temporarily unavailable"
                : "Unable to complete eligibility check",
          description: detailMsg ? `${body.error.message} ${detailMsg}` : body.error.message,
        });
        return;
      }

      setErrorState({
        title: "Unexpected API response",
        description: `The eligibility service returned HTTP ${res.status}.`,
      });
    } catch {
      setErrorState({
        title: "Network error",
        description: "Unable to submit your eligibility check. Please verify connectivity and retry.",
      });
    } finally {
      setSubmitting(false);
    }
  }

  function handleReset() {
    setValues({});
    setDeclaredExemptions({});
    setStepIndex(0);
    setErrorState(null);
    setAssessment(null);
  }

  function renderFieldControl(field: DerivedFieldSpec) {
    const current = values[field.fieldName] ?? "";
    const descriptionText = pickLocalized(field.description, lang).text;

    if (field.kind === "boolean") {
      const choice = current || "unset";
      const radioOptions: Array<{ value: string; label: string }> = [
        { value: "unset", label: "Not provided" },
        { value: "true", label: "Yes" },
        { value: "false", label: "No" },
      ];
      return (
        <fieldset key={field.fieldName} className="rounded-lg border border-slate-200 bg-slate-50/50 p-4">
          <legend className="px-1 text-sm font-semibold text-[#0f2744]">
            {field.label}
            {field.isMandatory ? " *" : ""}
          </legend>
          <p className="mt-1 text-xs text-slate-600">{descriptionText}</p>
          <div className="mt-3 flex flex-wrap gap-3">
            {radioOptions.map((opt) => (
              <label
                key={opt.value}
                className="inline-flex cursor-pointer items-center gap-2 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-800 hover:bg-slate-50"
              >
                <input
                  type="radio"
                  name={`field-${field.fieldName}`}
                  value={opt.value}
                  checked={choice === opt.value}
                  onChange={(e) => updateField(field.fieldName, e.target.value)}
                  className="accent-[#1d4ed8]"
                />
                {opt.label}
              </label>
            ))}
          </div>
        </fieldset>
      );
    }

    if (field.kind === "number") {
      const inputId = `field-${field.fieldName}`;
      return (
        <div key={field.fieldName} className="rounded-lg border border-slate-200 bg-slate-50/50 p-4">
          <label htmlFor={inputId} className="block text-sm font-semibold text-[#0f2744]">
            {field.label}
            {field.unitHint ? ` (${field.unitHint})` : ""}
            {field.isMandatory ? " *" : ""}
          </label>
          <p className="mt-1 text-xs text-slate-600">{descriptionText}</p>
          <input
            id={inputId}
            type="number"
            step="any"
            min={field.min}
            max={field.max}
            value={current}
            onChange={(e) => updateField(field.fieldName, e.target.value)}
            placeholder="Leave blank if not provided"
            className="mt-2.5 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 sm:max-w-xs"
          />
        </div>
      );
    }

    if (field.kind === "select" && field.options) {
      const selectId = `field-${field.fieldName}`;
      return (
        <div key={field.fieldName} className="rounded-lg border border-slate-200 bg-slate-50/50 p-4">
          <label htmlFor={selectId} className="block text-sm font-semibold text-[#0f2744]">
            {field.label}
            {field.isMandatory ? " *" : ""}
          </label>
          <p className="mt-1 text-xs text-slate-600">{descriptionText}</p>
          <select
            id={selectId}
            value={current}
            onChange={(e) => updateField(field.fieldName, e.target.value)}
            className="mt-2.5 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 sm:max-w-sm"
          >
            <option value="">Not provided</option>
            {field.allowNoneOption ? (
              <option value="__none_listed__">None of the listed options</option>
            ) : null}
            {field.options.map((opt) => (
              <option key={opt} value={opt}>
                {opt}
              </option>
            ))}
          </select>
        </div>
      );
    }

    if (field.kind === "text") {
      const inputId = `field-${field.fieldName}`;
      return (
        <div key={field.fieldName} className="rounded-lg border border-slate-200 bg-slate-50/50 p-4">
          <label htmlFor={inputId} className="block text-sm font-semibold text-[#0f2744]">
            {field.label}
            {field.isMandatory ? " *" : ""}
          </label>
          <p className="mt-1 text-xs text-slate-600">{descriptionText}</p>
          <input
            id={inputId}
            type="text"
            maxLength={200}
            value={current}
            onChange={(e) => updateField(field.fieldName, e.target.value)}
            placeholder="Leave blank if not provided"
            className="mt-2.5 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 sm:max-w-sm"
          />
        </div>
      );
    }

    return (
      <div
        key={field.fieldName}
        className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-xs text-amber-950"
      >
        <p className="font-semibold">{field.label}</p>
        <p className="mt-1">{field.manualReason ?? "Manual review required for this rule."}</p>
      </div>
    );
  }

  return (
    <div>
      <section
        aria-labelledby="checker-heading"
        className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs sm:p-6"
      >
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 id="checker-heading" className="text-xl font-bold text-[#0f2744]">
              {lang === "te"
                ? "అర్హత తనిఖీ సహాయకుడు (Deterministic Engine)"
                : "Check Eligibility (Deterministic Engine)"}
            </h2>
            <p className="mt-1.5 text-sm text-slate-600">
              {lang === "te"
                ? "క్రింది ప్రశ్నలు ధృవీకరించబడిన పథక నిబంధనల నుండి రూపొందించబడ్డాయి. తెలియని వివరాలను 'Not provided' గా వదిలివేయండి."
                : 'Questions below are generated directly from verified scheme rules. Leave any unknown field as "Not provided"—missing inputs are never assumed.'}
            </p>
          </div>

          {totalFields >= 2 ? (
            <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-1 text-xs font-medium">
              <button
                type="button"
                onClick={() => setWizardMode(true)}
                className={`rounded-md px-3 py-1.5 transition-colors ${
                  isGuidedView ? "bg-[#0f2744] text-white" : "text-slate-600 hover:text-[#0f2744]"
                }`}
              >
                {lang === "te" ? "దశల వారీగా" : "Step-by-step"}
              </button>
              <button
                type="button"
                onClick={() => setWizardMode(false)}
                className={`rounded-md px-3 py-1.5 transition-colors ${
                  !isGuidedView ? "bg-[#0f2744] text-white" : "text-slate-600 hover:text-[#0f2744]"
                }`}
              >
                {lang === "te" ? "అన్ని ప్రశ్నలు" : "All questions"}
              </button>
            </div>
          ) : null}
        </div>

        <p className="mt-3 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">
          {lang === "te"
            ? "గోప్యతా సూచన: ఆధార్, పాన్, బ్యాంక్ ఖాతా లేదా ఫోన్ నంబర్లు వంటి వ్యక్తిగత సున్నిత సమాచారాన్ని ఇక్కడ నమోదు చేయవద్దు."
            : "Privacy safeguard: Do not enter Aadhaar, PAN, bank account numbers, or phone numbers. Answers are not stored."}
        </p>

        {isGuidedView ? (
          <div className="mt-4 rounded-lg border border-slate-200 bg-slate-50/70 p-3.5">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-medium text-[#0f2744]">
              <span>
                {lang === "te"
                  ? `ప్రశ్న ${clampedStep + 1} / ${totalFields}`
                  : `Question ${clampedStep + 1} of ${totalFields}`}
              </span>
              <span className="text-slate-600">
                {answeredCount}/{totalFields} {lang === "te" ? "సమాధానాలు" : "answered"}
              </span>
            </div>
            <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-200">
              <div
                className="h-full rounded-full bg-[#1d4ed8] transition-all"
                style={{ width: `${Math.round(((clampedStep + 1) / totalFields) * 100)}%` }}
              />
            </div>
            <div className="mt-2.5 flex flex-wrap gap-1.5">
              {formSpec.fields.map((field, idx) => {
                const rawVal = values[field.fieldName];
                const isAnswered = rawVal !== undefined && rawVal !== "" && rawVal !== "unset";
                const isCurrent = idx === clampedStep;
                return (
                  <button
                    key={field.fieldName}
                    type="button"
                    onClick={() => setStepIndex(idx)}
                    aria-label={`Go to question ${idx + 1}: ${field.label}`}
                    className={`rounded px-2 py-0.5 text-xs font-medium transition-colors ${
                      isCurrent
                        ? "bg-[#0f2744] text-white"
                        : isAnswered
                          ? "border border-emerald-300 bg-emerald-50 text-emerald-900"
                          : "border border-slate-200 bg-white text-slate-600 hover:bg-slate-100"
                    }`}
                  >
                    {idx + 1}
                  </button>
                );
              })}
            </div>
          </div>
        ) : null}

        {formSpec.unverifiedCount > 0 ? (
          <div className="mt-4">
            <StateBanner
              tone="warning"
              title={`${formSpec.unverifiedCount} rule(s) are pending official review`}
              description="Rules marked NEEDS_REVIEW are intentionally omitted from input questions and will appear as UNVERIFIED_RULE in the assessment. This scheme cannot produce a definitive ELIGIBLE result until remaining rules are verified."
            />
          </div>
        ) : null}

        {formSpec.fields.length === 0 ? (
          <div className="mt-4">
            <StateBanner
              tone="info"
              title="No verified rules available for input"
              description="You can still run an assessment to view the scheme's manual-review status and cited sources."
            />
          </div>
        ) : null}

        <form onSubmit={handleSubmit} aria-busy={submitting} className="mt-5 space-y-4">
          {visibleFields.map(renderFieldControl)}

          {isGuidedView ? (
            <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
              <button
                type="button"
                onClick={() => setStepIndex((prev) => Math.max(0, prev - 1))}
                disabled={clampedStep === 0 || submitting}
                className="rounded-md border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {lang === "te" ? "వెనుకకు (Previous)" : "Previous"}
              </button>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={handleSkipCurrentStep}
                  disabled={submitting}
                  className="rounded-md border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-600 hover:bg-slate-50"
                >
                  {lang === "te" ? "దాటవేయి (Skip)" : "Skip (Not provided)"}
                </button>
                {clampedStep < totalFields - 1 ? (
                  <button
                    type="button"
                    onClick={() => setStepIndex((prev) => Math.min(totalFields - 1, prev + 1))}
                    disabled={submitting}
                    className="rounded-md bg-[#0f2744] px-4 py-2 text-xs font-semibold text-white hover:bg-[#1a3a5f]"
                  >
                    {lang === "te" ? "తదుపరి (Next)" : "Next Question"}
                  </button>
                ) : null}
              </div>
            </div>
          ) : null}

          {formSpec.exemptions.length > 0 ? (
            <details className="rounded-lg border border-slate-200 bg-slate-50/50 p-4">
              <summary className="cursor-pointer text-sm font-semibold text-[#0f2744]">
                Statutory Exemptions (Optional — Self-Declared Only)
              </summary>
              <p className="mt-1.5 text-xs text-slate-600">
                Selections here are self-declared only and route the assessment to Manual Review.
                Official documentary verification is required before an exemption can override a
                verified exclusion and is not available through self-service submission.
              </p>
              <div className="mt-3 space-y-2.5">
                {formSpec.exemptions.map((label) => {
                  const checked = declaredExemptions[label] === true;
                  return (
                    <label
                      key={label}
                      className="flex cursor-pointer items-center justify-between gap-3 rounded-md border border-slate-200 bg-white p-3 text-xs hover:bg-slate-50"
                    >
                      <span className="font-medium text-slate-800">
                        {label}{" "}
                        <span className="font-normal text-slate-500">
                          (self-declared — requires documentary verification)
                        </span>
                      </span>
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={(e) => toggleDeclaredExemption(label, e.target.checked)}
                        className="h-4 w-4 shrink-0 accent-[#1d4ed8]"
                      />
                    </label>
                  );
                })}
              </div>
            </details>
          ) : null}

          {errorState ? (
            <StateBanner
              tone="error"
              title={errorState.title}
              description={errorState.description}
            />
          ) : null}

          <div className="flex flex-wrap items-center gap-3 pt-2">
            <button
              type="submit"
              disabled={submitting}
              className="rounded-md bg-[#1d4ed8] px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {submitting ? "Evaluating..." : "Run Eligibility Check"}
            </button>
            <button
              type="button"
              onClick={handleReset}
              disabled={submitting}
              className="rounded-md border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              Reset
            </button>
          </div>
        </form>
      </section>

      {assessment ? <EligibilityResult assessment={assessment} lang={lang} /> : null}
    </div>
  );
}
