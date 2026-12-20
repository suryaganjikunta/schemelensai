import { pickLocalized } from "./i18n";
import type {
  AssistantAnswer,
  EligibilityAssessment,
  EligibilityOutcome,
  FraudAlertTrends,
  Language,
  MessageVerifyResult,
  VerificationVerdict,
} from "../types/api";

export type SpeechSupportStatus =
  | "supported_native_voice"
  | "fallback_generic_voice"
  | "unsupported";

export type MultilingualSpeechSupport = {
  status: SpeechSupportStatus;
  requestedLang: Language;
  bcp47: string;
  voiceName: string | null;
  voiceLang: string | null;
  notice: string;
};

const BCP47_MAP: Record<Language, string> = {
  en: "en-IN",
  te: "te-IN",
  hi: "hi-IN",
};

const VOICE_NAME_HINTS: Record<Language, string[]> = {
  en: ["english", "india"],
  te: ["telugu"],
  hi: ["hindi"],
};

const OUTCOME_SPEECH_LABELS: Record<Language, Record<EligibilityOutcome, string>> = {
  en: {
    ELIGIBLE: "Eligible under verified scheme rules",
    POTENTIALLY_ELIGIBLE: "Potentially eligible pending remaining official review",
    NOT_ELIGIBLE: "Not eligible under verified scheme rules",
    INSUFFICIENT_INFORMATION: "Insufficient information provided",
    MANUAL_REVIEW: "Manual review required",
  },
  te: {
    ELIGIBLE: "ధృవీకరించబడిన నియమాల ప్రకారం అర్హత ఉంది (ELIGIBLE)",
    POTENTIALLY_ELIGIBLE: "పాక్షికంగా అర్హత సూచన ఉంది (POTENTIALLY ELIGIBLE)",
    NOT_ELIGIBLE: "ధృవీకరించబడిన నియమాల ప్రకారం అర్హత లేదు (NOT ELIGIBLE)",
    INSUFFICIENT_INFORMATION: "పూర్తి సమాచారం అందుబాటులో లేదు (INSUFFICIENT INFORMATION)",
    MANUAL_REVIEW: "మాన్యువల్ పరిశీలన అవసరం (MANUAL REVIEW)",
  },
  hi: {
    ELIGIBLE: "सत्यापित योजना नियमों के अनुसार पात्र हैं (ELIGIBLE)",
    POTENTIALLY_ELIGIBLE: "संभावित पात्र, शेष आधिकारिक समीक्षा लंबित (POTENTIALLY ELIGIBLE)",
    NOT_ELIGIBLE: "सत्यापित योजना नियमों के अनुसार अपात्र हैं (NOT ELIGIBLE)",
    INSUFFICIENT_INFORMATION: "पर्याप्त जानकारी उपलब्ध नहीं है (INSUFFICIENT INFORMATION)",
    MANUAL_REVIEW: "मैन्युअल समीक्षा आवश्यक है (MANUAL REVIEW)",
  },
};

const VERDICT_SPEECH_LABELS: Record<Language, Record<VerificationVerdict, string>> = {
  en: {
    LIKELY_GENUINE: "Likely genuine, matches verified official portal records",
    MISLEADING: "Misleading claims or unverified links detected",
    LIKELY_FAKE: "Likely fake or scam pattern detected",
    UNKNOWN_NEEDS_REVIEW: "Unverified, insufficient evidence to confirm authenticity",
  },
  te: {
    LIKELY_GENUINE: "నిజమైనదిగా సూచన, అధికారిక ప్రభుత్వ పోర్టల్ సమాచారంతో సరిపోలుతోంది",
    MISLEADING: "తప్పుదారి పట్టించే వాదనలు లేదా అనధికారిక లింకులు గుర్తించబడ్డాయి",
    LIKELY_FAKE: "నకిలీ లేదా మోసపూరిత సందేశ సూచనలు కనిపించాయి",
    UNKNOWN_NEEDS_REVIEW: "నిర్ధారించడానికి తగినంత అధికారిక సమాచారం లేదు",
  },
  hi: {
    LIKELY_GENUINE: "संभवतः सही, सत्यापित आधिकारिक पोर्टल रिकॉर्ड से मेल खाता है",
    MISLEADING: "भ्रामक दावे या अनधिकृत लिंक मिले हैं",
    LIKELY_FAKE: "संभवतः नकली या धोखाधड़ी वाला संदेश है",
    UNKNOWN_NEEDS_REVIEW: "सत्यापन के लिए पर्याप्त आधिकारिक प्रमाण नहीं हैं",
  },
};

