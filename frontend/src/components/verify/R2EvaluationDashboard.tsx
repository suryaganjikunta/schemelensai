"use client";

import { useEffect, useState } from "react";

import { useLanguage } from "@/components/i18n/LanguageProvider";
import { AlertTriangleIcon, CheckCircleIcon, ShieldCheckIcon } from "@/components/ui/Icons";
import { StateBanner } from "@/components/ui/StateBanner";
import { UI_COPY } from "@/lib/i18n";
import type { ApiEnvelope, R2EvaluationMetrics } from "@/types/api";

const MODEL_ORDER: Array<{ key: string; shortLabel: string }> = [
  { key: "r2_hybrid", shortLabel: "R2 Hybrid Verifier" },
  { key: "r2_improved_linear", shortLabel: "R2 Linear + Subwords" },
  { key: "r2_classifier_only", shortLabel: "R2 Hybrid-Feature NB" },
  { key: "r2_lexical_only", shortLabel: "R2 Lexical-Only NB" },
  { key: "r1_rules_only", shortLabel: "R1 Rules Only" },
];

const TRUE_LABEL_ORDER = ["LIKELY_GENUINE", "MISLEADING", "LIKELY_FAKE"] as const;

function fmtPct(value: number): string {
  return `${(value * 100).toFixed(2)}%`;
}

function fmtDateUtc(iso: string): string {
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso;
  return parsed.toISOString().replace("T", " ").replace(".000Z", " UTC");
}

