import Link from "next/link";

import { FraudAlertsDashboard } from "@/components/alerts/FraudAlertsDashboard";
import { AlertTriangleIcon } from "@/components/ui/Icons";
import { parseLanguage, UI_COPY, withLang } from "@/lib/i18n";

export const dynamic = "force-dynamic";

export default async function FraudAlertsPage({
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
        / <span className="font-medium text-slate-800">{copy.navAlerts}</span>
      </nav>

      <header className="mt-4 flex items-start gap-3.5">
        <span className="mt-0.5 flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-rose-600 to-amber-600 text-white shadow-xs">
          <AlertTriangleIcon className="h-5 w-5" />
        </span>
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[#0f2744] sm:text-3xl">
            {copy.alertsTitle}
          </h1>
          <p className="mt-1.5 text-sm leading-relaxed text-slate-600 sm:text-base">
            {copy.alertsSubtitle}
          </p>
        </div>
      </header>

      <div className="mt-6">
        <FraudAlertsDashboard />
      </div>
    </div>
  );
}
