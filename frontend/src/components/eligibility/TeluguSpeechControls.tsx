"use client";

import { useEffect, useMemo, useState } from "react";

import {
  buildTeluguEligibilitySpeechScript,
  detectTeluguSpeechSupport,
  speakTeluguText,
  stopTeluguSpeech,
  type TeluguSpeechSupport,
} from "@/lib/teluguTts";
import type { EligibilityAssessment, Language } from "@/types/api";

export function TeluguSpeechControls({
  assessment,
  lang,
}: {
  assessment: EligibilityAssessment;
  lang: Language;
}) {
  const script = useMemo(() => buildTeluguEligibilitySpeechScript(assessment), [assessment]);

  const [support, setSupport] = useState<TeluguSpeechSupport | null>(null);
  const [speaking, setSpeaking] = useState(false);
  const [hasPlayed, setHasPlayed] = useState(false);
  const [playbackError, setPlaybackError] = useState<string | null>(null);
  const [showTranscript, setShowTranscript] = useState(lang === "te");

  useEffect(() => {
    const refreshSupport = () => {
      setSupport(detectTeluguSpeechSupport());
    };

    const timer = window.setTimeout(refreshSupport, 0);
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.addEventListener?.("voiceschanged", refreshSupport);
    }

    return () => {
      window.clearTimeout(timer);
      if (typeof window !== "undefined" && "speechSynthesis" in window) {
        window.speechSynthesis.removeEventListener?.("voiceschanged", refreshSupport);
      }
      stopTeluguSpeech();
    };
  }, [assessment]);

  function handleSpeak() {
    setPlaybackError(null);
    setHasPlayed(true);
    const currentSupport = speakTeluguText(script, {
      onStart: () => setSpeaking(true),
      onEnd: () => setSpeaking(false),
      onError: (reason) => {
        setSpeaking(false);
        setPlaybackError(reason);
        setShowTranscript(true);
      },
    });
    setSupport(currentSupport);
  }

  function handleStop() {
    stopTeluguSpeech();
    setSpeaking(false);
  }

  return (
    <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-sm font-semibold text-[#0f2744]">
            Telugu Audio Summary · తెలుగులో ఫలితం వినండి
          </p>
          <p className="mt-0.5 text-xs text-slate-600">
            {support
              ? lang === "te"
                ? support.noticeTe
                : support.noticeEn
              : "Uses browser-native Telugu speech synthesis (no paid external APIs)."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleSpeak}
            className="rounded-md bg-[#0f2744] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#1a3a5f]"
          >
            {speaking
              ? "మళ్లీ ప్రారంభించండి (Restart)"
              : hasPlayed
                ? "మళ్లీ వినండి (Replay Telugu)"
                : "తెలుగులో వినండి (Listen in Telugu)"}
          </button>

          {speaking ? (
            <button
              type="button"
              onClick={handleStop}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
            >
              ఆపండి (Stop)
            </button>
          ) : null}

          <button
            type="button"
            onClick={() => setShowTranscript((prev) => !prev)}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
          >
            {showTranscript ? "Hide Telugu Text" : "Read Telugu Summary"}
          </button>
        </div>
      </div>

      {playbackError ? (
        <p className="mt-2.5 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-950">
          {playbackError}
        </p>
      ) : null}

      {showTranscript ? (
        <p
          lang="te"
          className="mt-3 rounded-md border border-slate-200 bg-white p-3 text-xs leading-relaxed text-slate-800"
        >
          {script}
        </p>
      ) : null}
    </div>
  );
}
