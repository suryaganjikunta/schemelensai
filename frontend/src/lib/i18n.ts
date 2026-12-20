import type {
  ApiLanguage,
  EligibilityOutcome,
  Language,
  LocalizedText,
  VerificationVerdict,
  VerifyApiLanguage,
} from "../types/api";

export const SUPPORTED_LANGUAGES: readonly Language[] = ["en", "te", "hi"];

export const LANGUAGE_LABELS: Record<Language, { short: string; native: string }> = {
  en: { short: "EN", native: "English" },
  te: { short: "తెలుగు", native: "తెలుగు" },
  hi: { short: "हिन्दी", native: "हिन्दी" },
};

export function parseLanguage(raw: string | string[] | undefined): Language {
  const value = Array.isArray(raw) ? raw[0] : raw;
  if (value === "te" || value === "hi") return value;
  return "en";
}

export function toApiLanguage(lang: Language): ApiLanguage {
  return lang === "te" ? "te" : "en";
}

export function toVerifyApiLanguage(lang: Language): VerifyApiLanguage {
  return lang;
}

export function pickLocalized(
  text: LocalizedText | null | undefined,
  lang: Language,
): { text: string; isFallback: boolean } {
  if (!text) return { text: "", isFallback: false };
  if (lang === "te") {
    const te = text.te?.trim();
    if (te) return { text: te, isFallback: false };
    return { text: text.en, isFallback: true };
  }
  if (lang === "hi") {
    const hi = text.hi?.trim();
    if (hi) return { text: hi, isFallback: false };
    return { text: text.en, isFallback: true };
  }
  return { text: text.en, isFallback: false };
}

export function withLang(href: string, lang: Language): string {
  const [pathAndQuery, hash] = href.split("#", 2);
  const qIndex = pathAndQuery.indexOf("?");
  const pathname = qIndex >= 0 ? pathAndQuery.slice(0, qIndex) : pathAndQuery;
  const qs = new URLSearchParams(qIndex >= 0 ? pathAndQuery.slice(qIndex + 1) : "");
  if (lang === "en") {
    qs.delete("lang");
  } else {
    qs.set("lang", lang);
  }
  const query = qs.toString();
  const rebuilt = query ? `${pathname}?${query}` : pathname;
  return hash ? `${rebuilt}#${hash}` : rebuilt;
}

export type UiCopy = {
  // Navigation & Chrome
  navHome: string;
  navSchemes: string;
  navVerify: string;
  navAssistant: string;
  navLogin: string;
  navRegister: string;
  navAdmin: string;
  navLogout: string;
  navGuide: string;
  skipToMain: string;
  languageLabel: string;
  tagline: string;
  footerDisclaimer: string;
  // Home
  heroTitle: string;
  heroSubtitle: string;
  exploreSchemes: string;
  verifyMessageBtn: string;
  askAssistantBtn: string;
  howItWorksBtn: string;
  howItWorksTitle: string;
  step1Title: string;
  step1Body: string;
  step2Title: string;
  step2Body: string;
  step3Title: string;
  step3Body: string;
  systemStatus: string;
  statusApi: string;
  statusDatabase: string;
  statusAssistant: string;
  statusUp: string;
  statusDown: string;
  statusRunningFallback: string;
  statusRunningAi: string;
  statusUnavailable: string;
  categoriesTitle: string;
  featuredSchemesTitle: string;
  viewAllSchemes: string;
  schemeCountOne: string;
  schemeCountMany: string;
  // Schemes discovery & filters
  discoverTitle: string;
  discoverSubtitle: string;
  filterSearchLabel: string;
  filterSearchPlaceholder: string;
  filterCategoryLabel: string;
  filterAllCategories: string;
  filterLevelLabel: string;
  filterAllLevels: string;
  filterCentral: string;
  filterState: string;
  filterVerificationLabel: string;
  filterAllStatuses: string;
  filterStateCodeLabel: string;
  filterApplyBtn: string;
  filterClearBtn: string;
  schemesCountSummary: string;
  paginationPrev: string;
  paginationNext: string;
  noSchemesTitle: string;
  noSchemesBody: string;
  verifiedRulesWord: string;
  needsReviewWord: string;
  sourcesWord: string;
  checkEligibility: string;
  fallbackNotice: string;
  langNoteTitle: string;
  // Scheme Details & Eligibility
  backToSchemes: string;
  lastVerifiedLabel: string;
  officialPortalLabel: string;
  benefitSummaryTitle: string;
  requiredDocumentsTitle: string;
  eligibilityCriteriaTitle: string;
  officialSourcesTitle: string;
  mandatoryLabel: string;
  optionalLabel: string;
  exclusionLabel: string;
  requirementLabel: string;
  verifiedRulesGroup: string;
  pendingRulesGroup: string;
  pendingRulesNote: string;
  checkerTitle: string;
  checkerSubtitle: string;
  stepByStepMode: string;
  allQuestionsMode: string;
  privacySafeguard: string;
  questionProgressPrefix: string;
  answeredLabel: string;
  previousBtn: string;
  skipNotProvidedBtn: string;
  nextQuestionBtn: string;
  runEligibilityBtn: string;
  evaluatingBtn: string;
  resetBtn: string;
  notProvidedOption: string;
  yesOption: string;
  noOption: string;
  resultHeading: string;
  definitiveDecision: string;
  nonDefinitiveDecision: string;
  schemeBenefitsTitle: string;
  missingInfoTitle: string;
  conflictsTitle: string;
  ruleEvaluationTitle: string;
  officialDisclaimerTitle: string;
  outcomes: Record<EligibilityOutcome, string>;
  // Message Verification
  verifyTitle: string;
  verifySubtitle: string;
  verifyMessageLabel: string;
  verifyMessagePlaceholder: string;
  verifyChannelLabel: string;
  verifySampleLabel: string;
  verifySampleGenuine: string;
  verifySampleScam: string;
  verifySampleMisleading: string;
  verifySubmitBtn: string;
  verifyCheckingBtn: string;
  verifyVerdictHeading: string;
  verifyHighlightedTerms: string;
  verifySuspiciousUrls: string;
  verifyIndicatorsTitle: string;
  verifyOfficialSourcesTitle: string;
  verifyRecommendedActions: string;
  verifyTabText: string;
  verifyTabScreenshot: string;
  verifyOcrStatusTitle: string;
  verifyOcrReady: string;
  verifyOcrUnavailable: string;
  verifyOcrLoading: string;
  verifyOcrUploadLabel: string;
  verifyOcrUploadHint: string;
  verifyOcrSubmitBtn: string;
  verifyOcrScanningBtn: string;
  verifyOcrLangWarning: string;
  verifyOcrExtractedTitle: string;
  verifyOcrShowRaw: string;
  verifyOcrHideRaw: string;
  verifyOcrPrivacyNote: string;
  verifyRiskScoreTitle: string;
  verifyRiskScoreNote: string;
  verifyConfidenceLabel: string;
  verifyBasisTitle: string;
  verifyRiskBreakdownTitle: string;
  verifyUrlRisk: string;
  verifyPhraseRisk: string;
  verifyClaimRisk: string;
  verifyClassifierRisk: string;
  verifyAnalyzedTextTitle: string;
  verifyClaimChecksTitle: string;
  verifyAllUrlsTitle: string;
  verifyClassifierTitle: string;
  verifyUnknownAlertTitle: string;
  verifyUnknownAlertBody: string;
  verifyChannelWhatsapp: string;
  verifyChannelTelegram: string;
  verifyChannelOcr: string;
  verifyChannelWebPaste: string;
  verifyChannelOther: string;
  verifyFormatsLabel: string;
  verifyMaxSizeLabel: string;
  verifyLanguagesLabel: string;
  verifyChromeRemovedLabel: string;
  verifyRepairsLabel: string;
  verifyTopRiskTermsLabel: string;
  verifyErrorNetworkTitle: string;
  verifyErrorMessageFailed: string;
  verifyErrorMessageUnreachable: string;
  verifyErrorOcrStatusFailed: string;
  verifyErrorOcrStatusUnreachable: string;
  verifyErrorScreenshotFailed: string;
  verifyErrorScreenshotUnreachable: string;
  verifyErrorFileRead: string;
  verifyProcessingText: string;
  verifyProcessingOcr: string;
  verifyNoOfficialSourcesNote: string;
  verifySourceAuthorityLabel: string;
  verifySourceAccessedLabel: string;
  verifySourcePartialNote: string;
  verdicts: Record<VerificationVerdict, string>;
  // Assistant & Explainer
  assistantTitle: string;
  assistantSubtitle: string;
  assistantPrivacyNote: string;
  assistantPlaceholder: string;
  assistantAskBtn: string;
  assistantThinkingBtn: string;
  explainerTitle: string;
  explainerSubtitle: string;
  explainFocusLabel: string;
  explainBtn: string;
  explainingBtn: string;
  // Auth & Admin
  loginTitle: string;
  loginSubtitle: string;
  registerTitle: string;
  registerSubtitle: string;
  usernameLabel: string;
  emailLabel: string;
  fullNameLabel: string;
  identifierLabel: string;
  passwordLabel: string;
  passwordHint: string;
  signInBtn: string;
  registerBtn: string;
  signingInPrompt: string;
  createAccountPrompt: string;
  adminTitle: string;
  adminSubtitle: string;
  adminRefreshBtn: string;
  adminTotalUsers: string;
  adminActiveAccounts: string;
  adminCatalogSchemes: string;
  adminAuditEvents: string;
  adminUpdateSchemeTitle: string;
  adminUsersTitle: string;
  adminAuditLogsTitle: string;
  adminAuthRequiredTitle: string;
  adminForbiddenTitle: string;
  // Voice TTS
  voiceHeading: string;
  voiceListenBtn: string;
  voiceReplayBtn: string;
  voiceRestartBtn: string;
  voiceStopBtn: string;
  voiceShowTextBtn: string;
  voiceHideTextBtn: string;
  // Onboarding
  onboardingTitle: string;
  onboardingBackBtn: string;
  onboardingSkipBtn: string;
  onboardingNextBtn: string;
  onboardingFinishBtn: string;
  onboardingStepLabel: string;
  // R2 Evaluation Dashboard
  r2EvalLinkTitle: string;
  r2EvalLinkSubtitle: string;
  r2EvalLinkBtn: string;
  r2EvalTitle: string;
  r2EvalSubtitle: string;
  r2EvalLiveAnalyzeTitle: string;
  r2EvalLiveAnalyzeSubtitle: string;
  r2EvalLoading: string;
  r2EvalErrorTitle: string;
  r2EvalErrorBody: string;
  r2EvalDatasetVersionLabel: string;
  r2EvalEvaluatedAtLabel: string;
  r2EvalTotalSamplesLabel: string;
  r2EvalSplitLabel: string;
  r2EvalSchemesLabel: string;
  r2EvalLeakageTitle: string;
  r2EvalLeakagePass: string;
  r2EvalAccuracyLabel: string;
  r2EvalMacroPrecisionLabel: string;
  r2EvalMacroRecallLabel: string;
  r2EvalMacroF1Label: string;
  r2EvalFakePrecisionLabel: string;
  r2EvalFakeRecallLabel: string;
  r2EvalLatencyLabel: string;
  r2EvalPerClassTitle: string;
  r2EvalConfusionTitle: string;
  r2EvalConfusionNote: string;
  r2EvalProvenanceTitle: string;
  r2EvalLanguageTitle: string;
  r2EvalCvTitle: string;
  r2EvalHonestyTitle: string;
  verifyEvidenceTitle: string;
  verifyDetectedEvidenceLabel: string;
  verifyInferredRiskLabel: string;
  verifyMissingEvidenceLabel: string;
  verifyUncertaintyLabel: string;
  verifyScoreInterpretationLabel: string;
  r2EvalCalibrationTitle: string;
  r2EvalBrierLabel: string;
  r2EvalEceLabel: string;
  r2EvalTempLabel: string;
  r2EvalDeltaTitle: string;
  r2EvalPerLangMetricsTitle: string;
  r2EvalLowSupportTag: string;
  r2EvalControlledBannerTitle: string;
  r2EvalViewIndep: string;
  r2EvalViewGroupTest: string;
  r2EvalViewBaselineV2: string;
  r2EvalSyntheticPctLabel: string;
  r2EvalSplitMethodTitle: string;
  r2EvalFpLabel: string;
  r2EvalFnLabel: string;
  r2EvalCi95Label: string;
  r2EvalRobustnessTitle: string;
  r2EvalInvarianceLabel: string;
  r2EvalV2AuditTitle: string;
  r2EvalRuntimeCardTitle: string;
  r2EvalLiveApiBadge: string;
  r2EvalOfflineOnlyBadge: string;
  r2EvalColClass: string;
  r2EvalColSupport: string;
  r2EvalColPrecision: string;
  r2EvalColRecall: string;
  r2EvalColF1: string;
  r2EvalColTruePred: string;
  r2EvalColModel: string;
  r2EvalColFolds: string;
  r2EvalColMeanAcc: string;
  r2EvalColMeanF1: string;
  r2EvalProvOfficial: string;
  r2EvalProvManual: string;
  r2EvalProvSynthetic: string;
  r2EvalCorrectLabel: string;
  r2EvalSeedLabel: string;
  r2EvalNearDupLabel: string;
  r2EvalTemplateOverlapLabel: string;
  // Fraud Alerts & Discovery
  navAlerts: string;
  alertsTitle: string;
  alertsSubtitle: string;
  alertsReportTitle: string;
  alertsReportBtn: string;
  alertsConfirmedLabel: string;
  alertsPendingLabel: string;
  alertsNeedsInfoLabel: string;
  alertsDismissedLabel: string;
  alertsDomainsTitle: string;
  alertsPatternsTitle: string;
  alertsEmptyConfirmed: string;
  recTitle: string;
  recSubtitle: string;
  recFindBtn: string;
  recSavedOnlyLabel: string;
  recCompareTitle: string;
  recBookmarkBtn: string;
  recBookmarkedBtn: string;
  recCompareBtn: string;
  recClearCompareBtn: string;
  adminMonitoringTitle: string;
  adminExportBtn: string;
  adminFraudQueueTitle: string;
  adminSourceFreshnessTitle: string;
  // R3 & R4 Upgrades
  navAccount: string;
  voicePauseBtn: string;
  voiceResumeBtn: string;
  applicationProcessTitle: string;
  applyOfficialPortalBtn: string;
  alternativesTitle: string;
  alternativesSubtitle: string;
  printSummaryBtn: string;
  downloadSummaryBtn: string;
  saveResultBtn: string;
  resultSavedMsg: string;
  ruleSummaryPassed: string;
  ruleSummaryFailed: string;
  ruleSummaryMissing: string;
  ruleSummaryReview: string;
  accountTitle: string;
  accountSubtitle: string;
  accountDeleteAllBtn: string;
  adminCreateSchemeTitle: string;
  adminSecurityLogsTitle: string;
  adminDeactivateSchemeBtn: string;
  // R5 Voice, Alerts, Discovery & Account Polish
  voiceNativeBadge: string;
  voiceFallbackBadge: string;
  voiceTranscriptBadge: string;
  voiceLangGroupLabel: string;
  voiceDefaultHint: string;
  alertsChannelLabel: string;
  alertsNoDomainsText: string;
  alertsNoPatternsText: string;
  alertsTooShortTitle: string;
  alertsTooShortBody: string;
  alertsSubmitFailedTitle: string;
  alertsNetworkErrorTitle: string;
  alertsNetworkErrorBody: string;
  alertsLoadError: string;
  alertsSpeakTitle: string;
  recHideFormBtn: string;
  recSkipStepBtn: string;
  recOptionalHint: string;
  recPrivacyNote: string;
  recStep1Title: string;
  recStep2Title: string;
  recStep3Title: string;
  recStep4Title: string;
  recReviewTitle: string;
  recReviewEmpty: string;
  recEditBtn: string;
  recErrorTitle: string;
  recExcludedSummary: string;
  resultSavedShort: string;
  resultSignInToSave: string;
  resultSaveError: string;
  accountProfileTitle: string;
  accountSaveProfileBtn: string;
  accountBookmarksTitle: string;
  accountHistoryTitle: string;
  accountHistoryNote: string;
  accountRemoveBtn: string;
  accountDeleteBtn: string;
  accountLoadingText: string;
  accountSignInPrompt: string;
  accountEmptyBookmarks: string;
  accountEmptyHistory: string;
};

