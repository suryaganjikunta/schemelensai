import assert from "node:assert/strict";
import fs from "node:fs";
import { registerHooks } from "node:module";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import type { HighlightSpanItem, MessageVerifyResult } from "../src/types/api.ts";

registerHooks({
  resolve(specifier, context, nextResolve) {
    if (
      (specifier.startsWith("./") || specifier.startsWith("../")) &&
      !path.extname(specifier)
    ) {
      return nextResolve(`${specifier}.ts`, context);
    }
    return nextResolve(specifier, context);
  },
});

const i18n = await import("../src/lib/i18n.ts");
const speechTts = await import("../src/lib/speechTts.ts");
const verificationUi = await import("../src/lib/verificationUi.ts");

const { toApiLanguage, toVerifyApiLanguage } = i18n;
const { buildVerificationSpeechScript } = speechTts;
const {
  buildHighlightedTextSegments,
  getRiskScoreTheme,
  validateScreenshotFileClient,
} = verificationUi;

const TESTS_DIR = path.dirname(fileURLToPath(import.meta.url));
const FRONTEND_DIR = path.resolve(TESTS_DIR, "..");

function readFrontendFile(relPath: string): string {
  return fs.readFileSync(path.join(FRONTEND_DIR, relPath), "utf-8");
}

test("toVerifyApiLanguage sends native en/te/hi while keeping toApiLanguage backward-compatible", () => {
  assert.equal(toVerifyApiLanguage("en"), "en");
  assert.equal(toVerifyApiLanguage("te"), "te");
  assert.equal(toVerifyApiLanguage("hi"), "hi");

  assert.equal(toApiLanguage("en"), "en");
  assert.equal(toApiLanguage("te"), "te");
  assert.equal(toApiLanguage("hi"), "en");
});

test("buildHighlightedTextSegments slices exact spans safely and drops overlaps/invalid bounds", () => {
  const analyzed = "Pay ₹199 fee via UPI and visit http://pmkisan-bonus.xyz/pay";
  const spans: HighlightSpanItem[] = [
    {
      start: 4,
      end: 12,
      text: "₹199 fee",
      code: "fee_or_upi_demand",
      category: "fee",
      severity: "CRITICAL",
      reason: "Fee demand",
    },
    // Overlapping span should be dropped safely
    {
      start: 8,
      end: 16,
      text: " fee via",
      code: "overlap",
      category: "fee",
      severity: "WARNING",
      reason: "Overlap",
    },
    // Out-of-bounds span should be ignored safely
    {
      start: 50,
      end: 999,
      text: "bad",
      code: "oob",
      category: "url",
      severity: "WARNING",
      reason: "Out of bounds",
    },
    {
      start: 31,
      end: 59,
      text: "http://pmkisan-bonus.xyz/pay",
      code: "suspicious_url",
      category: "url",
      severity: "CRITICAL",
      reason: "Suspicious domain",
    },
  ];

  const segments = buildHighlightedTextSegments(analyzed, spans);
  assert.equal(segments.map((s) => s.text).join(""), analyzed);
  const marked = segments.filter((s) => s.span !== null);
  assert.equal(marked.length, 2);
  assert.equal(marked[0].text, "₹199 fee");
  assert.equal(marked[1].text, "http://pmkisan-bonus.xyz/pay");

  assert.deepEqual(buildHighlightedTextSegments("Clean message", []), [
    { text: "Clean message", span: null },
  ]);
});

test("validateScreenshotFileClient validates allowed image types and size ceiling", () => {
  assert.deepEqual(
    validateScreenshotFileClient({ name: "shot.png", type: "image/png", size: 1024 }, 5000),
    { ok: true },
  );
  assert.deepEqual(
    validateScreenshotFileClient({ name: "shot.jpg", type: "image/jpeg", size: 1024 }, 5000),
    { ok: true },
  );
  assert.deepEqual(
    validateScreenshotFileClient({ name: "shot.webp", type: "image/webp", size: 1024 }, 5000),
    { ok: true },
  );
  assert.equal(
    validateScreenshotFileClient({ name: "empty.png", type: "image/png", size: 0 }, 5000).ok,
    false,
  );
  assert.equal(
    validateScreenshotFileClient({ name: "big.png", type: "image/png", size: 6000 }, 5000).ok,
    false,
  );
  assert.equal(
    validateScreenshotFileClient({ name: "bad.svg", type: "image/svg+xml", size: 100 }, 5000).ok,
    false,
  );
  assert.equal(
    validateScreenshotFileClient({ name: "bad.gif", type: "image/gif", size: 100 }, 5000).ok,
    false,
  );
});

test("getRiskScoreTheme and buildVerificationSpeechScript handle EN/TE/HI with risk score", () => {
  assert.equal(getRiskScoreTheme(10).level, "low");
  assert.equal(getRiskScoreTheme(45).level, "medium");
  assert.equal(getRiskScoreTheme(85).level, "high");

  const sample: MessageVerifyResult = {
    verdict: "LIKELY_FAKE",
    basis_note: "Deterministic rules + Naive Bayes assessment.",
    summary: "Scam pattern detected.",
    channel: "OCR_TEXT",
    language: "hi",
    matched_schemes: [],
    indicators: [],
    suspicious_phrases: [],
    urls: [],
    suspicious_urls: [],
    claim_checks: [],
    official_sources: [],
    recommended_actions: [],
    disclaimer: "Informational only.",
    highlighted_terms: ["OTP"],
    classifier_assessment: null,
    risk_score: 78,
    confidence_level: "HIGH",
  };

  assert.ok(buildVerificationSpeechScript(sample, "en").includes("78/100"));
  assert.ok(buildVerificationSpeechScript(sample, "te").includes("78/100"));
  assert.ok(buildVerificationSpeechScript(sample, "hi").includes("78/100"));
});

