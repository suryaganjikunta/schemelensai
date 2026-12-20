import assert from "node:assert/strict";
import fs from "node:fs";
import { registerHooks } from "node:module";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import type {
  AssistantAnswer,
  EligibilityAssessment,
  FraudAlertTrends,
  MessageVerifyResult,
} from "../src/types/api.ts";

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
const onboarding = await import("../src/lib/onboarding.ts");
const speechTts = await import("../src/lib/speechTts.ts");

const {
  LANGUAGE_LABELS,
  parseLanguage,
  pickLocalized,
  SUPPORTED_LANGUAGES,
  toApiLanguage,
  toVerifyApiLanguage,
  UI_COPY,
  withLang,
} = i18n;
const { nextOnboardingStep, ONBOARDING_STEPS, prevOnboardingStep } = onboarding;
const {
  buildAssistantSpeechScript,
  buildEligibilitySpeechScript,
  buildFraudAlertsSpeechScript,
  buildVerificationSpeechScript,
  detectSpeechSupport,
  findPreferredVoice,
  pauseSpeech,
  resumeSpeech,
} = speechTts;

const TESTS_DIR = path.dirname(fileURLToPath(import.meta.url));
const FRONTEND_DIR = path.resolve(TESTS_DIR, "..");

function readFrontendFile(relPath: string): string {
  return fs.readFileSync(path.join(FRONTEND_DIR, relPath), "utf-8");
}

test("UI_COPY has full parity across en, te, and hi with non-empty values", () => {
  assert.deepEqual([...SUPPORTED_LANGUAGES], ["en", "te", "hi"]);
  assert.equal(LANGUAGE_LABELS.en.short, "EN");
  assert.equal(LANGUAGE_LABELS.te.short, "తెలుగు");
  assert.equal(LANGUAGE_LABELS.hi.short, "हिन्दी");

  const enKeys = Object.keys(UI_COPY.en).sort();
  for (const lang of SUPPORTED_LANGUAGES) {
    assert.deepEqual(Object.keys(UI_COPY[lang]).sort(), enKeys, `Key mismatch for ${lang}`);
    for (const [key, value] of Object.entries(UI_COPY[lang])) {
      if (typeof value === "string") {
        assert.ok(value.trim().length > 0, `${lang}.${key} should be non-empty`);
      } else {
        assert.ok(value && typeof value === "object", `${lang}.${key} should be an object`);
        for (const [subKey, subVal] of Object.entries(value)) {
          assert.ok(
            typeof subVal === "string" && subVal.trim().length > 0,
            `${lang}.${key}.${subKey} should be non-empty`,
          );
        }
      }
    }
  }
});

test("parseLanguage, toApiLanguage, withLang, and pickLocalized work cleanly", () => {
  assert.equal(parseLanguage(undefined), "en");
  assert.equal(parseLanguage("te"), "te");
  assert.equal(parseLanguage("hi"), "hi");
  assert.equal(parseLanguage(["hi", "en"]), "hi");
  assert.equal(parseLanguage("fr"), "en");

  assert.equal(toApiLanguage("en"), "en");
  assert.equal(toApiLanguage("te"), "te");
  assert.equal(toApiLanguage("hi"), "en");

  assert.equal(withLang("/schemes", "en"), "/schemes");
  assert.equal(withLang("/schemes?category=farmers", "te"), "/schemes?category=farmers&lang=te");
  assert.equal(withLang("/schemes?lang=te#checker", "hi"), "/schemes?lang=hi#checker");
  assert.equal(withLang("/schemes?lang=hi", "en"), "/schemes");

  assert.deepEqual(
    pickLocalized({ en: "PM-KISAN", te: "పీఎం-కిసాన్", hi: "पीएम-किसान" }, "hi"),
    { text: "पीएम-किसान", isFallback: false },
  );
  assert.deepEqual(
    pickLocalized({ en: "PM-KISAN", te: "పీఎం-కిసాన్" }, "hi"),
    { text: "PM-KISAN", isFallback: true },
  );
  assert.deepEqual(
    pickLocalized({ en: "PM-KISAN", te: "" }, "te"),
    { text: "PM-KISAN", isFallback: true },
  );
});

