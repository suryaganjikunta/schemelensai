import { pickLocalized } from "@/lib/i18n";
import type { EligibilityAssessment, EligibilityOutcome } from "@/types/api";

export type TeluguSpeechSupportStatus =
  | "supported_telugu_voice"
  | "fallback_generic_voice"
  | "unsupported";

export type TeluguSpeechSupport = {
  status: TeluguSpeechSupportStatus;
  voiceName: string | null;
  voiceLang: string | null;
  noticeTe: string;
  noticeEn: string;
};

const OUTCOME_TE_LABELS: Record<EligibilityOutcome, string> = {
  ELIGIBLE: "ధృవీకరించబడిన నియమాల ప్రకారం అర్హత ఉంది (ELIGIBLE)",
  POTENTIALLY_ELIGIBLE: "పాక్షికంగా అర్హత సూచన ఉంది (POTENTIALLY ELIGIBLE)",
  NOT_ELIGIBLE: "ధృవీకరించబడిన నియమాల ప్రకారం అర్హత లేదు (NOT ELIGIBLE)",
  INSUFFICIENT_INFORMATION: "పూర్తి సమాచారం అందుబాటులో లేదు (INSUFFICIENT INFORMATION)",
  MANUAL_REVIEW: "మాన్యువల్ పరిశీలన అవసరం (MANUAL REVIEW)",
};

export function buildTeluguEligibilitySpeechScript(assessment: EligibilityAssessment): string {
  const outcomeLabel = OUTCOME_TE_LABELS[assessment.outcome];
  const parts: string[] = [
    `${assessment.scheme_name} అర్హత ఫలితం: ${outcomeLabel}.`,
  ];

  if (assessment.is_definitive) {
    parts.push(
      `మొత్తం ${assessment.verified_rules_count} ధృవీకరించబడిన నియమాలు పరిశీలించబడ్డాయి.`,
    );
  } else {
    parts.push(
      `ఇది తుది నిర్ధారణ కాదు. ${assessment.verified_rules_count} ధృవీకరించబడిన నియమాలు మరియు ${assessment.unverified_rules_count} ఇంకా సమీక్షించాల్సిన నియమాలు ఉన్నాయి.`,
    );
  }

  if (assessment.missing_fields.length > 0) {
    parts.push(
      `దయచేసి ఇంకా ${assessment.missing_fields.length} తప్పనిసరి వివరాలను నమోదు చేయండి.`,
    );
  }

  if (assessment.conflicts.length > 0) {
    parts.push(
      `మీరు ఇచ్చిన సమాచారంలో ${assessment.conflicts.length} పరస్పర విరుద్ధమైన అంశాలు గుర్తించబడ్డాయి.`,
    );
  }

  const benefitTe = assessment.benefit_summary?.te?.trim();
  if (benefitTe) {
    parts.push(`పథక ప్రయోజనం: ${benefitTe}`);
  } else if (assessment.benefit_summary?.en?.trim()) {
    parts.push("పథక ప్రయోజన వివరాలు స్క్రీన్ పై ఇంగ్లీష్‌లో అందుబాటులో ఉన్నాయి.");
  }

  const docs = assessment.required_documents ?? [];
  if (docs.length > 0) {
    const firstDocName = pickLocalized(docs[0].name, "te").text;
    parts.push(
      `మొత్తం ${docs.length} అవసరమైన పత్రాలు జాబితా చేయబడ్డాయి. ఉదాహరణకు: ${firstDocName}.`,
    );
  }

  if (assessment.last_verified_at) {
    parts.push(`చివరిగా ధృవీకరించిన తేదీ: ${assessment.last_verified_at.slice(0, 10)}.`);
  }

  parts.push(
    "గమనిక: ఇది సమాచార పరీక్ష మాత్రమే; తుది ప్రభుత్వ ఆమోదం మరియు మంజూరు పూర్తిగా సంబంధిత ప్రభుత్వ శాఖ అధికారుల పరిశీలనపై ఆధారపడి ఉంటుంది.",
  );

  return parts.join(" ");
}

