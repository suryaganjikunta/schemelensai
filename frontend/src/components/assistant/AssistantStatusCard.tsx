import { ShieldCheckIcon, AlertTriangleIcon } from "@/components/ui/Icons";
import { StateBanner } from "@/components/ui/StateBanner";
import type { ApiResult, AssistantStatus, Language } from "@/types/api";

export function AssistantStatusCard({
  statusResult,
  lang,
}: {
  statusResult: ApiResult<AssistantStatus>;
  lang: Language;
}) {
  if (!statusResult.ok) {
    return (
      <StateBanner
        tone="warning"
        title={
          lang === "te"
            ? "సహాయక స్థితి అందుబాటులో లేదు"
            : "Assistant service status unavailable"
        }
        description={statusResult.message}
      />
    );
  }

  const status = statusResult.data;
  const isFallbackOnly = status.fallback_only || !status.llm_enabled;

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs shadow-xs sm:px-5">
      <div className="flex flex-wrap items-center gap-2.5">
        <span
          className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-semibold ${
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
            ? lang === "te"
              ? "ఆఫ్‌లైన్ గ్రౌండెడ్ మోడ్ (Fallback)"
              : "Grounded Offline Fallback Mode"
            : lang === "te"
              ? `AI + సురక్షిత ఫాల్‌బ్యాక్ (${status.configured_provider})`
              : `AI Provider Configured (${status.configured_provider}) + Safe Fallback`}
        </span>
        <span className="text-slate-600">
          {isFallbackOnly
            ? lang === "te"
              ? "బాహ్య API కీ అవసరం లేకుండా డేటాబేస్ ఆధారిత సమాధానాలు అందుబాటులో ఉన్నాయి."
              : "Operating strictly from verified database records with zero paid API dependency."
            : lang === "te"
              ? "అందుబాటులో లేకపోతే స్వయంచాలకంగా డేటాబేస్ ఫాల్‌బ్యాక్ ఉపయోగించబడుతుంది."
              : "Automatically falls back to offline DB-grounded responses if upstream AI is unavailable."}
        </span>
      </div>
      <span className="text-slate-500">
        {lang === "te" ? "భాషలు:" : "Languages:"}{" "}
        <strong className="text-slate-800">EN · తెలుగు</strong>
      </span>
    </div>
  );
}
