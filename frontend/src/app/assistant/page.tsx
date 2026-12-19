import Link from "next/link";

import { AssistantStatusCard } from "@/components/assistant/AssistantStatusCard";
import { SchemeAssistant } from "@/components/assistant/SchemeAssistant";
import { SparklesIcon } from "@/components/ui/Icons";
import { StateBanner } from "@/components/ui/StateBanner";
import { parseLanguage, UI_COPY, withLang } from "@/lib/i18n";
import { getAssistantStatus, getSchemes } from "@/services/api";

export const dynamic = "force-dynamic";

export default async function AssistantPage({
  searchParams,
}: {
  searchParams: Promise<{ lang?: string | string[] }>;
}) {
  const params = await searchParams;
  const lang = parseLanguage(params.lang);
  const copy = UI_COPY[lang];

  const [statusResult, schemesResult] = await Promise.all([
    getAssistantStatus(),
    getSchemes({ limit: 20 }),
  ]);

  const availableSchemes = schemesResult.ok ? schemesResult.data.items : [];

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6 sm:py-10">
      <nav aria-label="Breadcrumb" className="text-xs text-slate-500">
        <Link href={withLang("/", lang)} className="hover:text-[#0f2744]">
          {copy.navHome}
        </Link>{" "}
        / <span className="font-medium text-slate-800">{copy.navAssistant}</span>
      </nav>

      <header className="mt-4 flex items-start gap-3.5">
        <span className="mt-0.5 flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#0f2744] to-[#1d4ed8] text-white shadow-xs">
          <SparklesIcon className="h-5 w-5" />
        </span>
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[#0f2744] sm:text-3xl">
            {copy.assistantTitle}
          </h1>
          <p className="mt-1.5 max-w-3xl text-sm leading-relaxed text-slate-600 sm:text-base">
            {copy.assistantSubtitle}
          </p>
        </div>
      </header>

      <div className="mt-5">
        <AssistantStatusCard statusResult={statusResult} lang={lang} />
      </div>

      {!schemesResult.ok ? (
        <div className="mt-4">
          <StateBanner
            tone="warning"
            title={copy.statusUnavailable}
            description={schemesResult.message}
          />
        </div>
      ) : null}

      <div className="mt-6">
        <SchemeAssistant lang={lang} availableSchemes={availableSchemes} />
      </div>
    </div>
  );
}