test("MessageVerifier and verify BFF proxies satisfy evidence UI, security, and 360px invariants", () => {
  const verifier = readFrontendFile("src/components/verify/MessageVerifier.tsx");
  const ocrStatusRoute = readFrontendFile("src/app/api/verify/ocr-status/route.ts");
  const screenshotRoute = readFrontendFile("src/app/api/verify/screenshot/route.ts");

  for (const required of [
    "toVerifyApiLanguage(lang)",
    "/api/verify/ocr-status",
    "/api/verify/screenshot",
    "buildHighlightedTextSegments",
    "UNKNOWN_NEEDS_REVIEW",
    "result.risk_breakdown",
    "result.confidence_level",
    "result.basis_note",
    "result.claim_checks",
    "result.urls",
    "result.classifier_assessment",
    "ocrMetadata.raw_ocr_text",
    "ocrMetadata.normalized_ocr_text",
    "ocrMetadata.ocr_duration_ms",
    "verifyProcessingOcr",
    "verifyNoOfficialSourcesNote",
    "verifySourcePartialNote",
    "PARTIALLY_VERIFIED / NEEDS_REVIEW",
    "verifyOcrLangWarning",
    "min-w-0",
  ]) {
    assert.ok(verifier.includes(required), `MessageVerifier.tsx missing ${required}`);
  }
  assert.ok(!verifier.includes("dangerouslySetInnerHTML"), "Never use dangerouslySetInnerHTML");
  assert.ok(!verifier.includes("NEXT_PUBLIC_API_URL"), "Never expose internal API_URL to browser");

  // Confirm key UI labels/errors use centralized EN/TE/HI UI_COPY instead of hardcoded English.
  for (const forbidden of [
    '"Network error"',
    '"Unable to complete message verification."',
    '"Unable to reach the message verification service."',
    '"Unable to verify screenshot."',
    "UI chrome removed:",
    "Top risk terms:",
    "Formats:",
  ]) {
    assert.ok(!verifier.includes(forbidden), `Hardcoded English literal found: ${forbidden}`);
  }
  for (const ariaRole of ['role="tablist"', 'role="tab"', 'role="tabpanel"', 'role="meter"', 'role="alert"', 'aria-live="polite"']) {
    assert.ok(verifier.includes(ariaRole), `Missing accessibility attribute: ${ariaRole}`);
  }

  assert.ok(ocrStatusRoute.includes("/api/v1/verify/ocr/status"));
  assert.ok(ocrStatusRoute.includes("no-store"));
  assert.ok(screenshotRoute.includes("/api/v1/verify/screenshot"));
  assert.ok(screenshotRoute.includes("no-store"));
});

test("R2 evaluation dashboard and BFF proxy preserve live loading, security, and responsiveness", () => {
  const evalRoute = readFrontendFile("src/app/api/verify/evaluation/route.ts");
  const dashboard = readFrontendFile("src/components/verify/R2EvaluationDashboard.tsx");
  const evalPage = readFrontendFile("src/app/verify/evaluation/page.tsx");

  assert.ok(evalRoute.includes("/api/v1/verify/evaluation"));
  assert.ok(evalRoute.includes("no-store"));
  assert.ok(dashboard.includes("/api/verify/evaluation"));
  assert.ok(dashboard.includes("overflow-x-auto"));
  assert.ok(dashboard.includes('role="tablist"'));
  assert.ok(dashboard.includes("fake_precision"));
  assert.ok(dashboard.includes("fake_recall"));
  assert.ok(dashboard.includes("confusion_matrix"));
  assert.ok(!dashboard.includes("dangerouslySetInnerHTML"));
  assert.ok(!dashboard.includes("NEXT_PUBLIC_API_URL"));
  assert.ok(evalPage.includes("R2EvaluationDashboard"));
  assert.ok(evalPage.includes("MessageVerifier"));
});

test("Advanced discovery, fraud alerts, and admin monitoring satisfy security invariants", () => {
  const rec = readFrontendFile("src/components/schemes/PersonalizedDiscovery.tsx");
  const alerts = readFrontendFile("src/components/alerts/FraudAlertsDashboard.tsx");
  const adminPanels = readFrontendFile("src/components/admin/AdminMonitoringPanels.tsx");
  const exportRoute = readFrontendFile("src/app/api/admin/export/route.ts");

  for (const src of [rec, alerts, adminPanels]) {
    assert.ok(!src.includes("NEXT_PUBLIC_API_URL"), "Never expose internal API_URL");
    assert.ok(!src.includes("dangerouslySetInnerHTML"), "Never use dangerouslySetInnerHTML");
  }
  assert.ok(rec.includes("/api/schemes/recommend"));
  assert.ok(alerts.includes("/api/fraud-alerts/trends"));
  assert.ok(alerts.includes("/api/fraud-alerts/report"));
  assert.ok(adminPanels.includes("/api/admin/monitoring"));
  assert.ok(adminPanels.includes("/api/admin/fraud-reports"));
  assert.ok(adminPanels.includes("/api/admin/export"));
  assert.ok(adminPanels.includes("overflow-x-auto"));
  assert.ok(exportRoute.includes("no-store"));
  assert.ok(exportRoute.includes("AUTH_COOKIE_NAME"));
});
