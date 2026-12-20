"use client";

import Link from "next/link";
import { useState } from "react";

import { UI_COPY, withLang } from "@/lib/i18n";
import type { ApiEnvelope, EligibilityAssessment, Language } from "@/types/api";

function buildDownloadSummaryText(assessment: EligibilityAssessment): string {
  const passed = assessment.rule_results.filter((r) => r.status === "PASSED");
  const failed = assessment.rule_results.filter((r) => r.status === "FAILED");
  const missing = assessment.rule_results.filter((r) => r.status === "MISSING_DATA");
  const review = assessment.rule_results.filter(
    (r) => r.status === "UNVERIFIED_RULE" || r.status === "MANUAL_REVIEW" || r.status === "CONFLICTING_DATA",
  );

  const lines: string[] = [
    "SchemeProof AI — Deterministic Eligibility Summary",
    "==================================================",
    `Scheme: ${assessment.scheme_name} (${assessment.scheme_slug})`,
    `Outcome: ${assessment.outcome}`,
    `Definitive: ${assessment.is_definitive ? "Yes" : "No"}`,
    `Scheme Verification Status: ${assessment.scheme_verification_status}`,
    `Last Verified: ${assessment.last_verified_at ? assessment.last_verified_at.slice(0, 10) : "Unknown"}`,
    `Official URL: ${assessment.official_url ?? "Not listed"}`,
    "",
    "Summary:",
    assessment.summary,
    "",
    `Rule Breakdown: Passed=${passed.length}, Failed=${failed.length}, Missing=${missing.length}, Review=${review.length}`,
    "",
  ];

  if (passed.length > 0) {
    lines.push("Passed Rules:");
    for (const r of passed) lines.push(`  - [PASSED] ${r.explanation}`);
    lines.push("");
  }
  if (failed.length > 0) {
    lines.push("Failed Rules:");
    for (const r of failed) lines.push(`  - [FAILED] ${r.explanation}`);
    lines.push("");
  }
  if (assessment.missing_fields.length > 0) {
    lines.push(`Missing Required Fields: ${assessment.missing_fields.join(", ")}`);
    lines.push("");
  }
  if (assessment.required_documents && assessment.required_documents.length > 0) {
    lines.push("Required Documents:");
    for (const d of assessment.required_documents) lines.push(`  - ${d.name.en}`);
    lines.push("");
  }
  if (assessment.application_process?.en) {
    lines.push("Official Application Process:");
    lines.push(assessment.application_process.en);
    lines.push("");
  }
  if (assessment.sources.length > 0) {
    lines.push("Official Sources:");
    for (const s of assessment.sources) lines.push(`  - ${s.title}: ${s.url}`);
    lines.push("");
  }
  lines.push("Disclaimer:");
  lines.push(assessment.disclaimer);
  return lines.join("\n") + "\n";
}

export function EligibilityResultActions({
  assessment,
  lang,
}: {
  assessment: EligibilityAssessment;
  lang: Language;
}) {
  const copy = UI_COPY[lang];
  const [saving, setSaving] = useState(false);
  const [saveState, setSaveState] = useState<"idle" | "saved" | "auth_required" | "error">("idle");
  const [saveMessage, setSaveMessage] = useState<string | null>(null);

  function handleDownload() {
    const content = buildDownloadSummaryText(assessment);
    const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `schemeproof-${assessment.scheme_slug}-eligibility.txt`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  async function handleSave() {
    setSaving(true);
    setSaveMessage(null);
    setSaveState("idle");
    try {
      const res = await fetch("/api/citizen/eligibility-history", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        body: JSON.stringify({
          scheme_slug: assessment.scheme_slug,
          outcome: assessment.outcome,
          is_definitive: assessment.is_definitive,
          summary: assessment.summary.slice(0, 500),
          verified_rules_count: assessment.verified_rules_count,
          unverified_rules_count: assessment.unverified_rules_count,
          missing_fields: assessment.missing_fields,
        }),
      });
      if (res.status === 401) {
        setSaveState("auth_required");
        setSaveMessage(copy.resultSignInToSave);
        return;
      }
      const body = (await res.json()) as Partial<ApiEnvelope<{ id: string }>>;
      if (res.ok && body.success === true) {
        setSaveState("saved");
        setSaveMessage(copy.resultSavedMsg);
      } else {
        setSaveState("error");
        setSaveMessage(
          body.success === false && body.error?.message
            ? body.error.message
            : copy.resultSaveError,
        );
      }
    } catch {
      setSaveState("error");
      setSaveMessage(copy.resultSaveError);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="print:hidden space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => window.print()}
          className="inline-flex min-h-[40px] items-center rounded-md border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
        >
          {copy.printSummaryBtn}
        </button>
        <button
          type="button"
          onClick={handleDownload}
          className="inline-flex min-h-[40px] items-center rounded-md border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
        >
          {copy.downloadSummaryBtn}
        </button>
        <button
          type="button"
          disabled={saving || saveState === "saved"}
          onClick={() => void handleSave()}
          className="inline-flex min-h-[40px] items-center rounded-md bg-[#0f2744] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[#1a3a5f] disabled:cursor-not-allowed disabled:opacity-60"
        >
          {saving ? "..." : saveState === "saved" ? `✓ ${copy.resultSavedShort}` : copy.saveResultBtn}
        </button>
      </div>
      {saveMessage ? (
        <p
          role="status"
          className={`text-xs ${
            saveState === "saved"
              ? "text-emerald-800"
              : saveState === "auth_required"
                ? "text-amber-900"
                : "text-rose-700"
          }`}
        >
          {saveMessage}{" "}
          {saveState === "auth_required" ? (
            <Link href={withLang("/login", lang)} className="font-semibold text-[#1d4ed8] underline">
              {copy.navLogin}
            </Link>
          ) : null}
        </p>
      ) : null}
    </div>
  );
}