test("speechTts supports EN, TE, HI voice detection, graceful fallback, and scripts", () => {
  const ssrStatus = detectSpeechSupport("te");
  assert.equal(ssrStatus.status, "unsupported");
  assert.ok(ssrStatus.notice.length > 0);

  const mockVoices = [
    { name: "Microsoft Heera - English (India)", lang: "en-IN" },
    { name: "Google తెలుగు", lang: "te-IN" },
    { name: "Google हिन्दी", lang: "hi-IN" },
  ] as unknown as SpeechSynthesisVoice[];

  assert.equal(findPreferredVoice(mockVoices, "en")?.lang, "en-IN");
  assert.equal(findPreferredVoice(mockVoices, "te")?.lang, "te-IN");
  assert.equal(findPreferredVoice(mockVoices, "hi")?.lang, "hi-IN");

  const hiReady = detectSpeechSupport("hi", mockVoices);
  assert.equal(hiReady.status, "supported_native_voice");
  assert.equal(hiReady.bcp47, "hi-IN");
  assert.equal(hiReady.voiceName, "Google हिन्दी");

  const missingTe = detectSpeechSupport("te", [mockVoices[0]]);
  assert.equal(missingTe.status, "fallback_generic_voice");
  assert.ok(missingTe.notice.includes("తెలుగు"));
  assert.equal(typeof pauseSpeech, "function");
  assert.equal(typeof resumeSpeech, "function");
  assert.equal(pauseSpeech(), false);
  assert.equal(resumeSpeech(), false);

  const sampleAssessment: EligibilityAssessment = {
    scheme_slug: "pm-kisan",
    scheme_name: "PM-KISAN",
    scheme_verification_status: "VERIFIED",
    outcome: "ELIGIBLE",
    is_definitive: true,
    summary: "Eligible",
    benefit_summary: { en: "Rs 6000 per year", te: "సంవత్సరానికి రూ. 6,000" },
    missing_fields: [],
    conflicts: [],
    rule_results: [],
    required_documents: [],
    sources: [],
    verified_rules_count: 10,
    unverified_rules_count: 0,
    last_verified_at: "2026-01-01T00:00:00Z",
    official_url: "https://pmkisan.gov.in/",
    disclaimer: "Informational only.",
  };

  for (const lang of SUPPORTED_LANGUAGES) {
    const eligScript = buildEligibilitySpeechScript(sampleAssessment, lang);
    assert.ok(eligScript.includes("PM-KISAN"), `Eligibility script missing scheme name for ${lang}`);
  }

  const sampleVerify: MessageVerifyResult = {
    verdict: "LIKELY_FAKE",
    basis_note: "Explainable verification rules matched scam patterns.",
    summary: "Fake fee demand detected.",
    channel: "WHATSAPP",
    language: "en",
    matched_schemes: [],
    indicators: [],
    suspicious_phrases: [],
    urls: [],
    suspicious_urls: [
      {
        url: "https://fake-gov-kisan.xyz",
        host: "fake-gov-kisan.xyz",
        status: "SUSPICIOUS_DOMAIN",
        matched_scheme_slug: null,
        official_url: null,
        reason: "Non-government lookalike domain.",
        is_suspicious: true,
      },
    ],
    claim_checks: [],
    official_sources: [],
    recommended_actions: ["Do not pay fees."],
    disclaimer: "Informational check.",
    highlighted_terms: ["registration fee", "UPI"],
    classifier_assessment: null,
  };

  for (const lang of SUPPORTED_LANGUAGES) {
    const verifyScript = buildVerificationSpeechScript(sampleVerify, lang);
    assert.ok(verifyScript.length > 30, `Verify script too short for ${lang}`);
  }

  const sampleAssistant: AssistantAnswer = {
    answer: "PM-KISAN gives Rs 6,000/year.",
    mode: "GROUNDED_FALLBACK",
    language: "en",
    matched_schemes: [],
    sources: [],
    unverified_warnings: [],
    redirect_to_eligibility_checker: false,
    eligibility_checker_paths: [],
    disclaimer: "Grounded DB.",
    fallback_notice: null,
  };
  for (const lang of SUPPORTED_LANGUAGES) {
    const assistScript = buildAssistantSpeechScript(sampleAssistant, lang);
    assert.ok(assistScript.includes("PM-KISAN"), `Assistant script missing body for ${lang}`);
  }
});