export function findPreferredVoice(
  voices: SpeechSynthesisVoice[],
  lang: Language,
): SpeechSynthesisVoice | null {
  const exactPrefix = voices.find((v) => v.lang.toLowerCase().startsWith(`${lang}-`)) ??
    voices.find((v) => v.lang.toLowerCase() === lang);
  if (exactPrefix) return exactPrefix;

  const hints = VOICE_NAME_HINTS[lang];
  const byName = voices.find((v) =>
    hints.some((hint) => v.name.toLowerCase().includes(hint)),
  );
  return byName ?? null;
}

function getSpeechSynthesisSafe(): SpeechSynthesis | null {
  if (typeof window === "undefined") return null;
  if (!("speechSynthesis" in window) || typeof SpeechSynthesisUtterance === "undefined") {
    return null;
  }
  return window.speechSynthesis;
}

function buildUnsupportedNotice(lang: Language): string {
  if (lang === "te") {
    return "ఈ బ్రౌజర్‌లో తెలుగు వాయిస్ స్పీచ్ అందుబాటులో లేదు. క్రింద ఉన్న తెలుగు వచన సారాంశాన్ని చదవండి.";
  }
  if (lang === "hi") {
    return "इस ब्राउज़र में हिन्दी वॉइस उपलब्ध नहीं है। कृपया नीचे दिया गया लिखित सारांश पढ़ें।";
  }
  return "Web Speech synthesis is unavailable in this browser. Read the summary text below.";
}

function buildFallbackNotice(lang: Language): string {
  if (lang === "te") {
    return "ఈ పరికరంలో ప్రత్యేక తెలుగు వాయిస్ ప్యాక్ కనపడలేదు; బ్రౌజర్ డిఫాల్ట్ స్పీచ్ ప్రయత్నించబడుతుంది లేదా క్రింద ఉన్న సారాంశాన్ని చదవండి.";
  }
  if (lang === "hi") {
    return "इस डिवाइस में अलग हिन्दी वॉइस पैक नहीं मिला; ब्राउज़र की डिफ़ॉल्ट आवाज़ आज़माई जाएगी और नीचे पाठ उपलब्ध है।";
  }
  return "No dedicated voice was detected; playback will use browser default speech while retaining readable text below.";
}

function buildSupportedNotice(lang: Language, voiceName: string): string {
  if (lang === "te") {
    return `బ్రౌజర్ తెలుగు వాయిస్ సిద్ధంగా ఉంది (${voiceName}).`;
  }
  if (lang === "hi") {
    return `ब्राउज़र हिन्दी वॉइस तैयार है (${voiceName})।`;
  }
  return `Browser English voice ready (${voiceName}).`;
}

export function detectSpeechSupport(
  lang: Language,
  injectedVoices?: SpeechSynthesisVoice[],
): MultilingualSpeechSupport {
  const bcp47 = BCP47_MAP[lang];
  const synth = getSpeechSynthesisSafe();

  if (!synth && !injectedVoices) {
    return {
      status: "unsupported",
      requestedLang: lang,
      bcp47,
      voiceName: null,
      voiceLang: null,
      notice: buildUnsupportedNotice(lang),
    };
  }

  const voices = injectedVoices ?? synth?.getVoices() ?? [];
  const preferred = findPreferredVoice(voices, lang);
  if (preferred) {
    return {
      status: "supported_native_voice",
      requestedLang: lang,
      bcp47,
      voiceName: preferred.name,
      voiceLang: preferred.lang,
      notice: buildSupportedNotice(lang, preferred.name),
    };
  }

  return {
    status: "fallback_generic_voice",
    requestedLang: lang,
    bcp47,
    voiceName: null,
    voiceLang: null,
    notice: buildFallbackNotice(lang),
  };
}

export function stopSpeech(): void {
  const synth = getSpeechSynthesisSafe();
  if (synth) {
    synth.cancel();
  }
}

