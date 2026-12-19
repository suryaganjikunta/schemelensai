import { ShieldCheckIcon, AlertTriangleIcon } from "@/components/ui/Icons";
import { StateBanner } from "@/components/ui/StateBanner";
import { UI_COPY } from "@/lib/i18n";
import type { ApiResult, AssistantStatus, Language } from "@/types/api";

export function AssistantStatusCard({
  statusResult,
  lang,
}: {
  statusResult: ApiResult<AssistantStatus>;
  lang: Language;
}) {
  const copy = UI_COPY[lang];

  if (!statusResult.ok) {
    return (
      <StateBanner
        tone="warning"
        title={copy.statusUnavailable}
        description={statusResult.message}
      />
    );
  }

  const status = statusResult.data;
  const isFallbackOnly = status.fallback_only || !status.llm_enabled;

  return (
    <div className="surface-card flex flex-wrap items-center justify-between gap-3 rounded-xl px-4 py-3.5 text-xs sm:px-5">
      <div className="flex flex-wrap items-center gap-2.5">
        <span
          className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 font-semibold ${
            isFallbackOnly
              ? "border-sky-200 bg-sky-50 text-sky-900"
              : "border-emerald-200 bg-emerald-50 text-emerald-800"
          }`}
        >
          {isFallbackOnly ? (
            <AlertTriangleIcon className="h-3.5 w-3.5" />
          ) : (
            <ShieldCheckIcon className="h-3.5 w-3.5" />
          )}
          {isFallbackOnly
            ? copy.statusRunningFallback
            : `${copy.statusRunningAi} (${status.configured_provider})`}
        </span>
        <span className="text-slate-600">{copy.assistantSubtitle}</span>
      </div>
      <span className="rounded-md bg-slate-100 px-2.5 py-1 text-slate-600">
        {copy.languageLabel}: <strong className="text-[#0f2744]">EN · తెలుగు · हिन्दी</strong>
      </span>
    </div>
  );
}
