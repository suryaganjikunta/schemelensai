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
  const [submitting, setSubmitting] = useState(false);
  const [errorState, setErrorState] = useState<{ title: string; description: string } | null>(null);
  const [assessment, setAssessment] = useState<EligibilityAssessment | null>(null);

  function updateField(fieldName: string, nextValue: string) {
    setValues((prev) => ({ ...prev, [fieldName]: nextValue }));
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
        <h2 id="checker-heading" className="text-xl font-bold text-[#0f2744]">
          Check Eligibility (Deterministic Engine)
        </h2>
        <p className="mt-1.5 text-sm text-slate-600">
          Questions below are generated directly from verified scheme rules. Leave any unknown field
          as &quot;Not provided&quot;—missing inputs are never assumed.
        </p>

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
          {formSpec.fields.map(renderFieldControl)}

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

      {assessment ? <EligibilityResult assessment={assessment} /> : null}
    </div>
  );
}
