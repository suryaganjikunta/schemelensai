import Link from "next/link";

import { AssistantStatusCard } from "@/components/assistant/AssistantStatusCard";
import { SchemeAssistant } from "@/components/assistant/SchemeAssistant";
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
        / <span className="text-slate-800">{copy.navAssistant}</span>
      </nav>

      <header className="mt-4">
        <h1 className="text-2xl font-bold tracking-tight text-[#0f2744] sm:text-3xl">
          {copy.assistantTitle}
        </h1>
        <p className="mt-2 max-w-3xl text-sm leading-relaxed text-slate-600 sm:text-base">
          {copy.assistantSubtitle}
        </p>
      </header>

      <div className="mt-5">
        <AssistantStatusCard statusResult={statusResult} lang={lang} />
      </div>

      {!schemesResult.ok ? (
        <div className="mt-4">
          <StateBanner
            tone="warning"
            title={
              lang === "te"
                ? "పథకాల డేటాబేస్ అందుబాటులో లేదు"
                : "Scheme database currently unavailable"
            }
            description={
              schemesResult.status === 503
                ? "The scheme database is currently unavailable (HTTP 503). Verify DATABASE_URL and connectivity before querying schemes."
                : schemesResult.message
            }
          />
        </div>
      ) : null}

      <div className="mt-6">
        <SchemeAssistant lang={lang} availableSchemes={availableSchemes} />
      </div>
    </div>
  );
}