test("onboarding defines 5 localized steps with safe bounds", () => {
  assert.equal(ONBOARDING_STEPS.length, 5);
  for (const step of ONBOARDING_STEPS) {
    for (const lang of SUPPORTED_LANGUAGES) {
      assert.ok(step.title[lang].trim().length > 0);
      assert.ok(step.description[lang].trim().length > 0);
      assert.ok(step.tip[lang].trim().length > 0);
    }
  }
  assert.equal(prevOnboardingStep(0), 0);
  assert.equal(prevOnboardingStep(3), 2);
  assert.equal(nextOnboardingStep(0), 1);
  assert.equal(nextOnboardingStep(4), 4);
});

test("WCAG, responsive overflow protection, and backend-safe language calls hold across frontend", () => {
  const globalsCss = readFrontendFile("src/app/globals.css");
  assert.ok(globalsCss.includes("overflow-x: clip"), "globals.css must guard 360px overflow");
  assert.ok(globalsCss.includes(":focus-visible"), "globals.css must style focus-visible");
  assert.ok(
    globalsCss.includes("prefers-reduced-motion: reduce"),
    "globals.css must respect reduced motion",
  );

  const layoutTsx = readFrontendFile("src/app/layout.tsx");
  assert.ok(layoutTsx.includes("#main-content"), "layout.tsx must have skip link to #main-content");
  assert.ok(layoutTsx.includes("<LanguageProvider>"), "layout.tsx must wrap app in LanguageProvider");

  const onboardingModal = readFrontendFile("src/components/onboarding/OnboardingModal.tsx");
  assert.ok(onboardingModal.includes('role="dialog"'));
  assert.ok(onboardingModal.includes('aria-modal="true"'));

  const adminDashboard = readFrontendFile("src/components/admin/AdminDashboard.tsx");
  assert.ok(adminDashboard.includes("overflow-x-auto"), "Admin tables need mobile horizontal scroll");

  const checkerSrc = readFrontendFile("src/components/eligibility/EligibilityChecker.tsx");
  assert.ok(
    checkerSrc.includes("toApiLanguage(lang)"),
    "EligibilityChecker.tsx must convert hi -> en via toApiLanguage(lang) before calling backend",
  );
  for (const rel of [
    "src/components/verify/MessageVerifier.tsx",
    "src/components/assistant/SchemeAssistant.tsx",
    "src/components/assistant/SchemeExplainer.tsx",
  ]) {
    const src = readFrontendFile(rel);
    assert.ok(
      src.includes("toVerifyApiLanguage(lang)"),
      `${rel} must send native en/te/hi via toVerifyApiLanguage(lang)`,
    );
  }

  const alertsSrc = readFrontendFile("src/components/alerts/FraudAlertsDashboard.tsx");
  assert.ok(
    alertsSrc.includes("VoiceSpeechControls") && alertsSrc.includes("buildFraudAlertsSpeechScript"),
    "FraudAlertsDashboard.tsx must integrate multilingual VoiceSpeechControls TTS",
  );
  const voiceSrc = readFrontendFile("src/components/ui/VoiceSpeechControls.tsx");
  assert.ok(
    voiceSrc.includes("copy.voiceNativeBadge") && voiceSrc.includes("copy.voiceFallbackBadge"),
    "VoiceSpeechControls.tsx must use localized UI_COPY voice status badges",
  );
  const navbarSrc = readFrontendFile("src/components/layout/Navbar.tsx");
  assert.ok(
    navbarSrc.includes("openOnboarding") && navbarSrc.includes("navGuide"),
    "Navbar.tsx must expose the replay onboarding button",
  );
});