export function R2EvaluationDashboard() {
  const { lang } = useLanguage();
  const copy = UI_COPY[lang];

  const [metrics, setMetrics] = useState<R2EvaluationMetrics | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [selectedModelKey, setSelectedModelKey] = useState<string>("r2_hybrid");
  const [selectedSuiteView, setSelectedSuiteView] = useState<
    "independent" | "group_test" | "baseline_v2"
  >("independent");

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setErrorMsg(null);
      try {
        const res = await fetch("/api/verify/evaluation", { cache: "no-store" });
        const body = (await res.json()) as Partial<ApiEnvelope<R2EvaluationMetrics>>;
        if (!active) return;
        if (!res.ok || body.success !== true || !body.data) {
          setErrorMsg(
            body.success === false && body.error?.message
              ? body.error.message
              : copy.r2EvalErrorBody,
          );
          setMetrics(null);
        } else {
          setMetrics(body.data);
        }
      } catch {
        if (!active) return;
        setErrorMsg(copy.r2EvalErrorBody);
        setMetrics(null);
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [copy.r2EvalErrorBody]);

  if (loading) {
    return (
      <div
        className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs"
        role="status"
        aria-live="polite"
      >
        <p className="text-sm font-medium text-slate-600">{copy.r2EvalLoading}</p>
        <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
          {[0, 1, 2, 3].map((idx) => (
            <div key={idx} className="h-20 animate-pulse rounded-xl bg-slate-100" />
          ))}
        </div>
      </div>
    );
  }

  if (errorMsg || !metrics) {
    return (
      <StateBanner
        tone="error"
        title={copy.r2EvalErrorTitle}
        description={errorMsg || copy.r2EvalErrorBody}
      />
    );
  }

  const v3 = metrics.v3_benchmark ?? null;
  const effectiveSuiteView = v3 ? selectedSuiteView : "baseline_v2";
  const isV3View = effectiveSuiteView !== "baseline_v2" && v3 !== null;
  const currentV3Block =
    effectiveSuiteView === "independent" && v3
      ? v3.independent_test
      : effectiveSuiteView === "group_test" && v3
        ? v3.group_held_out_test
        : null;
  const currentModelsMap = currentV3Block ? currentV3Block.models : metrics.models;

  const availableModels = MODEL_ORDER.filter((m) => Boolean(currentModelsMap[m.key]));
  const activeKey = currentModelsMap[selectedModelKey]
    ? selectedModelKey
    : availableModels[0]?.key || "r2_hybrid";
  const activeModel = currentModelsMap[activeKey];
  const isLiveModel = (modelKey: string) =>
    effectiveSuiteView === "baseline_v2" && modelKey === "r2_hybrid";

  const activeDatasetVersion = isV3View ? v3.dataset_version : metrics.dataset_version;
  const activeTotalRecords = isV3View
    ? effectiveSuiteView === "independent"
      ? v3.independent_records
      : v3.total_records
    : metrics.total_records;
  const activeSplitText = isV3View
    ? effectiveSuiteView === "independent"
      ? `0 / ${v3.independent_records}`
      : `${v3.split_sizes.train} / ${v3.split_sizes.test}`
    : `${metrics.train_count} / ${metrics.test_count}`;
  const activeProvenance = isV3View
    ? effectiveSuiteView === "independent"
      ? v3.independent_provenance_distribution
      : v3.provenance_distribution
    : metrics.provenance_distribution;
  const activeLangLabelDist = isV3View ? v3.language_label_distribution : metrics.language_label_distribution;
  const activeCvModels = isV3View
    ? [
        v3.train_only_group_cv.lexical_only,
        v3.train_only_group_cv.hybrid_feature,
        v3.train_only_group_cv.improved_linear,
      ]
    : [
        metrics.cross_validation.lexical_only,
        metrics.cross_validation.hybrid_feature,
        ...(metrics.cross_validation.improved_linear
          ? [metrics.cross_validation.improved_linear]
          : []),
      ];
  const activeCalibration = currentV3Block
    ? currentV3Block.calibration_comparison
    : metrics.calibration_comparison;
  const activePerLang = currentV3Block
    ? currentV3Block.per_language_metrics
    : metrics.per_language_metrics;

  const leakage = metrics.leakage_checks;
  const zeroLeakage = isV3View
    ? v3.leakage_checks.exact_id_overlap === 0 &&
      v3.leakage_checks.exact_text_overlap === 0 &&
      v3.leakage_checks.group_overlap_train_test === 0 &&
      v3.leakage_checks.group_overlap_v3_independent === 0 &&
      v3.leakage_checks.template_overlap_train_test === 0 &&
      v3.leakage_checks.template_overlap_v3_independent === 0 &&
      v3.leakage_checks.near_dup_0_80_train_test === 0 &&
      v3.leakage_checks.near_dup_0_80_v3_independent === 0 &&
      v3.leakage_checks.overlap_with_v2_held_out_test === 0
    : leakage.exact_id_overlap === 0 &&
      leakage.exact_text_overlap === 0 &&
      leakage.near_duplicate_count_0_92 === 0 &&
      leakage.cross_split_near_duplicate_count_0_80 === 0 &&
      leakage.cross_split_template_overlap_count === 0;

  return (
    <div className="space-y-6">
      {/* Live Production API Runtime vs Offline Benchmark Card */}
      {metrics.production_runtime_metadata ? (
        <section className="rounded-2xl border border-blue-200 bg-blue-50/60 p-4 text-xs shadow-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-bold text-[#0f2744]">{copy.r2EvalRuntimeCardTitle}</h2>
            <span className="rounded-full bg-emerald-700 px-2.5 py-0.5 text-[10px] font-bold tracking-wide text-white">
              {copy.r2EvalLiveApiBadge}: POST /api/v1/verify
            </span>
          </div>
          <p className="mt-1.5 text-slate-800">
            <strong>{metrics.production_runtime_metadata.active_pipeline}</strong> ·{" "}
            {metrics.production_runtime_metadata.active_training_split} · T=
            {metrics.production_runtime_metadata.active_calibration_temperature.toFixed(2)}
          </p>
          <p className="mt-1 leading-relaxed text-slate-700">
            {metrics.production_runtime_metadata.offline_vs_live_note}
          </p>
        </section>
      ) : null}

      {/* Prominent Controlled vs Real-World Separation Banner */}
      {v3 ? (
        <StateBanner
          tone="warning"
          title={copy.r2EvalControlledBannerTitle}
          description={v3.controlled_vs_real_world_note}
        />
      ) : null}

      {/* Benchmark Suite View Toggle */}
      {v3 ? (
        <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="flex flex-wrap gap-2" role="tablist" aria-label="Evaluation Benchmark View">
            {[
              { id: "independent" as const, label: `${copy.r2EvalViewIndep} (n=${v3.independent_records})` },
              { id: "group_test" as const, label: `${copy.r2EvalViewGroupTest} (n=${v3.split_sizes.test})` },
              { id: "baseline_v2" as const, label: `${copy.r2EvalViewBaselineV2} (n=${metrics.test_count})` },
            ].map((tab) => {
              const active = effectiveSuiteView === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => setSelectedSuiteView(tab.id)}
                  className={`min-h-[40px] rounded-lg px-3.5 text-xs font-semibold transition-colors sm:text-sm ${
                    active
                      ? "bg-[#1d4ed8] text-white shadow-xs"
                      : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>
          <div className="mt-3 grid grid-cols-2 gap-2.5 text-xs sm:grid-cols-4">
            <div className="rounded-lg border border-slate-100 bg-slate-50 p-2.5">
              <p className="text-slate-500">v3 Main Corpus</p>
              <p className="mt-0.5 text-sm font-bold text-[#0f2744]">
                {v3.total_records} ({v3.unique_campaign_groups} groups)
              </p>
            </div>
            <div className="rounded-lg border border-amber-100 bg-amber-50/60 p-2.5">
              <p className="text-amber-900">{copy.r2EvalSyntheticPctLabel} (v3 / indep)</p>
              <p className="mt-0.5 text-sm font-bold text-amber-950">
                {v3.synthetic_percentage}% / {v3.independent_synthetic_percentage}%
              </p>
            </div>
            <div className="rounded-lg border border-slate-100 bg-slate-50 p-2.5">
              <p className="text-slate-500">Split (Tr / Va / Te / Ind)</p>
              <p className="mt-0.5 text-sm font-bold text-[#0f2744]">
                {v3.split_sizes.train} / {v3.split_sizes.val} / {v3.split_sizes.test} /{" "}
                {v3.split_sizes.independent_test}
              </p>
            </div>
            <div className="rounded-lg border border-emerald-100 bg-emerald-50/70 p-2.5">
              <p className="text-emerald-900">{copy.r2EvalSplitMethodTitle}</p>
              <p className="mt-0.5 text-xs font-semibold text-emerald-950">
                0 grp · 0 tmpl · 0 v2-test
              </p>
            </div>
          </div>
        </section>
      ) : null}

      {/* Dataset Metadata Strip */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
          <div className="min-w-0 rounded-xl border border-slate-100 bg-slate-50 p-3">
            <p className="text-xs font-medium text-slate-500">{copy.r2EvalDatasetVersionLabel}</p>
            <p className="mt-1 text-base font-bold text-[#0f2744]">v{activeDatasetVersion}</p>
          </div>
          <div className="min-w-0 rounded-xl border border-slate-100 bg-slate-50 p-3">
            <p className="text-xs font-medium text-slate-500">{copy.r2EvalTotalSamplesLabel}</p>
            <p className="mt-1 text-base font-bold text-[#0f2744]">{activeTotalRecords}</p>
          </div>
          <div className="min-w-0 rounded-xl border border-slate-100 bg-slate-50 p-3">
            <p className="text-xs font-medium text-slate-500">{copy.r2EvalSplitLabel}</p>
            <p className="mt-1 text-base font-bold text-[#0f2744]">{activeSplitText}</p>
            <p className="text-[11px] text-slate-500">
              {copy.r2EvalSeedLabel}={metrics.seed}
            </p>
          </div>
          <div className="min-w-0 rounded-xl border border-slate-100 bg-slate-50 p-3">
            <p className="text-xs font-medium text-slate-500">{copy.r2EvalSchemesLabel}</p>
            <p className="mt-1 text-base font-bold text-[#0f2744]">
              {metrics.schemes_covered_count} / 21
            </p>
          </div>
          <div className="col-span-2 min-w-0 rounded-xl border border-slate-100 bg-slate-50 p-3 sm:col-span-1">
            <p className="text-xs font-medium text-slate-500">{copy.r2EvalEvaluatedAtLabel}</p>
            <p className="mt-1 break-words text-xs font-semibold text-[#0f2744]">
              {fmtDateUtc(metrics.evaluated_at)}
            </p>
          </div>
        </div>

        {/* Leakage Checks Bar */}
        <div
          className={`mt-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border px-3.5 py-2.5 text-xs ${
            zeroLeakage
              ? "border-emerald-200 bg-emerald-50 text-emerald-900"
              : "border-amber-200 bg-amber-50 text-amber-950"
          }`}
        >
          <span className="inline-flex items-center gap-1.5 font-semibold">
            {zeroLeakage ? (
              <CheckCircleIcon className="h-4 w-4 shrink-0" />
            ) : (
              <AlertTriangleIcon className="h-4 w-4 shrink-0" />
            )}
            {copy.r2EvalLeakageTitle}:{" "}
            {zeroLeakage ? copy.r2EvalLeakagePass : "Check counts"}
          </span>
          <span className="flex flex-wrap gap-3 font-medium">
            {isV3View ? (
              <>
                <span>
                  Groups: {v3.leakage_checks.group_overlap_train_test} /{" "}
                  {v3.leakage_checks.group_overlap_v3_independent}
                </span>
                <span>
                  {copy.r2EvalNearDupLabel}: {v3.leakage_checks.near_dup_0_80_train_test} /{" "}
                  {v3.leakage_checks.near_dup_0_80_v3_independent}
                </span>
                <span>
                  {copy.r2EvalTemplateOverlapLabel}: {v3.leakage_checks.template_overlap_train_test} /{" "}
                  {v3.leakage_checks.template_overlap_v3_independent}
                </span>
              </>
            ) : (
              <>
                <span>
                  IDs: {leakage.exact_id_overlap} · Text: {leakage.exact_text_overlap}
                </span>
                <span>
                  {copy.r2EvalNearDupLabel}: {leakage.cross_split_near_duplicate_count_0_80}
                </span>
                <span>
                  {copy.r2EvalTemplateOverlapLabel}: {leakage.cross_split_template_overlap_count}
                </span>
              </>
            )}
          </span>
        </div>
      </section>

      {/* Model Tabs & KPI Metrics */}
      {activeModel ? (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <div
            role="tablist"
            aria-label="R2 Models"
            className="flex flex-wrap gap-2 border-b border-slate-200 pb-3"
          >
            {availableModels.map((item) => {
              const isSelected = item.key === activeKey;
              const live = isLiveModel(item.key);
              return (
                <button
                  key={item.key}
                  type="button"
                  role="tab"
                  aria-selected={isSelected}
                  onClick={() => setSelectedModelKey(item.key)}
                  className={`inline-flex min-h-[38px] items-center gap-1.5 rounded-lg px-3.5 text-xs font-semibold transition-colors sm:text-sm ${
                    isSelected
                      ? "bg-[#0f2744] text-white shadow-xs"
                      : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                  }`}
                >
                  <span>{item.shortLabel}</span>
                  <span
                    className={`rounded px-1.5 py-0.5 text-[9px] font-bold tracking-wide ${
                      live
                        ? "bg-emerald-500 text-white"
                        : isSelected
                          ? "bg-white/20 text-white"
                          : "bg-slate-200 text-slate-700"
                    }`}
                  >
                    {live ? copy.r2EvalLiveApiBadge : copy.r2EvalOfflineOnlyBadge}
                  </span>
                </button>
              );
            })}
          </div>

          <div className="mt-4">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-bold text-[#0f2744] sm:text-lg">
                {activeModel.model_name}
              </h2>
              <span
                className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold tracking-wide ${
                  isLiveModel(activeKey)
                    ? "bg-emerald-100 text-emerald-900"
                    : "bg-slate-200 text-slate-700"
                }`}
              >
                {isLiveModel(activeKey) ? copy.r2EvalLiveApiBadge : copy.r2EvalOfflineOnlyBadge}
              </span>
            </div>
            <p className="mt-0.5 text-xs text-slate-500">
              {copy.r2EvalCorrectLabel}: {activeModel.correct} / {activeModel.total_evaluated} ·{" "}
              {copy.r2EvalLatencyLabel}: {activeModel.avg_latency_ms.toFixed(3)} ms
              {typeof activeModel.false_positives_genuine_flagged === "number"
                ? ` · ${copy.r2EvalFpLabel}: ${activeModel.false_positives_genuine_flagged}`
                : ""}
              {typeof activeModel.false_negatives_fake_missed_total === "number"
                ? ` · ${copy.r2EvalFnLabel}: ${activeModel.false_negatives_fake_missed_total}`
                : ""}
            </p>
            {activeModel.bootstrap_ci_95 ? (
              <p className="mt-1 text-[11px] font-medium text-slate-600">
                {copy.r2EvalCi95Label} (n={activeModel.bootstrap_ci_95.n_bootstrap}): Accuracy [
                {fmtPct(activeModel.bootstrap_ci_95.accuracy_ci[0])},{" "}
                {fmtPct(activeModel.bootstrap_ci_95.accuracy_ci[1])}] · Macro F1 [
                {activeModel.bootstrap_ci_95.macro_f1_ci[0].toFixed(4)},{" "}
                {activeModel.bootstrap_ci_95.macro_f1_ci[1].toFixed(4)}]
              </p>
            ) : null}

            <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
              <div className="rounded-xl border border-blue-200 bg-blue-50/70 p-3">
                <p className="text-[11px] font-medium text-blue-900">{copy.r2EvalAccuracyLabel}</p>
                <p className="mt-1 text-lg font-bold text-[#0f2744]">
                  {fmtPct(activeModel.accuracy)}
                </p>
              </div>
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-600">
                  {copy.r2EvalMacroPrecisionLabel}
                </p>
                <p className="mt-1 text-lg font-bold text-[#0f2744]">
                  {fmtPct(activeModel.macro_precision)}
                </p>
              </div>
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-600">
                  {copy.r2EvalMacroRecallLabel}
                </p>
                <p className="mt-1 text-lg font-bold text-[#0f2744]">
                  {fmtPct(activeModel.macro_recall)}
                </p>
              </div>
              <div className="rounded-xl border border-emerald-200 bg-emerald-50/80 p-3">
                <p className="text-[11px] font-medium text-emerald-900">
                  {copy.r2EvalMacroF1Label}
                </p>
                <p className="mt-1 text-lg font-bold text-emerald-950">
                  {fmtPct(activeModel.macro_f1)}
                </p>
              </div>
              <div className="rounded-xl border border-rose-200 bg-rose-50/70 p-3">
                <p className="text-[11px] font-medium text-rose-900">
                  {copy.r2EvalFakePrecisionLabel}
                </p>
                <p className="mt-1 text-lg font-bold text-rose-950">
                  {fmtPct(activeModel.fake_precision)}
                </p>
              </div>
              <div className="rounded-xl border border-rose-200 bg-rose-50/70 p-3">
                <p className="text-[11px] font-medium text-rose-900">
                  {copy.r2EvalFakeRecallLabel}
                </p>
                <p className="mt-1 text-lg font-bold text-rose-950">
                  {fmtPct(activeModel.fake_recall)}
                </p>
              </div>
            </div>
          </div>

          {/* Per-Class & Confusion Matrix */}
          <div className="mt-6 grid gap-6 lg:grid-cols-2">
            <div className="min-w-0">
              <h3 className="text-sm font-bold text-[#0f2744]">{copy.r2EvalPerClassTitle}</h3>
              <div className="mt-2 overflow-x-auto rounded-xl border border-slate-200">
                <table className="w-full min-w-[320px] border-collapse text-left text-xs sm:text-sm">
                  <thead className="bg-slate-50 text-slate-600">
                    <tr>
                      <th className="px-3 py-2 font-semibold">{copy.r2EvalColClass}</th>
                      <th className="px-2 py-2 text-right font-semibold">{copy.r2EvalColSupport}</th>
                      <th className="px-2 py-2 text-right font-semibold">{copy.r2EvalColPrecision}</th>
                      <th className="px-2 py-2 text-right font-semibold">{copy.r2EvalColRecall}</th>
                      <th className="px-3 py-2 text-right font-semibold">{copy.r2EvalColF1}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {TRUE_LABEL_ORDER.map((lbl) => {
                      const row = activeModel.per_class[lbl];
                      if (!row) return null;
                      return (
                        <tr key={lbl} className="bg-white">
                          <td className="px-3 py-2 font-mono text-[11px] font-semibold text-slate-800 sm:text-xs">
                            {lbl}
                          </td>
                          <td className="px-2 py-2 text-right text-slate-600">{row.support}</td>
                          <td className="px-2 py-2 text-right text-slate-800">
                            {row.precision.toFixed(4)}
                          </td>
                          <td className="px-2 py-2 text-right text-slate-800">
                            {row.recall.toFixed(4)}
                          </td>
                          <td className="px-3 py-2 text-right font-semibold text-[#0f2744]">
                            {row.f1.toFixed(4)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="min-w-0">
              <h3 className="text-sm font-bold text-[#0f2744]">{copy.r2EvalConfusionTitle}</h3>
              <p className="text-[11px] text-slate-500">{copy.r2EvalConfusionNote}</p>
              <div className="mt-2 overflow-x-auto rounded-xl border border-slate-200">
                <table className="w-full min-w-[340px] border-collapse text-left text-xs">
                  <thead className="bg-slate-50 text-slate-600">
                    <tr>
                      <th className="px-2.5 py-2 font-semibold">{copy.r2EvalColTruePred}</th>
                      {activeModel.predicted_columns.map((col) => (
                        <th key={col} className="px-2 py-2 text-center font-mono text-[10px] font-semibold">
                          {col.replace("LIKELY_", "").replace("UNKNOWN_NEEDS_REVIEW", "UNKNOWN")}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {TRUE_LABEL_ORDER.map((trueLbl) => (
                      <tr key={trueLbl} className="bg-white">
                        <td className="px-2.5 py-2 font-mono text-[11px] font-semibold text-slate-800">
                          {trueLbl.replace("LIKELY_", "")}
                        </td>
                        {activeModel.predicted_columns.map((predCol) => {
                          const count = activeModel.confusion_matrix[trueLbl]?.[predCol] ?? 0;
                          const isDiag = trueLbl === predCol;
                          const tone = isDiag
                            ? "bg-emerald-100 font-bold text-emerald-950"
                            : count > 0
                              ? "bg-amber-100 font-semibold text-amber-950"
                              : "text-slate-400";
                          return (
                            <td key={predCol} className={`px-2 py-2 text-center ${tone}`}>
                              {count}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </section>
      ) : null}

      {/* Provenance, Language Breakdown & 5-Fold CV */}
      <div className="grid gap-6 md:grid-cols-2">
        <section className="min-w-0 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <h3 className="flex items-center gap-2 text-sm font-bold text-[#0f2744]">
            <ShieldCheckIcon className="h-4 w-4 text-[#1d4ed8]" />
            {copy.r2EvalProvenanceTitle}
          </h3>
          <dl className="mt-3 space-y-2 text-xs sm:text-sm">
            {[
              {
                label: copy.r2EvalProvOfficial,
                val: activeProvenance.VERIFIED_OFFICIAL_EXCERPT ?? 0,
              },
              {
                label: copy.r2EvalProvManual,
                val: activeProvenance.MANUALLY_AUTHORED ?? 0,
              },
              {
                label: copy.r2EvalProvSynthetic,
                val: activeProvenance.SYNTHETIC_ADVERSARIAL ?? 0,
              },
            ].map((item) => {
              const pct = activeTotalRecords
                ? Math.round((item.val / activeTotalRecords) * 100)
                : 0;
              return (
                <div key={item.label}>
                  <div className="flex items-center justify-between gap-2">
                    <dt className="text-slate-700">{item.label}</dt>
                    <dd className="font-semibold text-[#0f2744]">
                      {item.val} ({pct}%)
                    </dd>
                  </div>
                  <div className="mt-1 h-2 w-full overflow-hidden rounded-full bg-slate-100">
                    <div
                      className="h-full rounded-full bg-[#1d4ed8]"
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </dl>
        </section>

        <section className="min-w-0 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <h3 className="text-sm font-bold text-[#0f2744]">{copy.r2EvalLanguageTitle}</h3>
          <div className="mt-3 overflow-x-auto rounded-xl border border-slate-200">
            <table className="w-full min-w-[260px] border-collapse text-left text-xs">
              <thead className="bg-slate-50 text-slate-600">
                <tr>
                  <th className="px-3 py-2 font-semibold">{copy.languageLabel}</th>
                  <th className="px-2 py-2 text-right font-semibold">GENUINE</th>
                  <th className="px-2 py-2 text-right font-semibold">MISLEADING</th>
                  <th className="px-3 py-2 text-right font-semibold">FAKE</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {Object.entries(activeLangLabelDist).map(([code, counts]) => (
                  <tr key={code} className="bg-white">
                    <td className="px-3 py-2 font-mono font-semibold uppercase text-slate-800">
                      {code}
                    </td>
                    <td className="px-2 py-2 text-right text-slate-700">
                      {counts.LIKELY_GENUINE ?? 0}
                    </td>
                    <td className="px-2 py-2 text-right text-slate-700">
                      {counts.MISLEADING ?? 0}
                    </td>
                    <td className="px-3 py-2 text-right text-slate-700">
                      {counts.LIKELY_FAKE ?? 0}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      {/* 5-Fold Cross-Validation */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <h3 className="text-sm font-bold text-[#0f2744]">{copy.r2EvalCvTitle}</h3>
        <div className="mt-3 overflow-x-auto rounded-xl border border-slate-200">
          <table className="w-full min-w-[360px] border-collapse text-left text-xs sm:text-sm">
            <thead className="bg-slate-50 text-slate-600">
              <tr>
                <th className="px-3 py-2 font-semibold">{copy.r2EvalColModel}</th>
                <th className="px-2 py-2 text-right font-semibold">{copy.r2EvalColFolds}</th>
                <th className="px-2 py-2 text-right font-semibold">{copy.r2EvalColMeanAcc}</th>
                <th className="px-3 py-2 text-right font-semibold">{copy.r2EvalColMeanF1}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {activeCvModels.map((cv) => (
                  <tr key={cv.model_name} className="bg-white">
                    <td className="px-3 py-2 font-medium text-slate-800">{cv.model_name}</td>
                    <td className="px-2 py-2 text-right text-slate-600">{cv.k_folds}</td>
                    <td className="px-2 py-2 text-right text-slate-800">
                      {cv.mean_accuracy.toFixed(4)} ± {cv.std_accuracy.toFixed(4)}
                    </td>
                    <td className="px-3 py-2 text-right font-semibold text-[#0f2744]">
                      {cv.mean_macro_f1.toFixed(4)} ± {cv.std_macro_f1.toFixed(4)}
                    </td>
                  </tr>
                ),
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* Pre-Upgrade vs Post-Upgrade Held-Out Comparison */}
      {metrics.baseline_vs_improved ? (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <h3 className="text-sm font-bold text-[#0f2744]">{copy.r2EvalDeltaTitle}</h3>
          <p className="mt-0.5 text-[11px] text-slate-500">
            {metrics.baseline_vs_improved.reference_label}
          </p>
          <div className="mt-3 overflow-x-auto rounded-xl border border-slate-200">
            <table className="w-full min-w-[340px] border-collapse text-left text-xs sm:text-sm">
              <thead className="bg-slate-50 text-slate-600">
                <tr>
                  <th className="px-3 py-2 font-semibold">Metric</th>
                  <th className="px-3 py-2 text-right font-semibold">Baseline</th>
                  <th className="px-3 py-2 text-right font-semibold">Current</th>
                  <th className="px-3 py-2 text-right font-semibold">Delta</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {[
                  {
                    label: "Macro F1",
                    base: metrics.baseline_vs_improved.baseline_hybrid_verifier_f1,
                    curr: metrics.baseline_vs_improved.improved_hybrid_verifier_f1,
                    delta: metrics.baseline_vs_improved.delta_f1,
                  },
                  {
                    label: "Accuracy",
                    base: metrics.baseline_vs_improved.baseline_hybrid_verifier_acc,
                    curr: metrics.baseline_vs_improved.improved_hybrid_verifier_acc,
                    delta: metrics.baseline_vs_improved.delta_acc,
                  },
                  {
                    label: "FAKE Precision",
                    base: metrics.baseline_vs_improved.baseline_hybrid_verifier_fake_precision,
                    curr: metrics.baseline_vs_improved.improved_hybrid_verifier_fake_precision,
                    delta: metrics.baseline_vs_improved.delta_fake_precision,
                  },
                  {
                    label: "FAKE Recall",
                    base: metrics.baseline_vs_improved.baseline_hybrid_verifier_fake_recall,
                    curr: metrics.baseline_vs_improved.improved_hybrid_verifier_fake_recall,
                    delta:
                      metrics.baseline_vs_improved.improved_hybrid_verifier_fake_recall -
                      metrics.baseline_vs_improved.baseline_hybrid_verifier_fake_recall,
                  },
                ].map((row) => (
                  <tr key={row.label} className="bg-white">
                    <td className="px-3 py-2 font-medium text-slate-800">{row.label}</td>
                    <td className="px-3 py-2 text-right text-slate-600">{fmtPct(row.base)}</td>
                    <td className="px-3 py-2 text-right font-semibold text-[#0f2744]">
                      {fmtPct(row.curr)}
                    </td>
                    <td
                      className={`px-3 py-2 text-right font-semibold ${
                        row.delta > 0
                          ? "text-emerald-700"
                          : row.delta < 0
                            ? "text-rose-700"
                            : "text-slate-500"
                      }`}
                    >
                      {row.delta >= 0 ? "+" : ""}
                      {(row.delta * 100).toFixed(2)}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      {/* Calibration & Per-Language Performance */}
      {activeCalibration || activePerLang ? (
        <div className="grid gap-6 md:grid-cols-2">
          {activeCalibration ? (
            <section className="min-w-0 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <h3 className="text-sm font-bold text-[#0f2744]">{copy.r2EvalCalibrationTitle}</h3>
              <div className="mt-3 overflow-x-auto rounded-xl border border-slate-200">
                <table className="w-full min-w-[260px] border-collapse text-left text-xs">
                  <thead className="bg-slate-50 text-slate-600">
                    <tr>
                      <th className="px-3 py-2 font-semibold">{copy.r2EvalColModel}</th>
                      <th className="px-2 py-2 text-right font-semibold">
                        {copy.r2EvalBrierLabel}
                      </th>
                      <th className="px-2 py-2 text-right font-semibold">{copy.r2EvalEceLabel}</th>
                      <th className="px-3 py-2 text-right font-semibold">{copy.r2EvalTempLabel}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    <tr className="bg-white">
                      <td className="px-3 py-2 font-medium text-slate-800">Hybrid NB</td>
                      <td className="px-2 py-2 text-right text-slate-700">
                        {activeCalibration.baseline_hybrid_nb.brier_score.toFixed(4)}
                      </td>
                      <td className="px-2 py-2 text-right text-slate-700">
                        {activeCalibration.baseline_hybrid_nb.ece.toFixed(4)}
                      </td>
                      <td className="px-3 py-2 text-right text-slate-600">
                        {activeCalibration.baseline_hybrid_nb.temperature.toFixed(2)}
                      </td>
                    </tr>
                    <tr className="bg-white">
                      <td className="px-3 py-2 font-medium text-slate-800">Linear + Subwords</td>
                      <td className="px-2 py-2 text-right font-semibold text-[#0f2744]">
                        {activeCalibration.improved_linear.brier_score.toFixed(4)}
                      </td>
                      <td className="px-2 py-2 text-right font-semibold text-[#0f2744]">
                        {activeCalibration.improved_linear.ece.toFixed(4)}
                      </td>
                      <td className="px-3 py-2 text-right text-slate-600">
                        {activeCalibration.improved_linear.temperature.toFixed(2)}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <p className="mt-2 text-[11px] leading-relaxed text-slate-600">
                {activeCalibration.note}
              </p>
            </section>
          ) : null}

          {activePerLang ? (
            <section className="min-w-0 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <h3 className="text-sm font-bold text-[#0f2744]">{copy.r2EvalPerLangMetricsTitle}</h3>
              <div className="mt-3 overflow-x-auto rounded-xl border border-slate-200">
                <table className="w-full min-w-[260px] border-collapse text-left text-xs">
                  <thead className="bg-slate-50 text-slate-600">
                    <tr>
                      <th className="px-3 py-2 font-semibold">{copy.languageLabel}</th>
                      <th className="px-2 py-2 text-right font-semibold">n</th>
                      <th className="px-2 py-2 text-right font-semibold">Acc</th>
                      <th className="px-3 py-2 text-right font-semibold">F1</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {Object.entries(activePerLang).map(([langKey, stats]) => (
                      <tr key={langKey} className="bg-white">
                        <td className="px-3 py-2">
                          <span className="font-mono font-semibold uppercase text-slate-800">
                            {langKey}
                          </span>
                          {stats.low_support_warning ? (
                            <span className="ml-1.5 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-900">
                              {copy.r2EvalLowSupportTag}
                            </span>
                          ) : null}
                        </td>
                        <td className="px-2 py-2 text-right text-slate-600">{stats.support}</td>
                        <td className="px-2 py-2 text-right text-slate-700">
                          {fmtPct(stats.accuracy)}
                        </td>
                        <td className="px-3 py-2 text-right font-semibold text-[#0f2744]">
                          {stats.macro_f1.toFixed(4)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          ) : null}
        </div>
      ) : null}

      {/* v3.0.0 Robustness & Phase 1 Audit Summary */}
      {v3 ? (
        <div className="grid gap-6 md:grid-cols-2">
          <section className="min-w-0 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <h3 className="text-sm font-bold text-[#0f2744]">{copy.r2EvalRobustnessTitle}</h3>
            <div className="mt-3 grid grid-cols-2 gap-2.5 text-xs">
              <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 p-2.5">
                <p className="text-emerald-900">Cases Passed</p>
                <p className="mt-0.5 text-base font-bold text-emerald-950">
                  {v3.robustness_audit.passed_cases} / {v3.robustness_audit.total_cases}
                </p>
              </div>
              <div className="rounded-lg border border-blue-200 bg-blue-50/70 p-2.5">
                <p className="text-blue-900">{copy.r2EvalInvarianceLabel}</p>
                <p className="mt-0.5 text-base font-bold text-[#0f2744]">
                  {v3.robustness_audit.invariance_pairs_consistent} /{" "}
                  {v3.robustness_audit.invariance_pairs_total}
                </p>
              </div>
            </div>
            <p className="mt-2.5 text-xs text-slate-600">
              {copy.r2EvalFpLabel}: <strong>{v3.robustness_audit.false_positives_genuine}</strong> ·{" "}
              {copy.r2EvalFnLabel}: <strong>{v3.robustness_audit.false_negatives_fake}</strong>
            </p>
            <ul className="mt-3 space-y-1 text-[11px] text-slate-600">
              {v3.limitations.map((lim) => (
                <li key={lim} className="break-words">
                  • {lim}
                </li>
              ))}
            </ul>
          </section>

          <section className="min-w-0 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <h3 className="text-sm font-bold text-[#0f2744]">{copy.r2EvalV2AuditTitle}</h3>
            <p className="mt-1 text-xs text-slate-600">
              n={v3.dataset_audit_v2.total_records} · Synthetic:{" "}
              <strong>{v3.dataset_audit_v2.synthetic_percentage}%</strong> · Unscoped:{" "}
              <strong>{v3.dataset_audit_v2.unscoped_missing_scheme_count}</strong> · Source overlap:{" "}
              <strong>{v3.dataset_audit_v2.source_ref_overlap_across_split}</strong>
            </p>
            <ul className="mt-3 space-y-1.5 text-xs text-slate-700">
              {v3.dataset_audit_v2.key_weaknesses.map((w) => (
                <li key={w} className="break-words">
                  • {w}
                </li>
              ))}
            </ul>
          </section>
        </div>
      ) : null}

      {/* Honesty Disclosure */}
      <StateBanner
        tone="warning"
        title={copy.r2EvalHonestyTitle}
        description={metrics.honesty_disclosure}
      />
    </div>
  );
}