export function pauseSpeech(): boolean {
  const synth = getSpeechSynthesisSafe();
  if (!synth || typeof synth.pause !== "function") {
    return false;
  }
  try {
    synth.pause();
    return true;
  } catch {
    return false;
  }
}

export function resumeSpeech(): boolean {
  const synth = getSpeechSynthesisSafe();
  if (!synth || typeof synth.resume !== "function") {
    return false;
  }
  try {
    synth.resume();
    return true;
  } catch {
    return false;
  }
}

export function speakText(
  text: string,
  lang: Language,
  callbacks?: {
    onStart?: () => void;
    onEnd?: () => void;
    onError?: (reason: string) => void;
  },
): MultilingualSpeechSupport {
  const support = detectSpeechSupport(lang);
  const synth = getSpeechSynthesisSafe();
  if (!synth || !text.trim()) {
    callbacks?.onError?.(support.notice);
    return support;
  }

  try {
    synth.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    const preferred = findPreferredVoice(synth.getVoices(), lang);
    if (preferred) {
      utterance.voice = preferred;
      utterance.lang = preferred.lang;
    } else {
      utterance.lang = support.bcp47;
    }
    utterance.rate = 0.95;

    utterance.onstart = () => callbacks?.onStart?.();
    utterance.onend = () => callbacks?.onEnd?.();
    utterance.onerror = () => callbacks?.onError?.(buildUnsupportedNotice(lang));
    synth.speak(utterance);
  } catch {
    callbacks?.onError?.(support.notice);
  }

  return support;
}

export function buildEligibilitySpeechScript(
  assessment: EligibilityAssessment,
  lang: Language,
): string {
  const outcomeLabel = OUTCOME_SPEECH_LABELS[lang][assessment.outcome];
  const docs = assessment.required_documents ?? [];

  if (lang === "te") {
    const parts: string[] = [`${assessment.scheme_name} అర్హత ఫలితం: ${outcomeLabel}.`];
    if (assessment.is_definitive) {
      parts.push(`మొత్తం ${assessment.verified_rules_count} ధృవీకరించబడిన నియమాలు పరిశీలించబడ్డాయి.`);
    } else {
      parts.push(
        `ఇది తుది నిర్ధారణ కాదు. ${assessment.verified_rules_count} ధృవీకరించబడిన నియమాలు మరియు ${assessment.unverified_rules_count} ఇంకా సమీక్షించాల్సిన నియమాలు ఉన్నాయి.`,
      );
    }
    if (assessment.missing_fields.length > 0) {
      parts.push(`దయచేసి ఇంకా ${assessment.missing_fields.length} తప్పనిసరి వివరాలను నమోదు చేయండి.`);
    }
    if (assessment.conflicts.length > 0) {
      parts.push(`మీరు ఇచ్చిన సమాచారంలో ${assessment.conflicts.length} పరస్పర విరుద్ధమైన అంశాలు గుర్తించబడ్డాయి.`);
    }
    const benefitTe = assessment.benefit_summary?.te?.trim();
    if (benefitTe) {
      parts.push(`పథక ప్రయోజనం: ${benefitTe}`);
    } else if (assessment.benefit_summary?.en?.trim()) {
      parts.push("పథక ప్రయోజన వివరాలు స్క్రీన్ పై ఇంగ్లీష్‌లో అందుబాటులో ఉన్నాయి.");
    }
    if (docs.length > 0) {
      const firstDoc = pickLocalized(docs[0].name, "te").text;
      parts.push(`మొత్తం ${docs.length} అవసరమైన పత్రాలు జాబితా చేయబడ్డాయి. ఉదాహరణకు: ${firstDoc}.`);
    }
    if (assessment.last_verified_at) {
      parts.push(`చివరిగా ధృవీకరించిన తేదీ: ${assessment.last_verified_at.slice(0, 10)}.`);
    }
    parts.push(
      "గమనిక: ఇది సమాచార పరీక్ష మాత్రమే; తుది ప్రభుత్వ ఆమోదం మరియు మంజూరు పూర్తిగా సంబంధిత ప్రభుత్వ శాఖ అధికారుల పరిశీలనపై ఆధారపడి ఉంటుంది.",
    );
    return parts.join(" ");
  }

  if (lang === "hi") {
    const parts: string[] = [`${assessment.scheme_name} पात्रता परिणाम: ${outcomeLabel}।`];
    if (assessment.is_definitive) {
      parts.push(`कुल ${assessment.verified_rules_count} सत्यापित नियमों की जांच की गई।`);
    } else {
      parts.push(
        `यह अंतिम निर्णय नहीं है। ${assessment.verified_rules_count} सत्यापित नियम और ${assessment.unverified_rules_count} समीक्षाधीन नियम हैं।`,
      );
    }
    if (assessment.missing_fields.length > 0) {
      parts.push(`कृपया ${assessment.missing_fields.length} आवश्यक विवरण दर्ज करें।`);
    }
    if (assessment.conflicts.length > 0) {
      parts.push(`आपके उत्तरों में ${assessment.conflicts.length} विरोधाभास मिले हैं।`);
    }
    if (docs.length > 0) {
      parts.push(`इस योजना के लिए ${docs.length} आवश्यक दस्तावेज़ सूचीबद्ध हैं।`);
    }
    if (assessment.last_verified_at) {
      parts.push(`अंतिम सत्यापन तिथि: ${assessment.last_verified_at.slice(0, 10)}।`);
    }
    parts.push(
      "सूचना: यह केवल जानकारीपूर्ण जांच है; अंतिम स्वीकृति और लाभ वितरण संबंधित सरकारी विभाग द्वारा ही तय होता है।",
    );
    return parts.join(" ");
  }

  const parts: string[] = [`Eligibility result for ${assessment.scheme_name}: ${outcomeLabel}.`];
  parts.push(
    assessment.is_definitive
      ? `Evaluated ${assessment.verified_rules_count} verified rule(s).`
      : `Non-definitive result with ${assessment.verified_rules_count} verified and ${assessment.unverified_rules_count} pending review rule(s).`,
  );
  if (assessment.missing_fields.length > 0) {
    parts.push(`${assessment.missing_fields.length} required field(s) are still missing.`);
  }
  if (docs.length > 0) {
    parts.push(`${docs.length} required document(s) are listed.`);
  }
  if (assessment.last_verified_at) {
    parts.push(`Last verified on ${assessment.last_verified_at.slice(0, 10)}.`);
  }
  parts.push(
    "Note: This assessment is informational only and does not guarantee government approval.",
  );
  return parts.join(" ");
}