test("E2E citizen flow: select language -> verify result -> speak result & fraud alerts", () => {
  const sampleTrends: FraudAlertTrends = {
    confirmed_scam_count: 2,
    pending_review_count: 3,
    needs_info_count: 1,
    dismissed_count: 0,
    top_suspicious_domains: [{ domain: "pmkisan-free.xyz", count: 4 }],
    top_scam_patterns: [{ pattern: "FEE_DEMAND", count: 3 }],
    confirmed_alerts: [
      {
        id: "alert-1",
        channel: "WHATSAPP",
        verdict: "LIKELY_FAKE",
        risk_score: 92,
        redacted_excerpt: "Fake registration fee link warning.",
        suspicious_domains: ["pmkisan-free.xyz"],
        scam_patterns: ["FEE_DEMAND"],
        created_at: "2026-01-10T00:00:00Z",
        reviewed_at: "2026-01-10T01:00:00Z",
      },
    ],
    honesty_note: "Admin-confirmed only.",
  };

  for (const selectedLang of ["en", "te", "hi"] as const) {
    // 1. Select language & persist target URL
    const lang = parseLanguage(selectedLang);
    assert.equal(lang, selectedLang);
    assert.equal(toVerifyApiLanguage(lang), selectedLang);
    if (lang !== "en") {
      assert.equal(withLang("/verify", lang), `/verify?lang=${lang}`);
    }

    // 2. Simulated verification result
    const result: MessageVerifyResult = {
      verdict: "LIKELY_FAKE",
      risk_score: 88,
      confidence_level: "HIGH",
      basis_note: "Rule match",
      summary: "Scam fee demand detected.",
      channel: "WHATSAPP",
      language: toVerifyApiLanguage(lang),
      matched_schemes: [],
      indicators: [],
      suspicious_phrases: [],
      urls: [],
      suspicious_urls: [
        {
          url: "http://pmkisan-free.xyz",
          host: "pmkisan-free.xyz",
          status: "SUSPICIOUS_DOMAIN",
          matched_scheme_slug: null,
          official_url: null,
          reason: "Lookalike domain",
          is_suspicious: true,
        },
      ],
      claim_checks: [],
      official_sources: [],
      recommended_actions: ["Do not pay fees."],
      disclaimer: "Informational only.",
      highlighted_terms: ["fee", "OTP"],
      classifier_assessment: null,
    };

    // 3. Speak result + graceful fallback
    const speech = buildVerificationSpeechScript(result, lang);
    assert.ok(speech.includes("88/100"), `Expected risk score in ${lang} speech script`);
    const fallback = detectSpeechSupport(lang, []);
    assert.equal(fallback.status, "fallback_generic_voice");
    assert.ok(fallback.notice.length > 0);

    // 4. Fraud alert TTS script
    const alertSpeech = buildFraudAlertsSpeechScript(sampleTrends, lang);
    assert.ok(alertSpeech.includes("pmkisan-free.xyz"), `Alert TTS missing domain for ${lang}`);
  }

  // 5. Onboarding starts with language selection and ends with voice output
  assert.equal(ONBOARDING_STEPS[0].id, "select-language");
  assert.equal(ONBOARDING_STEPS[1].id, "verify-messages");
  assert.equal(ONBOARDING_STEPS[2].id, "check-eligibility");
  assert.equal(ONBOARDING_STEPS[3].id, "results-safety");
  assert.equal(ONBOARDING_STEPS[4].id, "voice-output");
});
