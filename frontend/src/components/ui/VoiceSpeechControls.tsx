"use client";

import { useEffect, useState } from "react";

import { LANGUAGE_LABELS, SUPPORTED_LANGUAGES, UI_COPY } from "@/lib/i18n";
import {
  detectSpeechSupport,
  speakText,
  stopSpeech,
  type MultilingualSpeechSupport,
} from "@/lib/speechTts";
import type { Language } from "@/types/api";

export function VoiceSpeechControls({
  lang,
  buildScript,
}: {
  lang: Language;
  buildScript: (voiceLang: Language) => string;
}) {
  const [voiceLang, setVoiceLang] = useState<Language>(lang);
  const [support, setSupport] = useState<MultilingualSpeechSupport | null>(null);
  const [speaking, setSpeaking] = useState(false);
  const [hasPlayed, setHasPlayed] = useState(false);
  const [playbackError, setPlaybackError] = useState<string | null>(null);
  const [showTranscript, setShowTranscript] = useState(lang !== "en");

  const activeVoiceLang = voiceLang;
  const script = buildScript(activeVoiceLang);
  const copy = UI_COPY[lang];

  useEffect(() => {
    const refresh = () => {
      setSupport(detectSpeechSupport(activeVoiceLang));
    };
    const timer = window.setTimeout(refresh, 0);
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.addEventListener?.("voiceschanged", refresh);
    }
    return () => {
      window.clearTimeout(timer);
      if (typeof window !== "undefined" && "speechSynthesis" in window) {
        window.speechSynthesis.removeEventListener?.("voiceschanged", refresh);
      }
      stopSpeech();
    };
  }, [activeVoiceLang, script]);

  function handleVoiceLangSelect(nextLang: Language) {
    stopSpeech();
    setSpeaking(false);
    setPlaybackError(null);
    setVoiceLang(nextLang);
    setSupport(detectSpeechSupport(nextLang));
  }

  function handleSpeak() {
    setPlaybackError(null);
    setHasPlayed(true);
    const current = speakText(script, activeVoiceLang, {
      onStart: () => setSpeaking(true),
      onEnd: () => setSpeaking(false),
      onError: (reason) => {
        setSpeaking(false);
        setPlaybackError(reason);
        setShowTranscript(true);
      },
    });
    setSupport(current);
  }

  function handleStop() {
    stopSpeech();
    setSpeaking(false);
  }

  return (
    <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <p className="text-sm font-semibold text-[#0f2744]">{copy.voiceHeading}</p>
          <p className="mt-0.5 text-xs text-slate-600">
            {support
              ? support.notice
              : "Browser-native speech synthesis (no paid external APIs)."}
          </p>
        </div>

        <div
          role="group"
          aria-label="Audio voice language"
          className="inline-flex self-start rounded-md border border-slate-200 bg-white p-0.5 text-xs"
        >
          {SUPPORTED_LANGUAGES.map((code) => (
            <button
              key={code}
              type="button"
              onClick={() => handleVoiceLangSelect(code)}
              aria-pressed={activeVoiceLang === code}
              className={`min-h-[36px] rounded px-2.5 py-1 font-medium transition-colors ${
                activeVoiceLang === code
                  ? "bg-[#0f2744] text-white"
                  : "text-slate-700 hover:bg-slate-100"
              }`}
            >
              {LANGUAGE_LABELS[code].short}
            </button>
          ))}
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={handleSpeak}
          className="min-h-[40px] rounded-md bg-[#0f2744] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[#1a3a5f]"
        >
          {speaking
            ? copy.voiceRestartBtn
            : hasPlayed
              ? copy.voiceReplayBtn
              : copy.voiceListenBtn}
        </button>

        {speaking ? (
          <button
            type="button"
            onClick={handleStop}
            className="min-h-[40px] rounded-md border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
          >
            {copy.voiceStopBtn}
          </button>
        ) : null}

        <button
          type="button"
          onClick={() => setShowTranscript((prev) => !prev)}
          aria-expanded={showTranscript}
          className="min-h-[40px] rounded-md border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
        >
          {showTranscript ? copy.voiceHideTextBtn : copy.voiceShowTextBtn}
        </button>
      </div>

      {playbackError ? (
        <p
          role="status"
          className="mt-2.5 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-950"
        >
          {playbackError}
        </p>
      ) : null}

      {showTranscript ? (
        <p
          lang={activeVoiceLang}
          className="mt-3 rounded-md border border-slate-200 bg-white p-3 text-xs leading-relaxed text-slate-800"
        >
          {script}
        </p>
      ) : null}
    </div>
  );
}