export function buildVerificationSpeechScript(
  result: MessageVerifyResult,
  lang: Language,
): string {
  const verdictLabel = VERDICT_SPEECH_LABELS[lang][result.verdict];
  const scorePart =
    typeof result.risk_score === "number" ? ` ${result.risk_score}/100` : "";
  const confPart = result.confidence_level ? result.confidence_level : null;
  if (lang === "te") {
    const scoreText = scorePart ? ` రిస్క్ స్కోర్${scorePart}.` : "";
    const confText = confPart ? ` విశ్వసనీయత ${confPart}.` : "";
    return (
      `సందేశ తనిఖీ ఫలితం: ${verdictLabel}.${scoreText}${confText} ` +
      `${result.suspicious_urls.length} అనుమానాస్పద లింకులు మరియు ${result.highlighted_terms.length} ప్రమాదకర పదాలు గుర్తించబడ్డాయి. ` +
      `ఎప్పుడూ ఫార్వర్డ్ లింకుల ద్వారా ఫీజు చెల్లించవద్దు లేదా ఓటీపీ పంచుకోవద్దు.`
    );
  }
  if (lang === "hi") {
    const scoreText = scorePart ? ` जोखिम स्कोर${scorePart}।` : "";
    const confText = confPart ? ` विश्वसनीयता ${confPart}।` : "";
    return (
      `संदेश सत्यापन परिणाम: ${verdictLabel}।${scoreText}${confText} ` +
      `${result.suspicious_urls.length} संदिग्ध लिंक और ${result.highlighted_terms.length} जोखिम शब्द मिले हैं। ` +
      `कृपया किसी भी फ़ॉरवर्ड लिंक पर शुल्क न दें और ओटीपी साझा न करें।`
    );
  }
  const scoreText = scorePart ? ` Risk score:${scorePart}.` : "";
  const confText = confPart ? ` Confidence: ${confPart}.` : "";
  return (
    `Message verification verdict: ${verdictLabel}.${scoreText}${confText} ` +
    `${result.suspicious_urls.length} suspicious URL(s) and ${result.highlighted_terms.length} highlighted risk phrase(s) were detected. ` +
    `Never pay fees or share OTPs via forwarded links.`
  );
}