export const UI_COPY: Record<Language, UiCopy> = {
  en: {
    navHome: "Home",
    navSchemes: "Discover Schemes",
    navVerify: "Verify Message",
    navAssistant: "AI Assistant",
    navLogin: "Sign In",
    navRegister: "Register",
    navAdmin: "Admin",
    navLogout: "Sign Out",
    navGuide: "Guide",
    skipToMain: "Skip to main content",
    languageLabel: "Language",
    tagline: "Discover. Verify. Qualify. Empower.",
    footerDisclaimer:
      "Informational deterministic verification only. Eligibility results are backed by cited official sources and do not guarantee government approval or benefit disbursement.",
    heroTitle: "Government benefits, verified against official sources.",
    heroSubtitle:
      "Explore Central and State welfare schemes with transparent source citations, explicit verification statuses, forwarded message checks, and deterministic rule-by-rule eligibility checks.",
    exploreSchemes: "Browse Verified Schemes",
    verifyMessageBtn: "Verify Forwarded Message",
    askAssistantBtn: "Ask AI Assistant",
    howItWorksBtn: "How Verification Works",
    howItWorksTitle: "How verification works",
    step1Title: "1. Official Government Sources",
    step1Body:
      "Every scheme and criterion cites official .gov.in portals, guidelines, or Government Orders with recorded access dates.",
    step2Title: "2. Deterministic Python Engine",
    step2Body:
      "Eligibility is evaluated strictly by auditable Python logic. Rules marked NEEDS_REVIEW never produce definitive ELIGIBLE decisions.",
    step3Title: "3. Transparent Explanations",
    step3Body:
      "See rule-by-rule pass/fail reasons, missing inputs, conflicts, spoken summaries, and official source links without assuming missing answers.",
    systemStatus: "System status",
    statusApi: "API",
    statusDatabase: "Database",
    statusAssistant: "AI Assistant",
    statusUp: "Up",
    statusDown: "Down",
    statusRunningFallback: "Running (Grounded Offline Fallback)",
    statusRunningAi: "Running (AI + Fallback)",
    statusUnavailable: "Unavailable",
    categoriesTitle: "Scheme Categories",
    featuredSchemesTitle: "Registered Government Schemes",
    viewAllSchemes: "View all schemes",
    schemeCountOne: "scheme",
    schemeCountMany: "schemes",
    discoverTitle: "Discover Government Schemes",
    discoverSubtitle:
      "Search and filter Central and State schemes. Every eligibility rule is linked to an official government source and flagged when pending review.",
    filterSearchLabel: "Search schemes",
    filterSearchPlaceholder: "e.g. PM-KISAN, scholarship, కిసాన్",
    filterCategoryLabel: "Category",
    filterAllCategories: "All categories",
    filterLevelLabel: "Government level",
    filterAllLevels: "Central & State",
    filterCentral: "Central",
    filterState: "State",
    filterVerificationLabel: "Verification status",
    filterAllStatuses: "All statuses",
    filterStateCodeLabel: "State code (optional)",
    filterApplyBtn: "Apply filters",
    filterClearBtn: "Clear",
    schemesCountSummary: "Matching government schemes",
    paginationPrev: "Previous",
    paginationNext: "Next",
    noSchemesTitle: "No matching schemes found",
    noSchemesBody: "Try clearing one or more filters to browse all registered schemes.",
    verifiedRulesWord: "verified rules",
    needsReviewWord: "needs review",
    sourcesWord: "sources",
    checkEligibility: "View details & check eligibility",
    fallbackNotice:
      "Some official text or legal rules remain in English where a verified translation is not yet available.",
    langNoteTitle: "Language Note",
    backToSchemes: "Back to Schemes",
    lastVerifiedLabel: "Last verified",
    officialPortalLabel: "Official Government Portal",
    benefitSummaryTitle: "Benefit Summary",
    requiredDocumentsTitle: "Required Documents",
    eligibilityCriteriaTitle: "Eligibility Criteria",
    officialSourcesTitle: "Official Government Sources",
    mandatoryLabel: "Mandatory",
    optionalLabel: "Optional",
    exclusionLabel: "Exclusion",
    requirementLabel: "Requirement",
    verifiedRulesGroup: "Verified Rules",
    pendingRulesGroup: "Pending Official Confirmation",
    pendingRulesNote:
      "These rules are marked NEEDS_REVIEW or OUTDATED and are never used to make definitive eligibility decisions.",
    checkerTitle: "Check Eligibility (Deterministic Engine)",
    checkerSubtitle:
      'Questions below are generated directly from verified scheme rules. Leave any unknown field as "Not provided"—missing inputs are never assumed.',
    stepByStepMode: "Step-by-step",
    allQuestionsMode: "All questions",
    privacySafeguard:
      "Privacy safeguard: Do not enter Aadhaar, PAN, bank account numbers, or phone numbers. Answers are not stored.",
    questionProgressPrefix: "Question",
    answeredLabel: "answered",
    previousBtn: "Previous",
    skipNotProvidedBtn: "Skip (Not provided)",
    nextQuestionBtn: "Next Question",
    runEligibilityBtn: "Run Eligibility Check",
    evaluatingBtn: "Evaluating...",
    resetBtn: "Reset",
    notProvidedOption: "Not provided",
    yesOption: "Yes",
    noOption: "No",
    resultHeading: "Deterministic Eligibility Assessment",
    definitiveDecision: "Definitive deterministic decision",
    nonDefinitiveDecision: "Non-definitive outcome (review or more information required)",
    schemeBenefitsTitle: "Scheme Benefits",
    missingInfoTitle: "Missing Required Information",
    conflictsTitle: "Conflicting Information Detected",
    ruleEvaluationTitle: "Rule-by-Rule Evaluation",
    officialDisclaimerTitle: "Official Verification Disclaimer",
    outcomes: {
      ELIGIBLE: "Eligible",
      POTENTIALLY_ELIGIBLE: "Potentially Eligible",
      NOT_ELIGIBLE: "Not Eligible",
      INSUFFICIENT_INFORMATION: "Insufficient Information",
      MANUAL_REVIEW: "Manual Review Required",
    },
    verifyTitle: "Verify Forwarded Scheme Messages",
    verifySubtitle:
      "Paste any WhatsApp, Telegram, SMS, or screenshot message claiming a government benefit. Verification runs offline against official .gov.in portals, scam indicators, and database records.",
    verifyMessageLabel: "Forwarded message text *",
    verifyMessagePlaceholder:
      "Paste a forwarded government scheme message here (at least 10 characters)...",
    verifyChannelLabel: "Message source channel",
    verifySampleLabel: "Try an example:",
    verifySampleGenuine: "Genuine PM-KISAN Notice",
    verifySampleScam: "Fake UPI Fee Scam",
    verifySampleMisleading: "Misleading Payout Forward",
    verifySubmitBtn: "Verify Message",
    verifyCheckingBtn: "Verifying...",
    verifyVerdictHeading: "Verification Verdict",
    verifyHighlightedTerms: "Highlighted Risk Phrases",
    verifySuspiciousUrls: "Suspicious / Unverified Links",
    verifyIndicatorsTitle: "Detected Indicators",
    verifyOfficialSourcesTitle: "Official Sources for Cross-Check",
    verifyRecommendedActions: "Recommended Citizen Actions",
    verifyTabText: "Paste Message",
    verifyTabScreenshot: "Upload Screenshot (OCR)",
    verifyOcrStatusTitle: "OCR Capability Status",
    verifyOcrReady: "Active local OCR engine",
    verifyOcrUnavailable: "OCR engine unavailable on server",
    verifyOcrLoading: "Checking OCR capability...",
    verifyOcrUploadLabel: "Upload scheme screenshot (PNG, JPEG, or WebP) *",
    verifyOcrUploadHint:
      "Text is extracted on the server, messenger UI chrome is cleaned, and sensitive numbers (OTP, phone, Aadhaar) are redacted before analysis.",
    verifyOcrSubmitBtn: "Scan & Verify Screenshot",
    verifyOcrScanningBtn: "Scanning & Verifying...",
    verifyOcrLangWarning:
      "The active OCR engine only reports English recognizers on this host. Telugu or Hindi script screenshots may lose accuracy—install Tesseract with tel/hin packs or paste the message text directly.",
    verifyOcrExtractedTitle: "Extracted Screenshot Text (Privacy-Redacted)",
    verifyOcrShowRaw: "Show raw OCR text",
    verifyOcrHideRaw: "Hide raw OCR text",
    verifyOcrPrivacyNote:
      "Images are processed transiently in memory without disk storage and returned text is PII-redacted.",
    verifyRiskScoreTitle: "Risk Indicator Score",
    verifyRiskScoreNote:
      "Additive rule/signal risk index (0–100), not a statistical probability of fraud.",
    verifyConfidenceLabel: "Confidence",
    verifyBasisTitle: "Verdict Basis",
    verifyRiskBreakdownTitle: "Risk Breakdown",
    verifyUrlRisk: "URL Risk",
    verifyPhraseRisk: "Phrase Risk",
    verifyClaimRisk: "Claim Risk",
    verifyClassifierRisk: "Classifier Risk",
    verifyAnalyzedTextTitle: "Highlighted Analyzed Message",
    verifyClaimChecksTitle: "Claim Verification Checks",
    verifyAllUrlsTitle: "Detected URLs & Trust Status",
    verifyClassifierTitle: "R2 Naive Bayes Risk Assessment",
    verifyUnknownAlertTitle: "Insufficient Evidence — Do Not Assume Genuine",
    verifyUnknownAlertBody:
      "No verified official record confirmed this message. Check directly on official .gov.in portals or at your local Grama/Ward Sachivalayam or bank branch before acting.",
    verifyChannelWhatsapp: "WhatsApp",
    verifyChannelTelegram: "Telegram",
    verifyChannelOcr: "Screenshot / OCR Text",
    verifyChannelWebPaste: "SMS / Web Forward",
    verifyChannelOther: "Other",
    verifyFormatsLabel: "Formats",
    verifyMaxSizeLabel: "Max",
    verifyLanguagesLabel: "Languages",
    verifyChromeRemovedLabel: "UI chrome removed",
    verifyRepairsLabel: "Repairs",
    verifyTopRiskTermsLabel: "Top risk terms",
    verifyErrorNetworkTitle: "Network error",
    verifyErrorMessageFailed: "Unable to complete message verification.",
    verifyErrorMessageUnreachable: "Unable to reach the message verification service.",
    verifyErrorOcrStatusFailed: "Unable to check OCR capability status.",
    verifyErrorOcrStatusUnreachable: "Unable to reach OCR capability service.",
    verifyErrorScreenshotFailed: "Unable to verify screenshot.",
    verifyErrorScreenshotUnreachable: "Unable to reach the screenshot verification service.",
    verifyErrorFileRead: "Could not read selected image file.",
    verifyProcessingText: "Checking message against official schemes, URLs, and scam indicators...",
    verifyProcessingOcr: "Extracting screenshot text with OCR and verifying against official schemes...",
    verifyNoOfficialSourcesNote:
      "UNVERIFIED: No official government portal or verified scheme source matched this message. Never fabricate or assume genuineness without checking a .gov.in website directly.",
    verifySourceAuthorityLabel: "Authority",
    verifySourceAccessedLabel: "Accessed",
    verifySourcePartialNote:
      "One or more matched schemes are PARTIALLY_VERIFIED with pending NEEDS_REVIEW rules. Confirm final terms directly on the linked official portal.",
    verdicts: {
      LIKELY_GENUINE: "Likely Genuine (Official Match)",
      MISLEADING: "Misleading Claims Detected",
      LIKELY_FAKE: "Likely Fake / Scam Pattern",
      UNKNOWN_NEEDS_REVIEW: "Unverified — Needs Official Check",
    },
    assistantTitle: "SchemeProof AI Assistant",
    assistantSubtitle:
      "Ask questions about registered government schemes, benefits, required documents, and rules. Answers stay strictly grounded in verified records, and eligibility decisions always route to the deterministic checker.",
    assistantPrivacyNote:
      "Privacy notice: Do not enter Aadhaar, PAN, bank account numbers, phone numbers, or personal tax details here.",
    assistantPlaceholder: "Ask about a scheme's benefits, documents, or verified rules...",
    assistantAskBtn: "Ask Assistant",
    assistantThinkingBtn: "Checking records...",
    explainerTitle: "Plain-Language Scheme Explanation",
    explainerSubtitle:
      "Generate a citizen-friendly summary from database records, clearly separating VERIFIED requirements from items marked NEEDS_REVIEW.",
    explainFocusLabel: "Explanation Focus",
    explainBtn: "Explain in Simple Language",
    explainingBtn: "Generating...",
    loginTitle: "Sign In to SchemeProof AI",
    loginSubtitle:
      "Sign in with your username or email. Sessions use HttpOnly cookies with backend RBAC.",
    registerTitle: "Create Citizen Account",
    registerSubtitle:
      "Self-service registration creates a standard CITIZEN account secured with salted scrypt password hashing.",
    usernameLabel: "Username *",
    emailLabel: "Email Address *",
    fullNameLabel: "Full Name (Optional)",
    identifierLabel: "Username or Email *",
    passwordLabel: "Password *",
    passwordHint:
      "Minimum 10 characters including at least 1 uppercase letter, 1 lowercase letter, and 1 number.",
    signInBtn: "Sign In",
    registerBtn: "Register Citizen Account",
    signingInPrompt: "Already have an account?",
    createAccountPrompt: "Need a citizen account?",
    adminTitle: "Admin Governance & Audit Console",
    adminSubtitle:
      "Role-restricted (ADMIN) scheme verification governance, account status management, and sanitized audit logs.",
    adminRefreshBtn: "Refresh",
    adminTotalUsers: "Total Registered Users",
    adminActiveAccounts: "Active Accounts",
    adminCatalogSchemes: "Catalog Schemes",
    adminAuditEvents: "Audit Events Recorded",
    adminUpdateSchemeTitle: "Update Scheme Verification Status",
    adminUsersTitle: "User Accounts",
    adminAuditLogsTitle: "Recent Admin Audit Logs",
    adminAuthRequiredTitle: "Authentication required (HTTP 401)",
    adminForbiddenTitle: "Access denied by Backend RBAC (HTTP 403)",
    voiceHeading: "Multilingual Audio Summary (English · తెలుగు · हिन्दी)",
    voiceListenBtn: "Listen",
    voiceReplayBtn: "Replay",
    voiceRestartBtn: "Restart",
    voiceStopBtn: "Stop",
    voiceShowTextBtn: "Read Summary Text",
    voiceHideTextBtn: "Hide Summary Text",
    onboardingTitle: "Welcome to SchemeProof AI — Quick Guide",
    onboardingBackBtn: "Back",
    onboardingSkipBtn: "Skip",
    onboardingNextBtn: "Next",
    onboardingFinishBtn: "Finish",
    onboardingStepLabel: "Step",
    r2EvalLinkTitle: "R2 Model Evaluation Dashboard",
    r2EvalLinkSubtitle:
      "Inspect real measured held-out accuracy, precision, recall, Macro F1, confusion matrix, dataset provenance, and leakage checks.",
    r2EvalLinkBtn: "View R2 Metrics",
    r2EvalTitle: "R2 Fake Detection Evaluation Dashboard",
    r2EvalSubtitle:
      "Honest, reproducible stratified 80/20 held-out metrics loaded directly from backend/docs/r2_evaluation_metrics.json (never hardcoded).",
    r2EvalLiveAnalyzeTitle: "Analyze a Message Live",
    r2EvalLiveAnalyzeSubtitle:
      "Test any English, Telugu, or Hindi message or screenshot below to inspect its verdict, confidence, suspicious highlights, and explanation.",
    r2EvalLoading: "Loading measured R2 evaluation metrics...",
    r2EvalErrorTitle: "Evaluation Metrics Unavailable",
    r2EvalErrorBody:
      "Could not load persisted R2 metrics from the backend. Ensure the API is running and r2_evaluation_metrics.json has been generated.",
    r2EvalDatasetVersionLabel: "Dataset Version",
    r2EvalEvaluatedAtLabel: "Evaluated At (UTC)",
    r2EvalTotalSamplesLabel: "Total Samples",
    r2EvalSplitLabel: "Train / Test Split",
    r2EvalSchemesLabel: "Schemes Covered",
    r2EvalLeakageTitle: "Leakage & Duplicate Checks",
    r2EvalLeakagePass: "Zero overlaps detected across train/test splits",
    r2EvalAccuracyLabel: "Accuracy",
    r2EvalMacroPrecisionLabel: "Macro Precision",
    r2EvalMacroRecallLabel: "Macro Recall",
    r2EvalMacroF1Label: "Macro F1",
    r2EvalFakePrecisionLabel: "FAKE Precision",
    r2EvalFakeRecallLabel: "FAKE Recall",
    r2EvalLatencyLabel: "Avg Latency",
    r2EvalPerClassTitle: "Per-Class Precision, Recall & F1",
    r2EvalConfusionTitle: "Held-Out Confusion Matrix",
    r2EvalConfusionNote: "Rows = True label · Columns = Predicted label",
    r2EvalProvenanceTitle: "Dataset Provenance Breakdown",
    r2EvalLanguageTitle: "Language × Label Distribution",
    r2EvalCvTitle: "Stratified 5-Fold Cross-Validation",
    r2EvalHonestyTitle: "Synthetic & Provenance Disclosure",
    verifyEvidenceTitle: "Evidence Transparency",
    verifyDetectedEvidenceLabel: "Detected Evidence",
    verifyInferredRiskLabel: "Inferred Risk & Advisory Signal",
    verifyMissingEvidenceLabel: "Missing / Unverified Evidence",
    verifyUncertaintyLabel: "Uncertainty & Caveats",
    verifyScoreInterpretationLabel: "How to Read Scores",
    r2EvalCalibrationTitle: "Probability Calibration Comparison (Held-Out Test)",
    r2EvalBrierLabel: "Brier Score (lower is better)",
    r2EvalEceLabel: "ECE (lower is better)",
    r2EvalTempLabel: "Temperature",
    r2EvalDeltaTitle: "Pre-Upgrade Baseline vs Post-Upgrade Held-Out Comparison",
    r2EvalPerLangMetricsTitle: "Per-Language Held-Out Performance",
    r2EvalLowSupportTag: "Small sample — interpret cautiously",
    r2EvalControlledBannerTitle: "Controlled Benchmark ≠ Real-World Accuracy",
    r2EvalViewIndep: "v3.0.0 Independent Test (Unseen)",
    r2EvalViewGroupTest: "v3.0.0 Group-Held-Out Test",
    r2EvalViewBaselineV2: "v2.0.0 Preserved Baseline",
    r2EvalSyntheticPctLabel: "Synthetic Share",
    r2EvalSplitMethodTitle: "Split Methodology & Anti-Leakage",
    r2EvalFpLabel: "Genuine FP",
    r2EvalFnLabel: "Fake FN",
    r2EvalCi95Label: "95% Bootstrap CI",
    r2EvalRobustnessTitle: "Robustness & Wording-Invariance Audit",
    r2EvalInvarianceLabel: "Harmless-wording invariance",
    r2EvalV2AuditTitle: "Phase 1 Audit of Preserved v2.0.0 Dataset",
    r2EvalRuntimeCardTitle: "Live Production API Runtime vs. Offline Benchmark",
    r2EvalLiveApiBadge: "LIVE API",
    r2EvalOfflineOnlyBadge: "OFFLINE ONLY",
    r2EvalColClass: "Class",
    r2EvalColSupport: "Support",
    r2EvalColPrecision: "Precision",
    r2EvalColRecall: "Recall",
    r2EvalColF1: "F1",
    r2EvalColTruePred: "True \\ Pred",
    r2EvalColModel: "Model",
    r2EvalColFolds: "Folds",
    r2EvalColMeanAcc: "Mean Accuracy (± SD)",
    r2EvalColMeanF1: "Mean Macro F1 (± SD)",
    r2EvalProvOfficial: "Verified Official Excerpt",
    r2EvalProvManual: "Manually Authored Advisory",
    r2EvalProvSynthetic: "Synthetic Adversarial Case",
    r2EvalCorrectLabel: "Correct",
    r2EvalSeedLabel: "Seed",
    r2EvalNearDupLabel: "Near-Duplicates (>=0.80 cross-split)",
    r2EvalTemplateOverlapLabel: "Template Overlaps (URL/num masked)",
    navAlerts: "Fraud Alerts",
    alertsTitle: "Real-Time Fraud Alert Dashboard",
    alertsSubtitle:
      "Track emerging scam domains, tactics, and anonymized citizen reports. Pending reports are never counted as confirmed scams until admin review.",
    alertsReportTitle: "Report a Suspicious Scheme Message",
    alertsReportBtn: "Analyze & Submit Anonymously",
    alertsConfirmedLabel: "Confirmed Scam Alerts",
    alertsPendingLabel: "Pending Review",
    alertsNeedsInfoLabel: "Needs More Info",
    alertsDismissedLabel: "Dismissed",
    alertsDomainsTitle: "Top Reported Suspicious Domains",
    alertsPatternsTitle: "Top Detected Scam Tactics",
    alertsEmptyConfirmed:
      "No admin-confirmed scam alerts yet. Submit a suspicious forward below to add a redacted report for review.",
    recTitle: "Personalized Scheme Discovery",
    recSubtitle:
      "Enter optional basic details (never Aadhaar, phone, or OTP). Recommendations run deterministically against official rules.",
    recFindBtn: "Find Matching Schemes",
    recSavedOnlyLabel: "Saved Bookmarks Only",
    recCompareTitle: "Side-by-Side Scheme Comparison",
    recBookmarkBtn: "Bookmark",
    recBookmarkedBtn: "Saved",
    recCompareBtn: "Compare",
    recClearCompareBtn: "Clear Comparison",
    adminMonitoringTitle: "Runtime Monitoring & System Health",
    adminExportBtn: "Export Governance Report (JSON)",
    adminFraudQueueTitle: "Reported Scam Moderation Queue",
    adminSourceFreshnessTitle: "Official Source Registry & Freshness",
    navAccount: "My Account",
    voicePauseBtn: "Pause",
    voiceResumeBtn: "Resume",
    applicationProcessTitle: "How to Apply (Official Process)",
    applyOfficialPortalBtn: "Open Official Application Portal",
    alternativesTitle: "Alternative Schemes to Consider",
    alternativesSubtitle:
      "Based on the details you entered, these active schemes may be worth checking instead.",
    printSummaryBtn: "Print Summary",
    downloadSummaryBtn: "Download Summary (.txt)",
    saveResultBtn: "Save to My Account",
    resultSavedMsg: "Sanitized summary saved to your account history.",
    ruleSummaryPassed: "Passed",
    ruleSummaryFailed: "Failed",
    ruleSummaryMissing: "Missing",
    ruleSummaryReview: "Needs Review",
    accountTitle: "Citizen Account & Privacy",
    accountSubtitle:
      "Manage your display name, saved schemes, and sanitized eligibility history. You can delete all saved data at any time.",
    accountDeleteAllBtn: "Delete All Saved Data",
    adminCreateSchemeTitle: "Create New Scheme",
    adminSecurityLogsTitle: "Security & Authentication Audit Logs",
    adminDeactivateSchemeBtn: "Deactivate",
    voiceNativeBadge: "Native Voice",
    voiceFallbackBadge: "Fallback Voice + Transcript",
    voiceTranscriptBadge: "Transcript Mode",
    voiceLangGroupLabel: "Audio voice language",
    voiceDefaultHint: "Browser-native speech synthesis (no paid external APIs).",
    alertsChannelLabel: "Channel",
    alertsNoDomainsText: "No suspicious domains reported yet.",
    alertsNoPatternsText: "No scam tactic reports recorded yet.",
    alertsTooShortTitle: "Message too short",
    alertsTooShortBody: "Please enter at least 10 characters to analyze and report.",
    alertsSubmitFailedTitle: "Submission failed",
    alertsNetworkErrorTitle: "Network error",
    alertsNetworkErrorBody: "Could not reach the fraud reporting endpoint.",
    alertsLoadError: "Unable to load fraud alert trends.",
    alertsSpeakTitle: "Listen to Fraud Alert Summary",
    recHideFormBtn: "Hide Profile Form",
    recSkipStepBtn: "Skip step",
    recOptionalHint: "All fields are optional and skippable",
    recPrivacyNote:
      "Income, category, disability, and housing are optional and used only in-memory to filter relevant welfare rules. We never ask for Aadhaar, PAN, phone numbers, or bank details here.",
    recStep1Title: "Location & Basics",
    recStep2Title: "Work, Study & Family",
    recStep3Title: "Economic Details (Optional)",
    recStep4Title: "Review & Evaluate",
    recReviewTitle: "Review your answers before evaluation",
    recReviewEmpty:
      "No optional details entered — evaluating all schemes neutrally without assumptions.",
    recEditBtn: "Edit",
    recErrorTitle: "Recommendation Error",
    recExcludedSummary: "excluded scheme(s)",
    resultSavedShort: "Saved",
    resultSignInToSave: "Sign in to save sanitized eligibility summaries to your account.",
    resultSaveError: "Unable to save this summary right now.",
    accountProfileTitle: "Profile Information",
    accountSaveProfileBtn: "Save Profile",
    accountBookmarksTitle: "Saved Bookmarks",
    accountHistoryTitle: "Saved Eligibility Summaries",
    accountHistoryNote:
      "Only outcomes, summaries, and missing field names are stored — never raw personal inputs.",
    accountRemoveBtn: "Remove",
    accountDeleteBtn: "Delete",
    accountLoadingText: "Loading your account and privacy controls...",
    accountSignInPrompt:
      "Please sign in to manage your saved schemes and sanitized eligibility history.",
    accountEmptyBookmarks:
      "No schemes bookmarked yet. Visit Schemes to bookmark schemes to your account.",
    accountEmptyHistory:
      "No saved eligibility assessments yet. Run any scheme eligibility checker and click Save.",
  },
  te: {
    navHome: "హోమ్",
    navSchemes: "పథకాలు చూడండి",
    navVerify: "సందేశ తనిఖీ",
    navAssistant: "AI సహాయకుడు",
    navLogin: "సైన్ ఇన్",
    navRegister: "నమోదు",
    navAdmin: "అడ్మిన్",
    navLogout: "సైన్ అవుట్",
    navGuide: "మార్గదర్శి",
    skipToMain: "ప్రధాన విషయానికి వెళ్ళండి",
    languageLabel: "భాష",
    tagline: "Discover. Verify. Qualify. Empower.",
    footerDisclaimer:
      "ఇది సమాచార మరియు నిర్ధారిత తనిఖీ సాధనం మాత్రమే. అర్హత ఫలితాలు అధికారిక ప్రభుత్వ ఆధారాలపై ఆధారపడి ఉంటాయి; ఇవి ప్రభుత్వ ఆమోదానికి లేదా ప్రయోజన మంజూరుకు హామీ ఇవ్వవు.",
    heroTitle: "అధికారిక ప్రభుత్వ ఆధారాలతో పథకాల అర్హత నిర్ధారణ.",
    heroSubtitle:
      "కేంద్ర మరియు రాష్ట్ర సంక్షేమ పథకాలను అధికారిక మూలాలు, ధృవీకరణ స్థితి, ఫార్వర్డ్ సందేశ తనిఖీ మరియు నిబంధనల వారీగా స్పష్టమైన అర్హత తనిఖీలతో పరిశీలించండి.",
    exploreSchemes: "పథకాలను చూడండి",
    verifyMessageBtn: "సందేశం నిజమేనా తనిఖీ చేయండి",
    askAssistantBtn: "AI సహాయకుడిని అడగండి",
    howItWorksBtn: "ధృవీకరణ విధానం",
    howItWorksTitle: "ధృవీకరణ విధానం ఎలా పనిచేస్తుంది",
    step1Title: "1. అధికారిక ప్రభుత్వ మూలాలు",
    step1Body:
      "ప్రతి పథకం మరియు నిబంధనకు అధికారిక .gov.in పోర్టల్స్, మార్గదర్శకాలు లేదా ప్రభుత్వ ఉత్తర్వుల (G.O.) వివరాలు మరియు తేదీలు ఉంటాయి.",
    step2Title: "2. నిర్ధారిత పైథాన్ ఇంజిన్",
    step2Body:
      "అర్హతను కచ్చితమైన పైథాన్ నియమాలతో మాత్రమే నిర్ణయిస్తాము. NEEDS_REVIEW నియమాలు ఉన్న పథకాలకు తప్పుడు ELIGIBLE ఫలితం చూపము.",
    step3Title: "3. స్పష్టమైన వివరణలు మరియు వాయిస్",
    step3Body:
      "ప్రతి నిబంధన పాస్/ఫెయిల్ కారణాలు, లోపించిన వివరాలు, విరుద్ధ సమాచారం, తెలుగు వాయిస్ మరియు అధికారిక లింకులను స్పష్టంగా చూడండి.",
    systemStatus: "సిస్టమ్ స్థితి",
    statusApi: "API",
    statusDatabase: "డేటాబేస్",
    statusAssistant: "AI సహాయకుడు",
    statusUp: "అందుబాటులో ఉంది",
    statusDown: "నిలిచిపోయింది",
    statusRunningFallback: "పనిచేస్తోంది (ఆఫ్‌లైన్ గ్రౌండెడ్ మోడ్)",
    statusRunningAi: "పనిచేస్తోంది (AI + సురక్షిత ఫాల్‌బ్యాక్)",
    statusUnavailable: "అందుబాటులో లేదు",
    categoriesTitle: "పథకాల వర్గాలు",
    featuredSchemesTitle: "నమోదైన ప్రభుత్వ పథకాలు",
    viewAllSchemes: "అన్ని పథకాలు",
    schemeCountOne: "పథకం",
    schemeCountMany: "పథకాలు",
    discoverTitle: "ప్రభుత్వ పథకాలను అన్వేషించండి",
    discoverSubtitle:
      "కేంద్ర మరియు రాష్ట్ర పథకాలను శోధించండి. ప్రతి అర్హత నిబంధన అధికారిక ప్రభుత్వ మూలంతో అనుసంధానించబడి ఉంటుంది.",
    filterSearchLabel: "పథకాలను వెతకండి",
    filterSearchPlaceholder: "ఉదా: PM-KISAN, స్కాలర్‌షిప్, కిసాన్",
    filterCategoryLabel: "వర్గం",
    filterAllCategories: "అన్ని వర్గాలు",
    filterLevelLabel: "ప్రభుత్వ స్థాయి",
    filterAllLevels: "కేంద్రం & రాష్ట్రం",
    filterCentral: "కేంద్ర పథకం",
    filterState: "రాష్ట్ర పథకం",
    filterVerificationLabel: "ధృవీకరణ స్థితి",
    filterAllStatuses: "అన్ని స్థితులు",
    filterStateCodeLabel: "రాష్ట్ర కోడ్ (ఐచ్ఛికం)",
    filterApplyBtn: "ఫిల్టర్ వర్తించండి",
    filterClearBtn: "క్లియర్ చేయండి",
    schemesCountSummary: "సరిపోలిన ప్రభుత్వ పథకాలు",
    paginationPrev: "మునుపటి",
    paginationNext: "తదుపరి",
    noSchemesTitle: "సరిపోయే పథకాలు కనపడలేదు",
    noSchemesBody: "అన్ని నమోదైన పథకాలను చూడటానికి దయచేసి ఫిల్టర్లను మార్చండి.",
    verifiedRulesWord: "ధృవీకరించిన నియమాలు",
    needsReviewWord: "పరిశీలన అవసరం",
    sourcesWord: "మూలాలు",
    checkEligibility: "వివరాలు & అర్హత తనిఖీ",
    fallbackNotice:
      "అధికారిక తెలుగు అనువాదం ఇంకా అందుబాటులో లేని చట్టపరమైన నిబంధనలు ఇంగ్లీష్‌లో చూపబడుతున్నాయి.",
    langNoteTitle: "భాషా గమనిక",
    backToSchemes: "పథకాల జాబితాకు తిరిగి వెళ్ళండి",
    lastVerifiedLabel: "చివరిగా ధృవీకరించిన తేదీ",
    officialPortalLabel: "అధికారిక ప్రభుత్వ పోర్టల్",
    benefitSummaryTitle: "పథక ప్రయోజనాలు",
    requiredDocumentsTitle: "అవసరమైన పత్రాలు",
    eligibilityCriteriaTitle: "అర్హత నిబంధనలు",
    officialSourcesTitle: "అధికారిక ప్రభుత్వ మూలాలు",
    mandatoryLabel: "తప్పనిసరి",
    optionalLabel: "ఐచ్ఛికం",
    exclusionLabel: "మినహాయింపు",
    requirementLabel: "నిబంధన",
    verifiedRulesGroup: "ధృవీకరించబడిన నియమాలు",
    pendingRulesGroup: "అధికారిక నిర్ధారణ పెండింగ్‌లో ఉంది",
    pendingRulesNote:
      "NEEDS_REVIEW లేదా OUTDATED గా గుర్తించిన నియమాలు తుది అర్హత నిర్ణయానికి ఉపయోగించబడవు.",
    checkerTitle: "అర్హత తనిఖీ సహాయకుడు (నిర్ధారిత ఇంజిన్)",
    checkerSubtitle:
      'క్రింది ప్రశ్నలు ధృవీకరించబడిన నిబంధనల నుండి రూపొందించబడ్డాయి. తెలియని వివరాలను "తెలియదు / ఇవ్వలేదు" గా వదిలివేయండి.',
    stepByStepMode: "దశల వారీగా",
    allQuestionsMode: "అన్ని ప్రశ్నలు",
    privacySafeguard:
      "గోప్యతా సూచన: ఆధార్, పాన్, బ్యాంక్ ఖాతా లేదా ఫోన్ నంబర్లు వంటి సున్నిత వివరాలను నమోదు చేయవద్దు.",
    questionProgressPrefix: "ప్రశ్న",
    answeredLabel: "సమాధానాలు",
    previousBtn: "వెనుకకు",
    skipNotProvidedBtn: "దాటవేయి",
    nextQuestionBtn: "తదుపరి ప్రశ్న",
    runEligibilityBtn: "అర్హతను తనిఖీ చేయండి",
    evaluatingBtn: "పరిశీలిస్తోంది...",
    resetBtn: "రీసెట్",
    notProvidedOption: "ఇవ్వలేదు / తెలియదు",
    yesOption: "అవును",
    noOption: "కాదు",
    resultHeading: "నిర్ధారిత అర్హత ఫలితం",
    definitiveDecision: "తుది నిర్ధారిత నిర్ణయం",
    nonDefinitiveDecision: "ఇది తుది నిర్ణయం కాదు (మరింత సమాచారం లేదా సమీక్ష అవసరం)",
    schemeBenefitsTitle: "పథక ప్రయోజనాలు",
    missingInfoTitle: "తప్పనిసరిగా కావలసిన వివరాలు",
    conflictsTitle: "విరుద్ధమైన సమాచారం గుర్తించబడింది",
    ruleEvaluationTitle: "నిబంధనల వారీగా ఫలితాలు",
    officialDisclaimerTitle: "అధికారిక ధృవీకరణ గమనిక",
    outcomes: {
      ELIGIBLE: "అర్హత ఉంది (Eligible)",
      POTENTIALLY_ELIGIBLE: "పాక్షిక అర్హత సూచన (Potentially Eligible)",
      NOT_ELIGIBLE: "అర్హత లేదు (Not Eligible)",
      INSUFFICIENT_INFORMATION: "సమాచారం సరిపోలేదు (Insufficient Info)",
      MANUAL_REVIEW: "మాన్యువల్ పరిశీలన అవసరం (Manual Review)",
    },
    verifyTitle: "ఫార్వర్డ్ ప్రభుత్వ పథక సందేశ తనిఖీ",
    verifySubtitle:
      "వాట్సాప్, టెలిగ్రామ్ లేదా SMS లో వచ్చిన పథక సందేశాన్ని ఇక్కడ అతికించండి. అధికారిక .gov.in పోర్టల్స్, మోసపూరిత లింకులు మరియు డేటాబేస్ ఆధారాలతో ఆఫ్‌లైన్ తనిఖీ జరుగుతుంది.",
    verifyMessageLabel: "ఫార్వర్డ్ సందేశ పాఠం *",
    verifyMessagePlaceholder: "సందేశాన్ని ఇక్కడ పేస్ట్ చేయండి (కనీసం 10 అక్షరాలు)...",
    verifyChannelLabel: "సందేశం వచ్చిన మాధ్యమం",
    verifySampleLabel: "ఉదాహరణలను పరీక్షించండి:",
    verifySampleGenuine: "అసలైన PM-KISAN ప్రకటన",
    verifySampleScam: "నకిలీ UPI ఫీజు మోసం",
    verifySampleMisleading: "తప్పుదారి పట్టించే సందేశం",
    verifySubmitBtn: "సందేశాన్ని తనిఖీ చేయండి",
    verifyCheckingBtn: "తనిఖీ చేస్తోంది...",
    verifyVerdictHeading: "తనిఖీ తీర్పు",
    verifyHighlightedTerms: "గుర్తించబడిన ప్రమాదకర పదాలు",
    verifySuspiciousUrls: "అనుమానాస్పద / అనధికారిక లింకులు",
    verifyIndicatorsTitle: "గుర్తించిన సంకేతాలు",
    verifyOfficialSourcesTitle: "సరిచూసుకోవడానికి అధికారిక మూలాలు",
    verifyRecommendedActions: "పౌరులకు సూచనలు",
    verifyTabText: "సందేశాన్ని పేస్ట్ చేయండి",
    verifyTabScreenshot: "స్క్రీన్‌షాట్ అప్‌లోడ్ (OCR)",
    verifyOcrStatusTitle: "OCR అందుబాటు స్థితి",
    verifyOcrReady: "స్థానిక OCR ఇంజిన్ సిద్ధంగా ఉంది",
    verifyOcrUnavailable: "సర్వర్‌లో OCR ఇంజిన్ అందుబాటులో లేదు",
    verifyOcrLoading: "OCR స్థితి పరిశీలిస్తోంది...",
    verifyOcrUploadLabel: "పథక స్క్రీన్‌షాట్‌ను అప్‌లోడ్ చేయండి (PNG, JPEG, WebP) *",
    verifyOcrUploadHint:
      "స్క్రీన్‌షాట్ నుండి టెక్స్ట్ సర్వర్‌లో సేకరించబడుతుంది, UI చాట్ భాగాలు తొలగించబడతాయి మరియు OTP/ఫోన్/ఆధార్ సంఖ్యలు దాచబడతాయి.",
    verifyOcrSubmitBtn: "స్క్రీన్‌షాట్ స్కాన్ & తనిఖీ",
    verifyOcrScanningBtn: "స్కాన్ చేస్తోంది...",
    verifyOcrLangWarning:
      "ఈ సర్వర్‌లో ప్రస్తుత OCR ఇంజిన్‌కు కేవలం ఇంగ్లీష్ భాషా ప్యాక్‌లు మాత్రమే ఉన్నాయి. తెలుగు స్క్రిప్ట్ స్క్రీన్‌షాట్‌ల కోసం Tesseract (tel) ఇన్‌స్టాల్ చేయండి లేదా టెక్స్ట్‌ను నేరుగా పేస్ట్ చేయండి.",
    verifyOcrExtractedTitle: "స్క్రీన్‌షాట్ నుండి తీసిన టెక్స్ట్ (గోప్యతతో దాచబడినది)",
    verifyOcrShowRaw: "మూల OCR టెక్స్ట్ చూపండి",
    verifyOcrHideRaw: "మూల OCR టెక్స్ట్ దాచండి",
    verifyOcrPrivacyNote:
      "చిత్రాలు తాత్కాలికంగా మెమరీలోనే పరిశీలించబడతాయి; వ్యక్తిగత సంఖ్యలు దాచబడతాయి.",
    verifyRiskScoreTitle: "ప్రమాద సూచిక స్కోర్",
    verifyRiskScoreNote:
      "ఇది సంకేతాల ఆధారిత రిస్క్ సూచిక (0–100) మాత్రమే, మోసం సంభావ్యత కాదు.",
    verifyConfidenceLabel: "విశ్వసనీయత",
    verifyBasisTitle: "తీర్పు ఆధారం",
    verifyRiskBreakdownTitle: "రిస్క్ విభజన",
    verifyUrlRisk: "URL రిస్క్",
    verifyPhraseRisk: "పదబంధ రిస్క్",
    verifyClaimRisk: "దావా రిస్క్",
    verifyClassifierRisk: "క్లాసిఫైయర్ రిస్క్",
    verifyAnalyzedTextTitle: "గుర్తించిన పదాలతో సందేశ విశ్లేషణ",
    verifyClaimChecksTitle: "దావా నిర్ధారణ తనిఖీలు",
    verifyAllUrlsTitle: "గుర్తించిన లింకులు & నమ్మక స్థితి",
    verifyClassifierTitle: "R2 Naive Bayes రిస్క్ విశ్లేషణ",
    verifyUnknownAlertTitle: "తగినంత సాక్ష్యం లేదు — నిజమని భావించకండి",
    verifyUnknownAlertBody:
      "ఈ సందేశాన్ని ఏ అధికారిక రికార్డు నిర్ధారించలేదు. నిర్ణయం తీసుకునే ముందు అధికారిక .gov.in పోర్టల్స్ లేదా మీ గ్రామ/వార్డు సచివాలయం/బ్యాంక్ శాఖలో సరిచూసుకోండి.",
    verifyChannelWhatsapp: "వాట్సాప్ (WhatsApp)",
    verifyChannelTelegram: "టెలిగ్రామ్ (Telegram)",
    verifyChannelOcr: "స్క్రీన్‌షాట్ / OCR టెక్స్ట్",
    verifyChannelWebPaste: "SMS / వెబ్ ఫార్వర్డ్",
    verifyChannelOther: "ఇతరము",
    verifyFormatsLabel: "ఫార్మాట్‌లు",
    verifyMaxSizeLabel: "గరిష్ట పరిమాణం",
    verifyLanguagesLabel: "భాషలు",
    verifyChromeRemovedLabel: "తొలగించిన UI భాగాలు",
    verifyRepairsLabel: "సరిచేత పనులు",
    verifyTopRiskTermsLabel: "ప్రధాన ప్రమాద పదాలు",
    verifyErrorNetworkTitle: "నెట్‌వర్క్ లోపం",
    verifyErrorMessageFailed: "సందేశ తనిఖీ పూర్తికాలేదు.",
    verifyErrorMessageUnreachable: "సందేశ తనిఖీ సేవను చేరుకోలేకపోయాము.",
    verifyErrorOcrStatusFailed: "OCR స్థితిని తెలుసుకోలేకపోయాము.",
    verifyErrorOcrStatusUnreachable: "OCR స్థితి సేవ అందుబాటులో లేదు.",
    verifyErrorScreenshotFailed: "స్క్రీన్‌షాట్ తనిఖీ విఫలమైంది.",
    verifyErrorScreenshotUnreachable: "స్క్రీన్‌షాట్ తనిఖీ సేవను చేరుకోలేకపోయాము.",
    verifyErrorFileRead: "ఎంచుకున్న చిత్రం ఫైల్‌ను చదవలేకపోయాము.",
    verifyProcessingText: "అధికారిక పథకాలు, లింకులు మరియు మోస సంకేతాలతో సందేశాన్ని పరిశీలిస్తోంది...",
    verifyProcessingOcr: "OCR ద్వారా స్క్రీన్‌షాట్ టెక్స్ట్ సేకరించి అధికారిక పథకాలతో తనిఖీ చేస్తోంది...",
    verifyNoOfficialSourcesNote:
      "UNVERIFIED: ఈ సందేశానికి ఏ అధికారిక ప్రభుత్వ పోర్టల్ లేదా ధృవీకరించబడిన మూలం సరిపోలలేదు. నేరుగా .gov.in వెబ్‌సైట్‌లో నిర్ధారించుకోండి.",
    verifySourceAuthorityLabel: "అధికారం",
    verifySourceAccessedLabel: "పరిశీలించిన తేదీ",
    verifySourcePartialNote:
      "సరిపోలిన కొన్ని పథకాలు PARTIALLY_VERIFIED స్థితిలో (NEEDS_REVIEW నియమాలతో) ఉన్నాయి. తుది వివరాలను అధికారిక పోర్టల్‌లో సరిచూసుకోండి.",
    verdicts: {
      LIKELY_GENUINE: "నిజమైనదిగా సూచన (అధికారిక సరిపోలిక)",
      MISLEADING: "తప్పుదారి పట్టించే వాదనలు ఉన్నాయి",
      LIKELY_FAKE: "నకిలీ / మోసపూరిత సందేశం కావచ్చు",
      UNKNOWN_NEEDS_REVIEW: "నిర్ధారించబడలేదు — అధికారిక తనిఖీ అవసరం",
    },
    assistantTitle: "SchemeProof AI సహాయకుడు",
    assistantSubtitle:
      "నమోదైన ప్రభుత్వ పథకాలు, ప్రయోజనాలు, పత్రాలు మరియు నిబంధనల గురించి అడగండి. సమాధానాలు ధృవీకరించబడిన రికార్డుల ఆధారంగా మాత్రమే ఉంటాయి.",
    assistantPrivacyNote:
      "గోప్యతా గమనిక: ఆధార్, పాన్, బ్యాంక్ ఖాతా నంబర్లు లేదా ఫోన్ నంబర్లు నమోదు చేయవద్దు.",
    assistantPlaceholder: "పథకం ప్రయోజనాలు, పత్రాలు లేదా నియమాల గురించి అడగండి...",
    assistantAskBtn: "ప్రశ్న అడగండి",
    assistantThinkingBtn: "రికార్డులు పరిశీలిస్తోంది...",
    explainerTitle: "సరళమైన పథక వివరణ",
    explainerSubtitle:
      "డేటాబేస్ రికార్డుల ఆధారంగా ధృవీకరించిన నిబంధనలు మరియు NEEDS_REVIEW అంశాలను స్పష్టంగా చూడండి.",
    explainFocusLabel: "వివరణ అంశం",
    explainBtn: "సరళమైన వివరణ చూడండి",
    explainingBtn: "సిద్ధమవుతోంది...",
    loginTitle: "SchemeProof AI లోకి సైన్ ఇన్ చేయండి",
    loginSubtitle: "మీ యూజర్‌నేమ్ లేదా ఇమెయిల్‌తో సురక్షితంగా సైన్ ఇన్ చేయండి.",
    registerTitle: "పౌర ఖాతా నమోదు (Register)",
    registerSubtitle: "సెల్ఫ్-సర్వీస్ ద్వారా సురక్షిత CITIZEN ఖాతా సృష్టించబడుతుంది.",
    usernameLabel: "యూజర్‌నేమ్ *",
    emailLabel: "ఇమెయిల్ చిరునామా *",
    fullNameLabel: "పూర్తి పేరు (ఐచ్ఛికం)",
    identifierLabel: "యూజర్‌నేమ్ లేదా ఇమెయిల్ *",
    passwordLabel: "పాస్‌వర్డ్ *",
    passwordHint:
      "కనీసం 10 అక్షరాలు: కనీసం ఒక పెద్ద అక్షరం, ఒక చిన్న అక్షరం మరియు ఒక సంఖ్య ఉండాలి.",
    signInBtn: "సైన్ ఇన్",
    registerBtn: "పౌర ఖాతాను నమోదు చేయండి",
    signingInPrompt: "ఇప్పటికే ఖాతా ఉందా?",
    createAccountPrompt: "కొత్త పౌర ఖాతా కావాలా?",
    adminTitle: "అడ్మిన్ పాలన మరియు ఆడిట్ కన్సోల్",
    adminSubtitle:
      "ADMIN అనుమతి గల పథకాల ధృవీకరణ నిర్వహణ, ఖాతాల స్థితి మరియు ఆడిట్ లాగ్‌లు.",
    adminRefreshBtn: "రిఫ్రెష్",
    adminTotalUsers: "మొత్తం నమోదైన వినియోగదారులు",
    adminActiveAccounts: "యాక్టివ్ ఖాతాలు",
    adminCatalogSchemes: "నమోదైన పథకాలు",
    adminAuditEvents: "ఆడిట్ లాగ్ సంఘటనలు",
    adminUpdateSchemeTitle: "పథకం ధృవీకరణ స్థితిని నవీకరించండి",
    adminUsersTitle: "వినియోగదారు ఖాతాలు",
    adminAuditLogsTitle: "ఇటీవలి అడ్మిన్ ఆడిట్ లాగ్‌లు",
    adminAuthRequiredTitle: "సైన్ ఇన్ అవసరం (HTTP 401)",
    adminForbiddenTitle: "బ్యాకెండ్ RBAC ద్వారా అనుమతి నిరాకరించబడింది (HTTP 403)",
    voiceHeading: "బహుభాషా వాయిస్ సారాంశం (English · తెలుగు · हिन्दी)",
    voiceListenBtn: "వినండి",
    voiceReplayBtn: "మళ్లీ వినండి",
    voiceRestartBtn: "మొదటి నుండి వినండి",
    voiceStopBtn: "ఆపండి",
    voiceShowTextBtn: "వచనాన్ని చదవండి",
    voiceHideTextBtn: "వచనాన్ని దాచండి",
    onboardingTitle: "SchemeProof AI కి స్వాగతం — త్వరిత మార్గదర్శి",
    onboardingBackBtn: "వెనుకకు",
    onboardingSkipBtn: "దాటవేయి",
    onboardingNextBtn: "తదుపరి",
    onboardingFinishBtn: "పూర్తయింది",
    onboardingStepLabel: "దశ",
    r2EvalLinkTitle: "R2 మోడల్ మూల్యాంకన డ్యాష్‌బోర్డ్",
    r2EvalLinkSubtitle:
      "నిజంగా కొలిచిన ఖచ్చితత్వం, ప్రెసిషన్, రీకాల్, Macro F1, కన్ఫ్యూజన్ మ్యాట్రిక్స్, డేటాసెట్ మూలం మరియు లీకేజ్ తనిఖీలను చూడండి.",
    r2EvalLinkBtn: "R2 ఫలితాలు చూడండి",
    r2EvalTitle: "R2 నకిలీ గుర్తింపు మూల్యాంకన డ్యాష్‌బోర్డ్",
    r2EvalSubtitle:
      "backend/docs/r2_evaluation_metrics.json నుండి నేరుగా లోడ్ చేయబడిన నిజమైన 80/20 హెల్డ్-అవుట్ మెట్రిక్స్.",
    r2EvalLiveAnalyzeTitle: "సందేశాన్ని ప్రత్యక్షంగా విశ్లేషించండి",
    r2EvalLiveAnalyzeSubtitle:
      "వర్గీకరణ, విశ్వసనీయత, అనుమానాస్పద హైలైట్‌లు మరియు వివరణను చూడటానికి ఏదైనా ఇంగ్లీష్, తెలుగు లేదా హిందీ సందేశాన్ని పరీక్షించండి.",
    r2EvalLoading: "కొలిచిన R2 మూల్యాంకన మెట్రిక్స్ లోడ్ అవుతున్నాయి...",
    r2EvalErrorTitle: "మూల్యాంకన మెట్రిక్స్ అందుబాటులో లేవు",
    r2EvalErrorBody:
      "బ్యాకెండ్ నుండి సేవ్ చేసిన R2 మెట్రిక్స్ లోడ్ కాలేదు. API నడుస్తోందో లేదో తనిఖీ చేయండి.",
    r2EvalDatasetVersionLabel: "డేటాసెట్ వెర్షన్",
    r2EvalEvaluatedAtLabel: "మూల్యాంకన సమయం (UTC)",
    r2EvalTotalSamplesLabel: "మొత్తం నమూనాలు",
    r2EvalSplitLabel: "ట్రైన్ / టెస్ట్ విభజన",
    r2EvalSchemesLabel: "కవర్ చేసిన పథకాలు",
    r2EvalLeakageTitle: "లీకేజ్ & డూప్లికేట్ తనిఖీలు",
    r2EvalLeakagePass: "ట్రైన్/టెస్ట్ మధ్య ఎలాంటి ఓవర్‌ల్యాప్ లేదు",
    r2EvalAccuracyLabel: "ఖచ్చితత్వం (Accuracy)",
    r2EvalMacroPrecisionLabel: "Macro Precision",
    r2EvalMacroRecallLabel: "Macro Recall",
    r2EvalMacroF1Label: "Macro F1",
    r2EvalFakePrecisionLabel: "FAKE ప్రెసిషన్",
    r2EvalFakeRecallLabel: "FAKE రీకాల్",
    r2EvalLatencyLabel: "సగటు సమయం",
    r2EvalPerClassTitle: "తరగతి వారీ ప్రెసిషన్, రీకాల్ & F1",
    r2EvalConfusionTitle: "కన్ఫ్యూజన్ మ్యాట్రిక్స్ (Confusion Matrix)",
    r2EvalConfusionNote: "అడ్డు వరుసలు = నిజమైన లేబుల్ · నిలువు వరుసలు = అంచనా లేబుల్",
    r2EvalProvenanceTitle: "డేటాసెట్ మూల వివరాలు",
    r2EvalLanguageTitle: "భాష × లేబుల్ పంపిణీ",
    r2EvalCvTitle: "5-ఫోల్డ్ క్రాస్-వాలిడేషన్",
    r2EvalHonestyTitle: "సింథటిక్ & మూల ప్రకటన",
    verifyEvidenceTitle: "సాక్ష్యాల పారదర్శకత (Evidence Transparency)",
    verifyDetectedEvidenceLabel: "గుర్తించిన సాక్ష్యాలు",
    verifyInferredRiskLabel: "అంచనా ప్రమాదం & సహాయక సూచన",
    verifyMissingEvidenceLabel: "లేని / ధృవీకరించని సాక్ష్యాలు",
    verifyUncertaintyLabel: "అనిశ్చితి & హెచ్చరికలు",
    verifyScoreInterpretationLabel: "స్కోర్‌లను అర్థం చేసుకునే విధానం",
    r2EvalCalibrationTitle: "సంభావ్యత కాలిబ్రేషన్ పోలిక (Held-Out Test)",
    r2EvalBrierLabel: "Brier స్కోరు (తక్కువైతే మంచిది)",
    r2EvalEceLabel: "ECE (తక్కువైతే మంచిది)",
    r2EvalTempLabel: "టెంపరేచర్",
    r2EvalDeltaTitle: "అప్‌గ్రేడ్ ముందు vs తర్వాత పోలిక (Held-Out)",
    r2EvalPerLangMetricsTitle: "భాషల వారీ పనితీరు (Held-Out)",
    r2EvalLowSupportTag: "చిన్న నమూనా — జాగ్రత్తగా అర్థం చేసుకోండి",
    r2EvalControlledBannerTitle: "నియంత్రిత పరీక్ష ≠ నిజ-ప్రపంచ ఖచ్చితత్వం",
    r2EvalViewIndep: "v3.0.0 స్వతంత్ర పరీక్ష (Unseen)",
    r2EvalViewGroupTest: "v3.0.0 గ్రూప్-హెల్డ్-అవుట్ పరీక్ష",
    r2EvalViewBaselineV2: "v2.0.0 పాత బేస్‌లైన్",
    r2EvalSyntheticPctLabel: "సింథటిక్ శాతం",
    r2EvalSplitMethodTitle: "స్ప్లిట్ పద్ధతి & లీకేజ్ నివారణ",
    r2EvalFpLabel: "నిజ FP",
    r2EvalFnLabel: "నకిలీ FN",
    r2EvalCi95Label: "95% Bootstrap CI",
    r2EvalRobustnessTitle: "స్థిరత్వం & పదజాల మార్పు పరీక్ష",
    r2EvalInvarianceLabel: "సాధారణ పదజాల స్థిరత్వం",
    r2EvalV2AuditTitle: "v2.0.0 డేటాసెట్ ఆడిట్ (Phase 1)",
    r2EvalRuntimeCardTitle: "లైవ్ ప్రొడక్షన్ API vs. ఆఫ్‌లైన్ బెంచ్‌మార్క్",
    r2EvalLiveApiBadge: "లైవ్ API",
    r2EvalOfflineOnlyBadge: "ఆఫ్‌లైన్ మాత్రమే",
    r2EvalColClass: "తరగతి",
    r2EvalColSupport: "సంఖ్య",
    r2EvalColPrecision: "ప్రెసిషన్",
    r2EvalColRecall: "రీకాల్",
    r2EvalColF1: "F1",
    r2EvalColTruePred: "నిజం \\ అంచనా",
    r2EvalColModel: "మోడల్",
    r2EvalColFolds: "ఫోల్డ్స్",
    r2EvalColMeanAcc: "సగటు ఖచ్చితత్వం (± SD)",
    r2EvalColMeanF1: "సగటు Macro F1 (± SD)",
    r2EvalProvOfficial: "ధృవీకరించిన అధికారిక సారాంశం",
    r2EvalProvManual: "మాన్యువల్‌గా రాసిన సూచన",
    r2EvalProvSynthetic: "సింథటిక్ అడ్వర్సేరియల్ ఉదాహరణ",
    r2EvalCorrectLabel: "సరైనవి",
    r2EvalSeedLabel: "సీడ్",
    r2EvalNearDupLabel: "సమీప డూప్లికేట్లు (>=0.80)",
    r2EvalTemplateOverlapLabel: "టెంప్లేట్ ఓవర్‌ల్యాప్‌లు",
    navAlerts: "మోసం హెచ్చరికలు",
    alertsTitle: "మోసం హెచ్చరికల డ్యాష్‌బోర్డ్",
    alertsSubtitle:
      "అనుమానాస్పద డొమైన్లు, మోసపూరిత విధానాలు మరియు అనామక పౌర నివేదికలను ట్రాక్ చేయండి. అడ్మిన్ సమీక్ష వరకు పెండింగ్ నివేదికలు నిర్ధారిత మోసాలుగా లెక్కించబడవు.",
    alertsReportTitle: "అనుమానాస్పద పథక సందేశాన్ని నివేదించండి",
    alertsReportBtn: "విశ్లేషించి అనామకంగా పంపండి",
    alertsConfirmedLabel: "నిర్ధారిత మోసం హెచ్చరికలు",
    alertsPendingLabel: "సమీక్షలో ఉన్నాయి",
    alertsNeedsInfoLabel: "అదనపు సమాచారం అవసరం",
    alertsDismissedLabel: "తిరస్కరించబడినవి",
    alertsDomainsTitle: "ఎక్కువగా నివేదించబడిన అనుమానాస్పద డొమైన్లు",
    alertsPatternsTitle: "ప్రధాన మోసపూరిత విధానాలు",
    alertsEmptyConfirmed:
      "ఇప్పటివరకు అడ్మిన్ నిర్ధారించిన హెచ్చరికలు లేవు. సమీక్ష కోసం దిగువన అనుమానాస్పద సందేశాన్ని పంపండి.",
    recTitle: "వ్యక్తిగత పథకాల సిఫార్సు",
    recSubtitle:
      "ఐచ్ఛిక ప్రాథమిక వివరాలను నమోదు చేయండి (ఆధార్, ఫోన్, OTP వద్దు). అధికారిక నియమాల ఆధారంగా ఫలితాలు వస్తాయి.",
    recFindBtn: "సరిపోయే పథకాలను చూపండి",
    recSavedOnlyLabel: "సేవ్ చేసినవి మాత్రమే",
    recCompareTitle: "పథకాల పోలిక పట్టిక",
    recBookmarkBtn: "సేవ్ చేయండి",
    recBookmarkedBtn: "సేవ్ అయింది",
    recCompareBtn: "పోల్చండి",
    recClearCompareBtn: "పోలికను తొలగించండి",
    adminMonitoringTitle: "రన్‌టైమ్ మానిటరింగ్ & సిస్టమ్ స్థితి",
    adminExportBtn: "రిపోర్ట్ ఎగుమతి (JSON)",
    adminFraudQueueTitle: "మోసపు నివేదికల సమీక్ష క్యూ",
    adminSourceFreshnessTitle: "అధికారిక మూలాల రిజిస్ట్రీ & తాజాదనం",
    navAccount: "నా ఖాతా",
    voicePauseBtn: "ఆపండి (Pause)",
    voiceResumeBtn: "కొనసాగించండి",
    applicationProcessTitle: "దరఖాస్తు విధానం (అధికారిక)",
    applyOfficialPortalBtn: "అధికారిక దరఖాస్తు పోర్టల్ తెరవండి",
    alternativesTitle: "పరిశీలించదగిన ప్రత్యామ్నాయ పథకాలు",
    alternativesSubtitle:
      "మీరు ఇచ్చిన వివరాల ఆధారంగా ఈ పథకాలకు మీరు అర్హులు కావచ్చు — పరిశీలించండి.",
    printSummaryBtn: "ప్రింట్ చేయండి",
    downloadSummaryBtn: "సారాంశం డౌన్‌లోడ్ (.txt)",
    saveResultBtn: "నా ఖాతాలో సేవ్ చేయండి",
    resultSavedMsg: "సారాంశం మీ ఖాతా చరిత్రలో సురక్షితంగా సేవ్ చేయబడింది.",
    ruleSummaryPassed: "అర్హత",
    ruleSummaryFailed: "అనర్హత",
    ruleSummaryMissing: "తెలియదు",
    ruleSummaryReview: "సమీక్ష అవసరం",
    accountTitle: "పౌర ఖాతా & గోప్యత",
    accountSubtitle:
      "మీ పేరు, సేవ్ చేసిన పథకాలు మరియు అర్హత చరిత్రను నిర్వహించండి. ఎప్పుడైనా డేటాను తొలగించవచ్చు.",
    accountDeleteAllBtn: "సేవ్ చేసిన డేటా అంతా తొలగించండి",
    adminCreateSchemeTitle: "కొత్త పథకాన్ని సృష్టించండి",
    adminSecurityLogsTitle: "భద్రత & ప్రామాణీకరణ ఆడిట్ లాగ్‌లు",
    adminDeactivateSchemeBtn: "నిష్క్రియం చేయండి",
    voiceNativeBadge: "స్థానిక వాయిస్",
    voiceFallbackBadge: "ఫాల్‌బ్యాక్ వాయిస్ + వచనం",
    voiceTranscriptBadge: "వచన మోడ్",
    voiceLangGroupLabel: "వాయిస్ భాష",
    voiceDefaultHint: "బ్రౌజర్-నేటివ్ స్పీచ్ (ఎలాంటి చెల్లింపు API లేదు).",
    alertsChannelLabel: "ఛానెల్",
    alertsNoDomainsText: "ఇప్పటివరకు అనుమానాస్పద డొమైన్లు నివేదించబడలేదు.",
    alertsNoPatternsText: "ఇప్పటివరకు మోసపూరిత విధానాలు నమోదు కాలేదు.",
    alertsTooShortTitle: "సందేశం చాలా చిన్నది",
    alertsTooShortBody: "విశ్లేషించడానికి కనీసం 10 అక్షరాలను నమోదు చేయండి.",
    alertsSubmitFailedTitle: "సమర్పణ విఫలమైంది",
    alertsNetworkErrorTitle: "నెట్‌వర్క్ లోపం",
    alertsNetworkErrorBody: "మోసం నివేదన సేవను సంప్రదించలేకపోయాము.",
    alertsLoadError: "మోసం హెచ్చరికల వివరాలను లోడ్ చేయలేకపోయాము.",
    alertsSpeakTitle: "మోసం హెచ్చరికల సారాంశాన్ని వినండి",
    recHideFormBtn: "ఫారమ్ దాచండి",
    recSkipStepBtn: "ఈ దశను దాటవేయండి",
    recOptionalHint: "అన్ని వివరాలు ఐచ్ఛికం — దాటవేయవచ్చు",
    recPrivacyNote:
      "ఆదాయం, వర్గం, వైకల్యం మరియు గృహ వివరాలు ఐచ్ఛికం మాత్రమే. ఇక్కడ ఎప్పుడూ ఆధార్, PAN, ఫోన్ నంబర్ లేదా బ్యాంక్ వివరాలు అడగము.",
    recStep1Title: "స్థానం & ప్రాథమిక వివరాలు",
    recStep2Title: "పని, చదువు & కుటుంబం",
    recStep3Title: "ఆర్థిక వివరాలు (ఐచ్ఛికం)",
    recStep4Title: "సమీక్ష & పరిశీలన",
    recReviewTitle: "పరిశీలనకు ముందు మీ సమాధానాలను సమీక్షించండి",
    recReviewEmpty:
      "ఐచ్ఛిక వివరాలు ఇవ్వలేదు — ఎలాంటి అంచనాలు లేకుండా అన్ని పథకాలను పరిశీలిస్తున్నాము.",
    recEditBtn: "మార్చండి",
    recErrorTitle: "సిఫార్సు లోపం",
    recExcludedSummary: "తొలగించిన పథకాలు",
    resultSavedShort: "సేవ్ అయింది",
    resultSignInToSave: "మీ ఖాతాలో అర్హత సారాంశాన్ని సేవ్ చేయడానికి సైన్ ఇన్ చేయండి.",
    resultSaveError: "ప్రస్తుతం ఈ సారాంశాన్ని సేవ్ చేయలేకపోయాము.",
    accountProfileTitle: "ప్రొఫైల్ సమాచారం",
    accountSaveProfileBtn: "ప్రొఫైల్ సేవ్ చేయండి",
    accountBookmarksTitle: "సేవ్ చేసిన పథకాలు",
    accountHistoryTitle: "సేవ్ చేసిన అర్హత సారాంశాలు",
    accountHistoryNote:
      "ఫలితాలు, సారాంశాలు మరియు లోపించిన ఫీల్డ్ పేర్లు మాత్రమే సేవ్ అవుతాయి — వ్యక్తిగత సమాచారం కాదు.",
    accountRemoveBtn: "తొలగించండి",
    accountDeleteBtn: "డిలీట్",
    accountLoadingText: "మీ ఖాతా మరియు గోప్యతా వివరాలు లోడ్ అవుతున్నాయి...",
    accountSignInPrompt:
      "సేవ్ చేసిన పథకాలు మరియు అర్హత చరిత్రను నిర్వహించడానికి సైన్ ఇన్ చేయండి.",
    accountEmptyBookmarks:
      "ఇప్పటివరకు ఏ పథకమూ సేవ్ చేయలేదు. పథకాల పేజీలో సేవ్ చేయవచ్చు.",
    accountEmptyHistory:
      "ఇప్పటివరకు ఏ అర్హత ఫలితమూ సేవ్ చేయలేదు. అర్హత తనిఖీ చేసి సేవ్ నొక్కండి.",
  },
  hi: {
    navHome: "होम",
    navSchemes: "योजनाएं खोजें",
    navVerify: "संदेश जांच",
    navAssistant: "AI सहायक",
    navLogin: "लॉग इन",
    navRegister: "पंजीकरण",
    navAdmin: "एडमिन",
    navLogout: "लॉग आउट",
    navGuide: "मार्गदर्शिका",
    skipToMain: "मुख्य सामग्री पर जाएं",
    languageLabel: "भाषा",
    tagline: "Discover. Verify. Qualify. Empower.",
    footerDisclaimer:
      "यह केवल सूचनात्मक और नियम-आधारित जांच है। पात्रता परिणाम आधिकारिक सरकारी स्रोतों पर आधारित हैं और सरकारी स्वीकृति या लाभ वितरण की गारंटी नहीं देते।",
    heroTitle: "आधिकारिक स्रोतों से सत्यापित सरकारी योजनाएं।",
    heroSubtitle:
      "केंद्र और राज्य की कल्याणकारी योजनाओं को प्रमाणित स्रोतों, सत्यापन स्थिति, फ़ॉरवर्ड किए गए संदेशों की जांच और पारदर्शी नियम-आधारित पात्रता जांच के साथ देखें।",
    exploreSchemes: "सत्यापित योजनाएं देखें",
    verifyMessageBtn: "फ़ॉरवर्ड संदेश जांचें",
    askAssistantBtn: "AI सहायक से पूछें",
    howItWorksBtn: "सत्यापन कैसे काम करता है",
    howItWorksTitle: "सत्यापन प्रणाली कैसे काम करती है",
    step1Title: "1. आधिकारिक सरकारी स्रोत",
    step1Body:
      "प्रत्येक योजना और नियम आधिकारिक .gov.in पोर्टल, दिशानिर्देशों या सरकारी आदेशों (G.O.) से जुड़ा होता है।",
    step2Title: "2. नियम-आधारित पायथन इंजन",
    step2Body:
      "पात्रता का निर्णय केवल पारदर्शी पायथन नियमों से होता है। NEEDS_REVIEW नियम कभी भी अंतिम ELIGIBLE निर्णय नहीं देते।",
    step3Title: "3. स्पष्ट व्याख्या और आवाज़ सहायता",
    step3Body:
      "बिना अनुमान लगाए नियम-दर-नियम कारण, छूटी जानकारी, विरोधाभास, बोलकर सुनाई जाने वाली व्याख्या और आधिकारिक लिंक देखें।",
    systemStatus: "सिस्टम स्थिति",
    statusApi: "API",
    statusDatabase: "डेटाबेस",
    statusAssistant: "AI सहायक",
    statusUp: "चालू",
    statusDown: "बंद",
    statusRunningFallback: "चालू (ऑफ़लाइन ग्राउंडेड मोड)",
    statusRunningAi: "चालू (AI + सुरक्षित फ़ॉलबैक)",
    statusUnavailable: "अनुपलब्ध",
    categoriesTitle: "योजना श्रेणियां",
    featuredSchemesTitle: "पंजीकृत सरकारी योजनाएं",
    viewAllSchemes: "सभी योजनाएं देखें",
    schemeCountOne: "योजना",
    schemeCountMany: "योजनाएं",
    discoverTitle: "सरकारी योजनाएं खोजें",
    discoverSubtitle:
      "केंद्र और राज्य योजनाओं को खोजें और फ़िल्टर करें। प्रत्येक पात्रता नियम आधिकारिक स्रोत से जुड़ा है।",
    filterSearchLabel: "योजना खोजें",
    filterSearchPlaceholder: "जैसे: PM-KISAN, छात्रवृत्ति, किसान",
    filterCategoryLabel: "श्रेणी",
    filterAllCategories: "सभी श्रेणियां",
    filterLevelLabel: "सरकारी स्तर",
    filterAllLevels: "केंद्र और राज्य",
    filterCentral: "केंद्रीय योजना",
    filterState: "राज्य योजना",
    filterVerificationLabel: "सत्यापन स्थिति",
    filterAllStatuses: "सभी स्थितियां",
    filterStateCodeLabel: "राज्य कोड (वैकल्पिक)",
    filterApplyBtn: "फ़िल्टर लागू करें",
    filterClearBtn: "साफ़ करें",
    schemesCountSummary: "मिलान करने वाली सरकारी योजनाएं",
    paginationPrev: "पिछला",
    paginationNext: "अगला",
    noSchemesTitle: "कोई मिलान योजना नहीं मिली",
    noSchemesBody: "सभी पंजीकृत योजनाएं देखने के लिए कृपया फ़िल्टर बदलें।",
    verifiedRulesWord: "सत्यापित नियम",
    needsReviewWord: "समीक्षा आवश्यक",
    sourcesWord: "स्रोत",
    checkEligibility: "विवरण और पात्रता जांचें",
    fallbackNotice:
      "जहां आधिकारिक हिन्दी अनुवाद उपलब्ध नहीं है, वहां मूल कानूनी नियम अंग्रेज़ी में दिखाए गए हैं।",
    langNoteTitle: "भाषा सूचना",
    backToSchemes: "योजनाओं पर वापस जाएं",
    lastVerifiedLabel: "अंतिम सत्यापन तिथि",
    officialPortalLabel: "आधिकारिक सरकारी पोर्टल",
    benefitSummaryTitle: "लाभ सारांश",
    requiredDocumentsTitle: "आवश्यक दस्तावेज़",
    eligibilityCriteriaTitle: "पात्रता नियम",
    officialSourcesTitle: "आधिकारिक सरकारी स्रोत",
    mandatoryLabel: "अनिवार्य",
    optionalLabel: "वैकल्पिक",
    exclusionLabel: "अपवाद / अयोग्यता",
    requirementLabel: "पात्रता शर्त",
    verifiedRulesGroup: "सत्यापित नियम",
    pendingRulesGroup: "आधिकारिक पुष्टि लंबित",
    pendingRulesNote:
      "NEEDS_REVIEW या OUTDATED चिह्नित नियमों का उपयोग अंतिम पात्रता निर्णय के लिए नहीं किया जाता।",
    checkerTitle: "पात्रता जांच सहायक (नियम-आधारित इंजन)",
    checkerSubtitle:
      'नीचे दिए गए प्रश्न सत्यापित योजना नियमों से बने हैं। यदि कोई जानकारी पता न हो तो "जानकारी नहीं दी" चुनें—सिस्टम कभी अनुमान नहीं लगाता।',
    stepByStepMode: "क्रमबद्ध प्रश्न",
    allQuestionsMode: "सभी प्रश्न",
    privacySafeguard:
      "गोपनीयता सुरक्षा: आधार, पैन, बैंक खाता या फ़ोन नंबर जैसी संवेदनशील जानकारी न दर्ज करें। उत्तर सहेजे नहीं जाते।",
    questionProgressPrefix: "प्रश्न",
    answeredLabel: "उत्तर दिए",
    previousBtn: "पिछला",
    skipNotProvidedBtn: "छोड़ें (जानकारी नहीं)",
    nextQuestionBtn: "अगला प्रश्न",
    runEligibilityBtn: "पात्रता जांचें",
    evaluatingBtn: "जांच हो रही है...",
    resetBtn: "रीसेट",
    notProvidedOption: "जानकारी नहीं दी",
    yesOption: "हां",
    noOption: "नहीं",
    resultHeading: "नियम-आधारित पात्रता परिणाम",
    definitiveDecision: "अंतिम नियम-आधारित निर्णय",
    nonDefinitiveDecision: "अंतिम निर्णय नहीं (आधिकारिक समीक्षा या अधिक जानकारी आवश्यक)",
    schemeBenefitsTitle: "योजना के लाभ",
    missingInfoTitle: "अनुपलब्ध आवश्यक जानकारी",
    conflictsTitle: "विरोधाभासी जानकारी मिली",
    ruleEvaluationTitle: "नियम-दर-नियम जांच परिणाम",
    officialDisclaimerTitle: "आधिकारिक सत्यापन अस्वीकरण",
    outcomes: {
      ELIGIBLE: "पात्र (Eligible)",
      POTENTIALLY_ELIGIBLE: "संभावित पात्र (Potentially Eligible)",
      NOT_ELIGIBLE: "अपात्र (Not Eligible)",
      INSUFFICIENT_INFORMATION: "जानकारी अपर्याप्त (Insufficient Info)",
      MANUAL_REVIEW: "मैन्युअल समीक्षा आवश्यक (Manual Review)",
    },
    verifyTitle: "फ़ॉरवर्ड सरकारी योजना संदेश जांचें",
    verifySubtitle:
      "व्हाट्सएप, टेलीग्राम या SMS पर आया कोई भी योजना संदेश यहां पेस्ट करें। यह ऑफ़लाइन .gov.in पोर्टल, धोखाधड़ी के संकेतों और डेटाबेस रिकॉर्ड से जांच करता है।",
    verifyMessageLabel: "फ़ॉरवर्ड संदेश पाठ *",
    verifyMessagePlaceholder: "संदेश यहां पेस्ट करें (कम से कम 10 अक्षर)...",
    verifyChannelLabel: "संदेश स्रोत माध्यम",
    verifySampleLabel: "उदाहरण आज़माएं:",
    verifySampleGenuine: "सही PM-KISAN सूचना",
    verifySampleScam: "नकली UPI शुल्क धोखाधड़ी",
    verifySampleMisleading: "भ्रामक राशि दावा",
    verifySubmitBtn: "संदेश जांचें",
    verifyCheckingBtn: "जांच जारी है...",
    verifyVerdictHeading: "सत्यापन निर्णय",
    verifyHighlightedTerms: "चिह्नित संदिग्ध शब्द",
    verifySuspiciousUrls: "संदिग्ध / अनधिकृत लिंक",
    verifyIndicatorsTitle: "पहचाने गए संकेत",
    verifyOfficialSourcesTitle: "सत्यापन हेतु आधिकारिक स्रोत",
    verifyRecommendedActions: "नागरिकों के लिए सुझाव",
    verifyTabText: "संदेश पेस्ट करें",
    verifyTabScreenshot: "स्क्रीनशॉट अपलोड (OCR)",
    verifyOcrStatusTitle: "OCR उपलब्धता स्थिति",
    verifyOcrReady: "स्थानीय OCR इंजन सक्रिय है",
    verifyOcrUnavailable: "सर्वर पर OCR इंजन उपलब्ध नहीं है",
    verifyOcrLoading: "OCR स्थिति जांची जा रही है...",
    verifyOcrUploadLabel: "योजना स्क्रीनशॉट अपलोड करें (PNG, JPEG, या WebP) *",
    verifyOcrUploadHint:
      "सर्वर पर टेक्स्ट निकाला जाता है, चैट UI चिह्न हटाए जाते हैं, और विश्लेषण से पहले OTP/फ़ोन/आधार संख्या छिपा दी जाती है।",
    verifyOcrSubmitBtn: "स्क्रीनशॉट स्कैन व जांचें",
    verifyOcrScanningBtn: "स्कैन हो रहा है...",
    verifyOcrLangWarning:
      "इस सर्वर के OCR इंजन में अभी केवल अंग्रेज़ी पैक उपलब्ध हैं। हिन्दी स्क्रीनशॉट के लिए Tesseract (hin) स्थापित करें या संदेश टेक्स्ट सीधे पेस्ट करें।",
    verifyOcrExtractedTitle: "स्क्रीनशॉट से निकाला गया टेक्स्ट (गोपनीयता सुरक्षित)",
    verifyOcrShowRaw: "कच्चा OCR टेक्स्ट दिखाएं",
    verifyOcrHideRaw: "कच्चा OCR टेक्स्ट छुपाएं",
    verifyOcrPrivacyNote:
      "छवियाँ केवल मेमोरी में प्रोसेस होती हैं और संवेदनशील संख्याएँ सुरक्षित रूप से छिपाई जाती हैं।",
    verifyRiskScoreTitle: "जोखिम सूचक स्कोर",
    verifyRiskScoreNote:
      "यह नियमों और संकेतों का जोखिम सूचकांक (0–100) है, धोखाधड़ी की प्रायिकता नहीं।",
    verifyConfidenceLabel: "विश्वसनीयता",
    verifyBasisTitle: "निर्णय का आधार",
    verifyRiskBreakdownTitle: "जोखिम विभाजन",
    verifyUrlRisk: "URL जोखिम",
    verifyPhraseRisk: "वाक्यांश जोखिम",
    verifyClaimRisk: "दावा जोखिम",
    verifyClassifierRisk: "क्लासिफ़ायर जोखिम",
    verifyAnalyzedTextTitle: "चिह्नित शब्दों सहित विश्लेषित संदेश",
    verifyClaimChecksTitle: "दावा सत्यापन जांच",
    verifyAllUrlsTitle: "पहचाने गए URL और विश्वसनीयता",
    verifyClassifierTitle: "R2 Naive Bayes जोखिम आकलन",
    verifyUnknownAlertTitle: "पर्याप्त प्रमाण नहीं — इसे सही न मानें",
    verifyUnknownAlertBody:
      "किसी भी सत्यापित सरकारी रिकॉर्ड ने इस संदेश की पुष्टि नहीं की है। कोई कदम उठाने से पहले आधिकारिक .gov.in पोर्टल या स्थानीय कार्यालय/बैंक से जांचें।",
    verifyChannelWhatsapp: "व्हाट्सएप (WhatsApp)",
    verifyChannelTelegram: "टेलीग्राम (Telegram)",
    verifyChannelOcr: "स्क्रीनशॉट / OCR टेक्स्ट",
    verifyChannelWebPaste: "SMS / वेब फ़ॉरवर्ड",
    verifyChannelOther: "अन्य",
    verifyFormatsLabel: "प्रारूप",
    verifyMaxSizeLabel: "अधिकतम आकार",
    verifyLanguagesLabel: "भाषाएँ",
    verifyChromeRemovedLabel: "हटाए गए UI भाग",
    verifyRepairsLabel: "सुधार",
    verifyTopRiskTermsLabel: "प्रमुख जोखिम शब्द",
    verifyErrorNetworkTitle: "नेटवर्क त्रुटि",
    verifyErrorMessageFailed: "संदेश सत्यापन पूरा नहीं हो सका।",
    verifyErrorMessageUnreachable: "संदेश सत्यापन सेवा से संपर्क नहीं हो सका।",
    verifyErrorOcrStatusFailed: "OCR स्थिति जांचने में असमर्थ।",
    verifyErrorOcrStatusUnreachable: "OCR स्थिति सेवा उपलब्ध नहीं है।",
    verifyErrorScreenshotFailed: "स्क्रीनशॉट सत्यापन पूरा नहीं हो सका।",
    verifyErrorScreenshotUnreachable: "स्क्रीनशॉट सत्यापन सेवा से संपर्क नहीं हो सका।",
    verifyErrorFileRead: "चयनित छवि फ़ाइल पढ़ी नहीं जा सकी।",
    verifyProcessingText: "आधिकारिक योजनाओं, URL और धोखाधड़ी संकेतों से संदेश की जांच जारी है...",
    verifyProcessingOcr: "OCR द्वारा स्क्रीनशॉट टेक्स्ट निकालकर आधिकारिक योजनाओं से जांच जारी है...",
    verifyNoOfficialSourcesNote:
      "UNVERIFIED: इस संदेश से कोई आधिकारिक सरकारी पोर्टल या सत्यापित स्रोत मेल नहीं खाता। सीधे .gov.in वेबसाइट पर पुष्टि किए बिना भरोसा न करें।",
    verifySourceAuthorityLabel: "प्राधिकरण",
    verifySourceAccessedLabel: "देखी गई तिथि",
    verifySourcePartialNote:
      "एक या अधिक मिलान की गई योजनाएँ PARTIALLY_VERIFIED (NEEDS_REVIEW नियम लंबित) हैं। अंतिम विवरण सीधे आधिकारिक पोर्टल पर जांचें।",
    verdicts: {
      LIKELY_GENUINE: "संभवतः सही (आधिकारिक मिलान)",
      MISLEADING: "भ्रामक दावे मिले",
      LIKELY_FAKE: "संभवतः नकली / धोखाधड़ी संदेश",
      UNKNOWN_NEEDS_REVIEW: "असत्यापित — आधिकारिक जांच आवश्यक",
    },
    assistantTitle: "SchemeProof AI सहायक",
    assistantSubtitle:
      "पंजीकृत सरकारी योजनाओं, लाभों, दस्तावेज़ों और नियमों के बारे में पूछें। उत्तर केवल सत्यापित डेटाबेस पर आधारित रहते हैं।",
    assistantPrivacyNote:
      "गोपनीयता सूचना: आधार, पैन, बैंक खाता संख्या या फ़ोन नंबर यहां न लिखें।",
    assistantPlaceholder: "योजना के लाभ, दस्तावेज़ या नियमों के बारे में पूछें...",
    assistantAskBtn: "सहायक से पूछें",
    assistantThinkingBtn: "रिकॉर्ड जांचे जा रहे हैं...",
    explainerTitle: "सरल भाषा में योजना विवरण",
    explainerSubtitle:
      "डेटाबेस रिकॉर्ड से VERIFIED शर्तों और NEEDS_REVIEW बिंदुओं को अलग दिखाते हुए सरल सारांश बनाएं।",
    explainFocusLabel: "विवरण विषय",
    explainBtn: "सरल भाषा में समझें",
    explainingBtn: "तैयार हो रहा है...",
    loginTitle: "SchemeProof AI में लॉग इन करें",
    loginSubtitle: "अपने यूज़रनेम या ईमेल से सुरक्षित लॉग इन करें। सत्र HttpOnly कुकी का उपयोग करते हैं।",
    registerTitle: "नागरिक खाता बनाएं (Register)",
    registerSubtitle: "स्व-पंजीकरण से सुरक्षित CITIZEN खाता बनता है।",
    usernameLabel: "यूज़रनेम *",
    emailLabel: "ईमेल पता *",
    fullNameLabel: "पूरा नाम (वैकल्पिक)",
    identifierLabel: "यूज़रनेम या ईमेल *",
    passwordLabel: "पासवर्ड *",
    passwordHint: "कम से कम 10 अक्षर: कम से कम 1 बड़ा अक्षर, 1 छोटा अक्षर और 1 अंक शामिल हो।",
    signInBtn: "लॉग इन",
    registerBtn: "नागरिक खाता पंजीकृत करें",
    signingInPrompt: "क्या पहले से खाता है?",
    createAccountPrompt: "नया नागरिक खाता बनाना है?",
    adminTitle: "एडमिन शासन एवं ऑडिट कंसोल",
    adminSubtitle:
      "केवल ADMIN भूमिका के लिए योजना सत्यापन प्रबंधन, खाता नियंत्रण और ऑडिट लॉग।",
    adminRefreshBtn: "रीफ़्रेश",
    adminTotalUsers: "कुल पंजीकृत उपयोगकर्ता",
    adminActiveAccounts: "सक्रिय खाते",
    adminCatalogSchemes: "कुल योजनाएं",
    adminAuditEvents: "ऑडिट लॉग घटनाएं",
    adminUpdateSchemeTitle: "योजना सत्यापन स्थिति अपडेट करें",
    adminUsersTitle: "उपयोगकर्ता खाते",
    adminAuditLogsTitle: "हाल के एडमिन ऑडिट लॉग",
    adminAuthRequiredTitle: "लॉग इन आवश्यक (HTTP 401)",
    adminForbiddenTitle: "बैकएंड RBAC द्वारा अनुमति अस्वीकृत (HTTP 403)",
    voiceHeading: "बहुभाषी वॉइस सारांश (English · తెలుగు · हिन्दी)",
    voiceListenBtn: "सुनें",
    voiceReplayBtn: "फिर सुनें",
    voiceRestartBtn: "दोबारा शुरू करें",
    voiceStopBtn: "रोकें",
    voiceShowTextBtn: "सारांश पाठ पढ़ें",
    voiceHideTextBtn: "सारांश पाठ छिपाएं",
    onboardingTitle: "SchemeProof AI में आपका स्वागत है — त्वरित मार्गदर्शिका",
    onboardingBackBtn: "पीछे",
    onboardingSkipBtn: "छोड़ें",
    onboardingNextBtn: "आगे",
    onboardingFinishBtn: "समाप्त",
    onboardingStepLabel: "चरण",
    r2EvalLinkTitle: "R2 मॉडल मूल्यांकन डैशबोर्ड",
    r2EvalLinkSubtitle:
      "वास्तविक मापी गई सटीकता, प्रिसिशन, रिकॉल, Macro F1, कन्फ्यूज़न मैट्रिक्स, डेटासेट स्रोत और लीकेज जाँच देखें।",
    r2EvalLinkBtn: "R2 मेट्रिक्स देखें",
    r2EvalTitle: "R2 फर्जी पहचान मूल्यांकन डैशबोर्ड",
    r2EvalSubtitle:
      "backend/docs/r2_evaluation_metrics.json से सीधे लोड किए गए वास्तविक 80/20 हेल्ड-आउट परिणाम।",
    r2EvalLiveAnalyzeTitle: "संदेश का लाइव विश्लेषण करें",
    r2EvalLiveAnalyzeSubtitle:
      "निर्णय, विश्वसनीयता, संदिग्ध हाइलाइट और व्याख्या देखने के लिए किसी भी अंग्रेज़ी, तेलुगु या हिंदी संदेश या स्क्रीनशॉट की जाँच करें।",
    r2EvalLoading: "मापे गए R2 मूल्यांकन परिणाम लोड हो रहे हैं...",
    r2EvalErrorTitle: "मूल्यांकन परिणाम उपलब्ध नहीं",
    r2EvalErrorBody:
      "बैकएंड से सहेजे गए R2 परिणाम लोड नहीं हो सके। सुनिश्चित करें कि API चल रहा है।",
    r2EvalDatasetVersionLabel: "डेटासेट संस्करण",
    r2EvalEvaluatedAtLabel: "मूल्यांकन समय (UTC)",
    r2EvalTotalSamplesLabel: "कुल नमूने",
    r2EvalSplitLabel: "ट्रेन / टेस्ट विभाजन",
    r2EvalSchemesLabel: "कवर की गई योजनाएँ",
    r2EvalLeakageTitle: "लीकेज और डुप्लीकेट जाँच",
    r2EvalLeakagePass: "ट्रेन/टेस्ट विभाजन के बीच कोई ओवरलैप नहीं",
    r2EvalAccuracyLabel: "सटीकता (Accuracy)",
    r2EvalMacroPrecisionLabel: "Macro Precision",
    r2EvalMacroRecallLabel: "Macro Recall",
    r2EvalMacroF1Label: "Macro F1",
    r2EvalFakePrecisionLabel: "FAKE प्रिसिशन",
    r2EvalFakeRecallLabel: "FAKE रिकॉल",
    r2EvalLatencyLabel: "औसत समय",
    r2EvalPerClassTitle: "वर्ग-वार प्रिसिशन, रिकॉल और F1",
    r2EvalConfusionTitle: "कन्फ्यूज़न मैट्रिक्स (Confusion Matrix)",
    r2EvalConfusionNote: "पंक्तियाँ = वास्तविक लेबल · स्तंभ = अनुमानित लेबल",
    r2EvalProvenanceTitle: "डेटासेट स्रोत विवरण",
    r2EvalLanguageTitle: "भाषा × लेबल वितरण",
    r2EvalCvTitle: "5-फ़ोल्ड क्रॉस-वैलिडेशन",
    r2EvalHonestyTitle: "सिंथेटिक और स्रोत अस्वीकरण",
    verifyEvidenceTitle: "साक्ष्य पारदर्शिता (Evidence Transparency)",
    verifyDetectedEvidenceLabel: "पाए गए प्रत्यक्ष साक्ष्य",
    verifyInferredRiskLabel: "अनुमानित जोखिम और सहायक संकेत",
    verifyMissingEvidenceLabel: "अनुपलब्ध / असत्यापित साक्ष्य",
    verifyUncertaintyLabel: "अनिश्चितता और चेतावनियाँ",
    verifyScoreInterpretationLabel: "स्कोर को कैसे समझें",
    r2EvalCalibrationTitle: "प्रॉबेबिलिटी कैलिब्रेशन तुलना (Held-Out Test)",
    r2EvalBrierLabel: "Brier स्कोर (कम बेहतर)",
    r2EvalEceLabel: "ECE (कम बेहतर)",
    r2EvalTempLabel: "टेम्परेचर",
    r2EvalDeltaTitle: "अपग्रेड से पहले बनाम बाद की तुलना (Held-Out)",
    r2EvalPerLangMetricsTitle: "भाषा-वार प्रदर्शन (Held-Out)",
    r2EvalLowSupportTag: "छोटा सैंपल — सावधानी से समझें",
    r2EvalControlledBannerTitle: "नियंत्रित बेंचमार्क ≠ वास्तविक दुनिया की सटीकता",
    r2EvalViewIndep: "v3.0.0 स्वतंत्र परीक्षण (Unseen)",
    r2EvalViewGroupTest: "v3.0.0 ग्रुप-हेल्ड-आउट परीक्षण",
    r2EvalViewBaselineV2: "v2.0.0 संरक्षित बेसलाइन",
    r2EvalSyntheticPctLabel: "सिंथेटिक प्रतिशत",
    r2EvalSplitMethodTitle: "स्प्लिट पद्धति और लीकेज जांच",
    r2EvalFpLabel: "वास्तविक FP",
    r2EvalFnLabel: "नकली FN",
    r2EvalCi95Label: "95% Bootstrap CI",
    r2EvalRobustnessTitle: "रोबस्टनेस और शब्दावली-स्थिरता ऑडिट",
    r2EvalInvarianceLabel: "सामान्य शब्दावली स्थिरता",
    r2EvalV2AuditTitle: "v2.0.0 डेटासेट ऑडिट (Phase 1)",
    r2EvalRuntimeCardTitle: "लाइव प्रोडक्शन API बनाम ऑफ़लाइन बेंचमार्क",
    r2EvalLiveApiBadge: "लाइव API",
    r2EvalOfflineOnlyBadge: "केवल ऑफ़लाइन",
    r2EvalColClass: "वर्ग",
    r2EvalColSupport: "संख्या",
    r2EvalColPrecision: "प्रिसिशन",
    r2EvalColRecall: "रिकॉल",
    r2EvalColF1: "F1",
    r2EvalColTruePred: "वास्तविक \\ अनुमान",
    r2EvalColModel: "मॉडल",
    r2EvalColFolds: "फ़ोल्ड्स",
    r2EvalColMeanAcc: "औसत सटीकता (± SD)",
    r2EvalColMeanF1: "औसत Macro F1 (± SD)",
    r2EvalProvOfficial: "सत्यापित आधिकारिक अंश",
    r2EvalProvManual: "मैन्युअल रूप से लिखित सलाह",
    r2EvalProvSynthetic: "सिंथेटिक प्रतिकूल उदाहरण",
    r2EvalCorrectLabel: "सही",
    r2EvalSeedLabel: "सीड",
    r2EvalNearDupLabel: "निकट डुप्लीकेट (>=0.80)",
    r2EvalTemplateOverlapLabel: "टेम्प्लेट ओवरलैप",
    navAlerts: "धोखाधड़ी अलर्ट",
    alertsTitle: "रीयल-टाइम धोखाधड़ी अलर्ट डैशबोर्ड",
    alertsSubtitle:
      "संदिग्ध डोमेन, धोखाधड़ी के तरीकों और गुमनाम नागरिक रिपोर्ट को ट्रैक करें। एडमिन समीक्षा से पहले लंबित रिपोर्ट पुष्ट धोखाधड़ी नहीं मानी जातीं।",
    alertsReportTitle: "संदिग्ध योजना संदेश की रिपोर्ट करें",
    alertsReportBtn: "विश्लेषण करें और गुमनाम भेजें",
    alertsConfirmedLabel: "पुष्ट धोखाधड़ी अलर्ट",
    alertsPendingLabel: "समीक्षाधीन",
    alertsNeedsInfoLabel: "अधिक जानकारी चाहिए",
    alertsDismissedLabel: "खारिज",
    alertsDomainsTitle: "शीर्ष संदिग्ध डोमेन",
    alertsPatternsTitle: "शीर्ष पहचाने गए धोखाधड़ी पैटर्न",
    alertsEmptyConfirmed:
      "अभी तक कोई एडमिन-पुष्ट अलर्ट नहीं है। समीक्षा के लिए नीचे संदिग्ध संदेश रिपोर्ट करें।",
    recTitle: "व्यक्तिगत योजना खोज",
    recSubtitle:
      "वैकल्पिक बुनियादी जानकारी दर्ज करें (आधार, फ़ोन या OTP नहीं)। परिणाम आधिकारिक नियमों पर आधारित हैं।",
    recFindBtn: "उपयुक्त योजनाएँ खोजें",
    recSavedOnlyLabel: "केवल सहेजी गई योजनाएँ",
    recCompareTitle: "योजनाओं की तुलना",
    recBookmarkBtn: "सहेजें",
    recBookmarkedBtn: "सहेजा गया",
    recCompareBtn: "तुलना करें",
    recClearCompareBtn: "तुलना साफ़ करें",
    adminMonitoringTitle: "रनटाइम मॉनिटरिंग एवं सिस्टम स्वास्थ्य",
    adminExportBtn: "गवर्नेंस रिपोर्ट डाउनलोड (JSON)",
    adminFraudQueueTitle: "रिपोर्ट किए गए संदेशों की समीक्षा कतार",
    adminSourceFreshnessTitle: "आधिकारिक स्रोत रजिस्ट्री एवं ताज़गी",
    navAccount: "मेरा खाता",
    voicePauseBtn: "रोकें (Pause)",
    voiceResumeBtn: "जारी रखें",
    applicationProcessTitle: "आवेदन कैसे करें (आधिकारिक प्रक्रिया)",
    applyOfficialPortalBtn: "आधिकारिक आवेदन पोर्टल खोलें",
    alternativesTitle: "विचार करने योग्य वैकल्पिक योजनाएँ",
    alternativesSubtitle:
      "आपके द्वारा दिए गए विवरण के आधार पर इन सक्रिय योजनाओं की जांच उपयोगी हो सकती है।",
    printSummaryBtn: "सारांश प्रिंट करें",
    downloadSummaryBtn: "सारांश डाउनलोड (.txt)",
    saveResultBtn: "मेरे खाते में सहेजें",
    resultSavedMsg: "सारांश आपके खाता इतिहास में सुरक्षित रूप से सहेजा गया।",
    ruleSummaryPassed: "उत्तीर्ण",
    ruleSummaryFailed: "असफल",
    ruleSummaryMissing: "अधूरी",
    ruleSummaryReview: "समीक्षा आवश्यक",
    accountTitle: "नागरिक खाता और गोपनीयता",
    accountSubtitle:
      "अपना नाम, सहेजी गई योजनाएँ और पात्रता इतिहास प्रबंधित करें। आप कभी भी डेटा हटा सकते हैं।",
    accountDeleteAllBtn: "सभी सहेजा गया डेटा हटाएँ",
    adminCreateSchemeTitle: "नई योजना बनाएँ",
    adminSecurityLogsTitle: "सुरक्षा और प्रमाणीकरण ऑडिट लॉग",
    adminDeactivateSchemeBtn: "निष्क्रिय करें",
    voiceNativeBadge: "मूल वॉइस",
    voiceFallbackBadge: "फ़ॉलबैक वॉइस + पाठ",
    voiceTranscriptBadge: "पाठ मोड",
    voiceLangGroupLabel: "ऑडियो वॉइस भाषा",
    voiceDefaultHint: "ब्राउज़र-नेटिव स्पीच सिंथेसिस (कोई सशुल्क API नहीं)।",
    alertsChannelLabel: "चैनल",
    alertsNoDomainsText: "अभी तक कोई संदिग्ध डोमेन रिपोर्ट नहीं किया गया है।",
    alertsNoPatternsText: "अभी तक कोई धोखाधड़ी पैटर्न दर्ज नहीं हुआ है।",
    alertsTooShortTitle: "संदेश बहुत छोटा है",
    alertsTooShortBody: "विश्लेषण और रिपोर्ट के लिए कम से कम 10 अक्षर दर्ज करें।",
    alertsSubmitFailedTitle: "सबमिट विफल",
    alertsNetworkErrorTitle: "नेटवर्क त्रुटि",
    alertsNetworkErrorBody: "धोखाधड़ी रिपोर्ट सेवा से संपर्क नहीं हो सका।",
    alertsLoadError: "धोखाधड़ी अलर्ट रुझान लोड नहीं हो सके।",
    alertsSpeakTitle: "धोखाधड़ी अलर्ट सारांश सुनें",
    recHideFormBtn: "फ़ॉर्म छिपाएँ",
    recSkipStepBtn: "यह चरण छोड़ें",
    recOptionalHint: "सभी फ़ील्ड वैकल्पिक हैं और छोड़े जा सकते हैं",
    recPrivacyNote:
      "आय, वर्ग, दिव्यांगता और आवास वैकल्पिक हैं और केवल नियमों की जांच के लिए उपयोग होते हैं। हम कभी आधार, PAN, फ़ोन या बैंक विवरण नहीं मांगते।",
    recStep1Title: "स्थान और बुनियादी विवरण",
    recStep2Title: "कार्य, शिक्षा और परिवार",
    recStep3Title: "आर्थिक विवरण (वैकल्पिक)",
    recStep4Title: "समीक्षा और जांच",
    recReviewTitle: "मूल्यांकन से पहले अपने उत्तर देखें",
    recReviewEmpty:
      "कोई वैकल्पिक विवरण दर्ज नहीं — बिना किसी अनुमान के सभी योजनाओं की जांच हो रही है।",
    recEditBtn: "बदलें",
    recErrorTitle: "सिफ़ारिश त्रुटि",
    recExcludedSummary: "बाहर रखी गई योजनाएँ",
    resultSavedShort: "सहेजा गया",
    resultSignInToSave: "अपने खाते में पात्रता सारांश सहेजने के लिए साइन इन करें।",
    resultSaveError: "अभी यह सारांश सहेजा नहीं जा सका।",
    accountProfileTitle: "प्रोफ़ाइल जानकारी",
    accountSaveProfileBtn: "प्रोफ़ाइल सहेजें",
    accountBookmarksTitle: "सहेजे गए बुकमार्क",
    accountHistoryTitle: "सहेजे गए पात्रता सारांश",
    accountHistoryNote:
      "केवल परिणाम, सारांश और छूटे फ़ील्ड नाम सहेजे जाते हैं — कच्ची व्यक्तिगत जानकारी कभी नहीं।",
    accountRemoveBtn: "हटाएँ",
    accountDeleteBtn: "डिलीट",
    accountLoadingText: "आपका खाता और गोपनीयता नियंत्रण लोड हो रहे हैं...",
    accountSignInPrompt:
      "सहेजी गई योजनाओं और पात्रता इतिहास के प्रबंधन के लिए साइन इन करें।",
    accountEmptyBookmarks:
      "अभी तक कोई योजना बुकमार्क नहीं की गई है। योजनाओं के पृष्ठ से सहेजें।",
    accountEmptyHistory:
      "अभी तक कोई पात्रता परिणाम सहेजा नहीं गया है। किसी योजना की पात्रता जांचकर सहेजें।",
  },
};
