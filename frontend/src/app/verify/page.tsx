import Link from "next/link";

import { ShieldCheckIcon } from "@/components/ui/Icons";
import { StateBanner } from "@/components/ui/StateBanner";
import { MessageVerifier } from "@/components/verify/MessageVerifier";
import { parseLanguage, UI_COPY, withLang } from "@/lib/i18n";

export const dynamic = "force-dynamic";

export default async function VerifyPage({
  searchParams,
}: {
  searchParams: Promise<{ lang?: string | string[] }>;
}) {
  const params = await searchParams;
  const lang = parseLanguage(params.lang);
  const copy = UI_COPY[lang];

  return (
    <div className="mx-auto max-w-4xl px-4 py-8 sm:px-6 sm:py-10">
      <nav aria-label="Breadcrumb" className="text-xs text-slate-500">
        <Link href={withLang("/", lang)} className="hover:text-[#0f2744]">
          {copy.navHome}
        </Link>{" "}
        / <span className="font-medium text-slate-800">{copy.navVerify}</span>
      </nav>

      <header className="mt-4 flex items-start gap-3.5">
        <span className="mt-0.5 flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#0f2744] to-[#1d4ed8] text-white shadow-xs">
          <ShieldCheckIcon className="h-5 w-5" />
        </span>
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[#0f2744] sm:text-3xl">
            {copy.verifyTitle}
          </h1>
          <p className="mt-1.5 text-sm leading-relaxed text-slate-600 sm:text-base">
            {copy.verifySubtitle}
          </p>
        </div>
      </header>

      {lang !== "en" ? (
        <div className="mt-4">
          <StateBanner tone="info" title={copy.langNoteTitle} description={copy.fallbackNotice} />
        </div>
      ) : null}

      <div className="mt-6">
        <MessageVerifier initialLang={lang} />
      </div>

      <section className="mt-6 flex flex-col items-start justify-between gap-3 rounded-2xl border border-blue-200/80 bg-blue-50/50 p-4 sm:flex-row sm:items-center sm:p-5">
        <div className="min-w-0">
          <h2 className="text-sm font-bold text-[#0f2744] sm:text-base">{copy.r2EvalLinkTitle}</h2>
          <p className="mt-0.5 text-xs leading-relaxed text-slate-600 sm:text-sm">
            {copy.r2EvalLinkSubtitle}
          </p>
        </div>
        <Link
          href={withLang("/verify/evaluation", lang)}
          className="inline-flex min-h-[40px] shrink-0 items-center justify-center rounded-lg bg-[#0f2744] px-4 text-xs font-semibold text-white transition-colors hover:bg-[#1d4ed8] sm:text-sm"
        >
          {copy.r2EvalLinkBtn}
        </Link>
      </section>
    </div>
  );
}