function getSpeechSynthesisSafe(): SpeechSynthesis | null {
  if (typeof window === "undefined") return null;
  if (!("speechSynthesis" in window) || typeof SpeechSynthesisUtterance === "undefined") {
    return null;
  }
  return window.speechSynthesis;
}

export function findPreferredTeluguVoice(voices: SpeechSynthesisVoice[]): SpeechSynthesisVoice | null {
  const exactTe = voices.find((v) => v.lang.toLowerCase().startsWith("te"));
  if (exactTe) return exactTe;
  const namedTelugu = voices.find((v) => v.name.toLowerCase().includes("telugu"));
  return namedTelugu ?? null;
}

export function detectTeluguSpeechSupport(): TeluguSpeechSupport {
  const synth = getSpeechSynthesisSafe();
  if (!synth) {
    return {
      status: "unsupported",
      voiceName: null,
      voiceLang: null,
      noticeTe:
        "ఈ బ్రౌజర్‌లో తెలుగు వాయిస్ స్పీచ్ అందుబాటులో లేదు. క్రింద ఉన్న తెలుగు వచన సారాంశాన్ని చదవండి.",
      noticeEn:
        "Web Speech synthesis is unavailable in this browser. Use the readable Telugu summary below.",
    };
  }

  const voices = synth.getVoices();
  const teVoice = findPreferredTeluguVoice(voices);
  if (teVoice) {
    return {
      status: "supported_telugu_voice",
      voiceName: teVoice.name,
      voiceLang: teVoice.lang,
      noticeTe: `బ్రౌజర్ తెలుగు వాయిస్ సిద్ధంగా ఉంది (${teVoice.name}).`,
      noticeEn: `Browser Telugu voice ready (${teVoice.name}).`,
    };
  }

  return {
    status: "fallback_generic_voice",
    voiceName: null,
    voiceLang: null,
    noticeTe:
      "ఈ పరికరంలో ప్రత్యేక తెలుగు వాయిస్ ప్యాక్ కనపడలేదు; బ్రౌజర్ డిఫాల్ట్ స్పీచ్ ప్రయత్నించబడుతుంది లేదా క్రింద ఉన్న తెలుగు సారాంశాన్ని చదవండి.",
    noticeEn:
      "No dedicated Telugu TTS voice was detected in this browser/OS. Playback will attempt default speech synthesis, and the full Telugu text summary is shown below.",
  };
}

export function stopTeluguSpeech(): void {
  const synth = getSpeechSynthesisSafe();
  if (synth) {
    synth.cancel();
  }
}

export function speakTeluguText(
  text: string,
  callbacks?: {
    onStart?: () => void;
    onEnd?: () => void;
    onError?: (reason: string) => void;
  },
): TeluguSpeechSupport {
  const support = detectTeluguSpeechSupport();
  const synth = getSpeechSynthesisSafe();
  if (!synth || !text.trim()) {
    callbacks?.onError?.(support.noticeTe);
    return support;
  }

  try {
    synth.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    const voices = synth.getVoices();
    const teVoice = findPreferredTeluguVoice(voices);
    if (teVoice) {
      utterance.voice = teVoice;
      utterance.lang = teVoice.lang;
    } else {
      utterance.lang = "te-IN";
    }
    utterance.rate = 0.95;

    utterance.onstart = () => callbacks?.onStart?.();
    utterance.onend = () => callbacks?.onEnd?.();
    utterance.onerror = () =>
      callbacks?.onError?.(
        "ఈ బ్రౌజర్‌లో తెలుగు వాయిస్ ప్లేబ్యాక్ ప్రారంభించలేకపోయింది. క్రింద ఉన్న తెలుగు సారాంశాన్ని చదవండి.",
      );

    synth.speak(utterance);
  } catch {
    callbacks?.onError?.(support.noticeTe);
  }

  return support;
}
