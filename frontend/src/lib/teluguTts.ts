import {
  buildEligibilitySpeechScript,
  detectSpeechSupport,
  findPreferredVoice,
  speakText,
  stopSpeech,
  type SpeechSupportStatus,
} from "./speechTts";
import type { EligibilityAssessment } from "../types/api";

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

function mapStatus(status: SpeechSupportStatus): TeluguSpeechSupportStatus {
  if (status === "supported_native_voice") return "supported_telugu_voice";
  return status;
}

export function buildTeluguEligibilitySpeechScript(assessment: EligibilityAssessment): string {
  return buildEligibilitySpeechScript(assessment, "te");
}

export function findPreferredTeluguVoice(
  voices: SpeechSynthesisVoice[],
): SpeechSynthesisVoice | null {
  return findPreferredVoice(voices, "te");
}

export function detectTeluguSpeechSupport(): TeluguSpeechSupport {
  const support = detectSpeechSupport("te");
  return {
    status: mapStatus(support.status),
    voiceName: support.voiceName,
    voiceLang: support.voiceLang,
    noticeTe: support.notice,
    noticeEn: support.voiceName
      ? `Browser Telugu voice ready (${support.voiceName}).`
      : "No dedicated Telugu TTS voice was detected; readable Telugu text is shown below.",
  };
}

export function stopTeluguSpeech(): void {
  stopSpeech();
}

export function speakTeluguText(
  text: string,
  callbacks?: {
    onStart?: () => void;
    onEnd?: () => void;
    onError?: (reason: string) => void;
  },
): TeluguSpeechSupport {
  const support = speakText(text, "te", callbacks);
  return {
    status: mapStatus(support.status),
    voiceName: support.voiceName,
    voiceLang: support.voiceLang,
    noticeTe: support.notice,
    noticeEn: support.voiceName
      ? `Browser Telugu voice ready (${support.voiceName}).`
      : "No dedicated Telugu TTS voice was detected; readable Telugu text is shown below.",
  };
}
