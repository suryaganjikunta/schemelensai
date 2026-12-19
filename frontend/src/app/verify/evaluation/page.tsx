import Link from "next/link";

import { ShieldCheckIcon } from "@/components/ui/Icons";
import { MessageVerifier } from "@/components/verify/MessageVerifier";
import { R2EvaluationDashboard } from "@/components/verify/R2EvaluationDashboard";
import { parseLanguage, UI_COPY, withLang } from "@/lib/i18n";

export const dynamic = "force-dynamic";

export default async function R2EvaluationPage({
  searchParams,
}: {
  searchParams: Promise<{ lang?: string | string[] }>;
}) {
  const params = await searchParams;
  const lang = parseLanguage(params.lang);
  const copy = UI_COPY[lang];

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6 sm:py-10">
      <nav aria-label="Breadcrumb" className="text-xs text-slate-500">
        <Link href={withLang("/", lang)} className="hover:text-[#0f2744]">
          {copy.navHome}
        </Link>{" "}
        /{" "}
        <Link href={withLang("/verify", lang)} className="hover:text-[#0f2744]">
          {copy.navVerify}
        </Link>{" "}
        / <span className="font-medium text-slate-800">{copy.r2EvalLinkBtn}</span>
      </nav>

      <header className="mt-4 flex items-start gap-3.5">
        <span className="mt-0.5 flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#0f2744] to-[#1d4ed8] text-white shadow-xs">
          <ShieldCheckIcon className="h-5 w-5" />
        </span>
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[#0f2744] sm:text-3xl">
            {copy.r2EvalTitle}
          </h1>
          <p className="mt-1.5 text-sm leading-relaxed text-slate-600 sm:text-base">
            {copy.r2EvalSubtitle}
          </p>
        </div>
      </header>

      <div className="mt-6">
        <R2EvaluationDashboard />
      </div>

      <section className="mt-10 border-t border-slate-200 pt-8">
        <h2 className="text-xl font-bold tracking-tight text-[#0f2744]">
          {copy.r2EvalLiveAnalyzeTitle}
        </h2>
        <p className="mt-1 text-sm text-slate-600">{copy.r2EvalLiveAnalyzeSubtitle}</p>
        <div className="mt-4">
          <MessageVerifier initialLang={lang} />
        </div>
      </section>
    </div>
  );
}