export function buildAssistantSpeechScript(
  answer: AssistantAnswer,
  lang: Language,
): string {
  if (lang === "te") {
    return `AI సహాయక సమాధానం: ${answer.answer}`;
  }
  if (lang === "hi") {
    return `AI सहायक उत्तर (सत्यापित डेटाबेस आधारित): ${answer.answer}`;
  }
  return answer.answer;
}

export function buildFraudAlertsSpeechScript(
  trends: FraudAlertTrends,
  lang: Language,
): string {
  const topDomain = trends.top_suspicious_domains[0]?.domain ?? null;
  const topPattern = trends.top_scam_patterns[0]?.pattern ?? null;
  const confirmed = trends.confirmed_scam_count;
  const pending = trends.pending_review_count;

  if (lang === "te") {
    const parts: string[] = [
      `మోసం హెచ్చరికల సారాంశం: ఇప్పటివరకు ${confirmed} నిర్ధారిత మోసం హెచ్చరికలు మరియు ${pending} సమీక్షలో ఉన్న నివేదికలు ఉన్నాయి.`,
    ];
    if (topDomain) {
      parts.push(`ఎక్కువగా నివేదించబడిన అనుమానాస్పద డొమైన్: ${topDomain}.`);
    }
    if (topPattern) {
      parts.push(`ప్రధాన మోసపూరిత విధానం: ${topPattern}.`);
    }
    if (trends.confirmed_alerts.length > 0) {
      parts.push(
        `తాజా నిర్ధారిత హెచ్చరిక రిస్క్ స్కోర్ ${trends.confirmed_alerts[0].risk_score}/100.`,
      );
    }
    parts.push(
      "భద్రతా సూచన: అధికారిక .gov.in పోర్టల్‌లో మాత్రమే వివరాలు తనిఖీ చేయండి. ఎప్పుడూ ఫీజు చెల్లించవద్దు లేదా ఓటీపీ పంచుకోవద్దు.",
    );
    return parts.join(" ");
  }

  if (lang === "hi") {
    const parts: string[] = [
      `धोखाधड़ी अलर्ट सारांश: अब तक ${confirmed} पुष्ट धोखाधड़ी अलर्ट और ${pending} समीक्षाधीन रिपोर्ट दर्ज हैं।`,
    ];
    if (topDomain) {
      parts.push(`सबसे अधिक रिपोर्ट किया गया संदिग्ध डोमेन: ${topDomain}।`);
    }
    if (topPattern) {
      parts.push(`प्रमुख धोखाधड़ी तरीका: ${topPattern}।`);
    }
    if (trends.confirmed_alerts.length > 0) {
      parts.push(
        `नवीनतम पुष्ट अलर्ट का जोखिम स्कोर ${trends.confirmed_alerts[0].risk_score}/100 है।`,
      );
    }
    parts.push(
      "सुरक्षा सलाह: हमेशा आधिकारिक .gov.in पोर्टल पर जांच करें। कभी भी किसी फ़ॉरवर्ड लिंक पर शुल्क न दें और OTP साझा न करें।",
    );
    return parts.join(" ");
  }

  const parts: string[] = [
    `Fraud alert summary: ${confirmed} admin-confirmed scam alert(s) and ${pending} pending review report(s).`,
  ];
  if (topDomain) {
    parts.push(`Most reported suspicious domain: ${topDomain}.`);
  }
  if (topPattern) {
    parts.push(`Most detected scam tactic: ${topPattern}.`);
  }
  if (trends.confirmed_alerts.length > 0) {
    parts.push(
      `Latest confirmed alert risk score: ${trends.confirmed_alerts[0].risk_score} out of 100.`,
    );
  }
  parts.push(
    "Safety advice: Always verify schemes on official .gov.in portals. Never pay fees or share OTPs through forwarded links.",
  );
  return parts.join(" ");
}
