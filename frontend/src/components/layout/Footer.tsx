"use client";

import Link from "next/link";

import { useLanguage } from "@/components/i18n/LanguageProvider";
import { ShieldCheckIcon } from "@/components/ui/Icons";
import { UI_COPY, withLang } from "@/lib/i18n";

export function Footer() {
  const { lang, openOnboarding } = useLanguage();
  const copy = UI_COPY[lang];

  return (
    <footer className="mt-12 border-t border-slate-200 bg-white">
      <div className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-10 text-sm text-slate-600 md:flex-row md:items-center md:justify-between sm:px-6">
        <div className="flex items-start gap-3">
          <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#0f2744] text-white">
            <ShieldCheckIcon className="h-4 w-4" />
          </span>
          <div>
            <p className="font-bold text-[#0f2744]">SchemeProof AI</p>
            <p className="mt-0.5 text-xs font-medium text-slate-500">{copy.tagline}</p>
          </div>
        </div>

        <p className="max-w-lg text-xs leading-relaxed text-slate-500">{copy.footerDisclaimer}</p>

        <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-xs font-medium text-slate-600">
          <Link href={withLang("/", lang)} className="inline-flex min-h-[36px] items-center transition-colors hover:text-[#1d4ed8]">
            {copy.navHome}
          </Link>
          <Link href={withLang("/schemes", lang)} className="inline-flex min-h-[36px] items-center transition-colors hover:text-[#1d4ed8]">
            {copy.navSchemes}
          </Link>
          <Link href={withLang("/verify", lang)} className="inline-flex min-h-[36px] items-center transition-colors hover:text-[#1d4ed8]">
            {copy.navVerify}
          </Link>
          <Link href={withLang("/assistant", lang)} className="inline-flex min-h-[36px] items-center transition-colors hover:text-[#1d4ed8]">
            {copy.navAssistant}
          </Link>
          <button
            type="button"
            onClick={openOnboarding}
            className="inline-flex min-h-[36px] items-center rounded-md border border-slate-200 bg-slate-50 px-2.5 font-medium text-[#0f2744] transition-colors hover:border-blue-200 hover:bg-blue-50 hover:text-[#1d4ed8]"
          >
            {copy.navGuide}
          </button>
        </div>
      </div>
    </footer>
  );
}
