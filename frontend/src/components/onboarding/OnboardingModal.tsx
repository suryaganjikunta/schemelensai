"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { useLanguage } from "@/components/i18n/LanguageProvider";
import { CloseIcon, ShieldCheckIcon } from "@/components/ui/Icons";
import { LANGUAGE_LABELS, SUPPORTED_LANGUAGES, UI_COPY, withLang } from "@/lib/i18n";
import {
  nextOnboardingStep,
  ONBOARDING_STEPS,
  prevOnboardingStep,
} from "@/lib/onboarding";

export function OnboardingModal() {
  const { lang, setLanguage, onboardingOpen, closeOnboarding } = useLanguage();
  const [stepIndex, setStepIndex] = useState(0);
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);

  const copy = UI_COPY[lang];
  const step = ONBOARDING_STEPS[stepIndex] ?? ONBOARDING_STEPS[0];
  const isFirst = stepIndex === 0;
  const isLast = stepIndex === ONBOARDING_STEPS.length - 1;

  useEffect(() => {
    if (!onboardingOpen) return;
    closeBtnRef.current?.focus();

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setStepIndex(0);
        closeOnboarding(true);
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onboardingOpen, closeOnboarding]);

  if (!onboardingOpen) {
    return null;
  }

  function handleClose() {
    setStepIndex(0);
    closeOnboarding(true);
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="onboarding-title"
      aria-describedby="onboarding-desc"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/55 p-4"
    >
      <div className="w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-5 shadow-xl sm:p-6">
        <div className="flex items-start justify-between gap-3 border-b border-slate-100 pb-4">
          <div className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-[#0f2744] text-white">
              <ShieldCheckIcon className="h-4 w-4" />
            </span>
            <div>
              <h2 id="onboarding-title" className="text-base font-bold text-[#0f2744]">
                {copy.onboardingTitle}
              </h2>
              <p className="text-xs text-slate-500">
                {copy.onboardingStepLabel} {stepIndex + 1} / {ONBOARDING_STEPS.length}
              </p>
            </div>
          </div>

          <button
            ref={closeBtnRef}
            type="button"
            onClick={handleClose}
            aria-label={copy.onboardingSkipBtn}
            className="inline-flex min-h-[40px] min-w-[40px] items-center justify-center rounded-md border border-slate-200 text-slate-600 hover:bg-slate-50"
          >
            <CloseIcon className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
          <div
            role="group"
            aria-label={copy.languageLabel}
            className="inline-flex rounded-md border border-slate-200 bg-slate-50 p-0.5 text-xs"
          >
            {SUPPORTED_LANGUAGES.map((code) => (
              <button
                key={code}
                type="button"
                onClick={() => setLanguage(code)}
                aria-pressed={lang === code}
                className={`min-h-[36px] rounded px-2.5 py-1 font-medium transition-colors ${
                  lang === code
                    ? "bg-[#0f2744] text-white"
                    : "text-slate-700 hover:bg-slate-100"
                }`}
              >
                {LANGUAGE_LABELS[code].short}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-1.5" aria-hidden="true">
            {ONBOARDING_STEPS.map((s, idx) => (
              <span
                key={s.id}
                className={`h-2 rounded-full transition-all ${
                  idx === stepIndex ? "w-6 bg-[#1d4ed8]" : "w-2 bg-slate-200"
                }`}
              />
            ))}
          </div>
        </div>

        <div className="mt-5 rounded-xl border border-slate-200 bg-slate-50/70 p-4">
          <h3 className="text-base font-bold text-[#0f2744]">{step.title[lang]}</h3>
          <p id="onboarding-desc" className="mt-2 text-sm leading-relaxed text-slate-700">
            {step.description[lang]}
          </p>
          <p className="mt-3 rounded-md border border-sky-200 bg-sky-50 px-3 py-2 text-xs text-sky-950">
            {step.tip[lang]}
          </p>
          <div className="mt-3">
            <Link
              href={withLang(step.route, lang)}
              onClick={handleClose}
              className="text-xs font-semibold text-[#1d4ed8] hover:underline"
            >
              {step.route} →
            </Link>
          </div>
        </div>

        <div className="mt-5 flex flex-wrap items-center justify-between gap-2 pt-1">
          <button
            type="button"
            onClick={handleClose}
            className="min-h-[44px] rounded-md border border-slate-300 bg-white px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            {copy.onboardingSkipBtn}
          </button>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setStepIndex((prev) => prevOnboardingStep(prev))}
              disabled={isFirst}
              className="min-h-[44px] rounded-md border border-slate-300 bg-white px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {copy.onboardingBackBtn}
            </button>

            {isLast ? (
              <button
                type="button"
                onClick={handleClose}
                className="min-h-[44px] rounded-md bg-[#1d4ed8] px-5 py-2 text-xs font-semibold text-white hover:bg-blue-800"
              >
                {copy.onboardingFinishBtn}
              </button>
            ) : (
              <button
                type="button"
                onClick={() => setStepIndex((prev) => nextOnboardingStep(prev))}
                className="min-h-[44px] rounded-md bg-[#0f2744] px-5 py-2 text-xs font-semibold text-white hover:bg-[#1a3a5f]"
              >
                {copy.onboardingNextBtn}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
