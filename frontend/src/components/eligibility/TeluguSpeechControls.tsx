"use client";

import { VoiceSpeechControls } from "@/components/ui/VoiceSpeechControls";
import { buildEligibilitySpeechScript } from "@/lib/speechTts";
import type { EligibilityAssessment, Language } from "@/types/api";

export function TeluguSpeechControls({
  assessment,
  lang,
}: {
  assessment: EligibilityAssessment;
  lang: Language;
}) {
  return (
    <VoiceSpeechControls
      key={`${assessment.scheme_slug}-${assessment.outcome}-${lang}`}
      lang={lang}
      buildScript={(voiceLang) => buildEligibilitySpeechScript(assessment, voiceLang)}
    />
  );
}
