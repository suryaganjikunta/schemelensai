"use client";

import { useCallback, useEffect, useState } from "react";

import { StateBanner } from "@/components/ui/StateBanner";
import { UI_COPY } from "@/lib/i18n";
import type {
  AdminFraudReportList,
  AdminMonitoringSnapshot,
  ApiEnvelope,
  FraudModerationStatus,
  FraudReportItem,
  Language,
  SourceRegistryResponse,
} from "@/types/api";

export function AdminMonitoringPanels({
  lang,
  onAfterModeration,
}: {
  lang: Language;
  onAfterModeration?: () => void;
}) {
  const copy = UI_COPY[lang];
  const [monitoring, setMonitoring] = useState<AdminMonitoringSnapshot | null>(null);
  const [registry, setRegistry] = useState<SourceRegistryResponse | null>(null);
  const [reports, setReports] = useState<FraudReportItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [banner, setBanner] = useState<{ tone: "info" | "error"; text: string } | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [monRes, regRes, repRes] = await Promise.all([
        fetch("/api/admin/monitoring", { cache: "no-store" }),
        fetch("/api/sources/registry", { cache: "no-store" }),
        fetch("/api/admin/fraud-reports?limit=25&offset=0", { cache: "no-store" }),
      ]);
      const monBody = (await monRes.json()) as Partial<ApiEnvelope<AdminMonitoringSnapshot>>;
      const regBody = (await regRes.json()) as Partial<ApiEnvelope<SourceRegistryResponse>>;
      const repBody = (await repRes.json()) as Partial<ApiEnvelope<AdminFraudReportList>>;
      if (monRes.ok && monBody.success === true && monBody.data) setMonitoring(monBody.data);
      if (regRes.ok && regBody.success === true && regBody.data) setRegistry(regBody.data);
      if (repRes.ok && repBody.success === true && repBody.data) setReports(repBody.data.items);
    } catch {
      setBanner({ tone: "error", text: "Unable to load monitoring or moderation data." });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    const init = async () => {
      try {
        const [monRes, regRes, repRes] = await Promise.all([
          fetch("/api/admin/monitoring", { cache: "no-store" }),
          fetch("/api/sources/registry", { cache: "no-store" }),
          fetch("/api/admin/fraud-reports?limit=25&offset=0", { cache: "no-store" }),
        ]);
        const monBody = (await monRes.json()) as Partial<ApiEnvelope<AdminMonitoringSnapshot>>;
        const regBody = (await regRes.json()) as Partial<ApiEnvelope<SourceRegistryResponse>>;
        const repBody = (await repRes.json()) as Partial<ApiEnvelope<AdminFraudReportList>>;
        if (!active) return;
        if (monRes.ok && monBody.success === true && monBody.data) setMonitoring(monBody.data);
        if (regRes.ok && regBody.success === true && regBody.data) setRegistry(regBody.data);
        if (repRes.ok && repBody.success === true && repBody.data) setReports(repBody.data.items);
      } catch {
        if (active) {
          setBanner({ tone: "error", text: "Unable to load monitoring or moderation data." });
        }
      } finally {
        if (active) setLoading(false);
      }
    };
    void init();
    return () => {
      active = false;
    };
  }, []);

  async function moderate(reportId: string, nextStatus: FraudModerationStatus) {
    setBanner(null);
    try {
      const res = await fetch(`/api/admin/fraud-reports/${encodeURIComponent(reportId)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ moderation_status: nextStatus }),
        cache: "no-store",
      });
      if (!res.ok) {
        setBanner({ tone: "error", text: `Moderation failed (HTTP ${res.status}).` });
        return;
      }
      setBanner({ tone: "info", text: `Report updated to ${nextStatus}.` });
      await loadAll();
      onAfterModeration?.();
    } catch {
      setBanner({ tone: "error", text: "Network error while moderating report." });
    }
  }

  return (
    <div className="space-y-6">
      {banner ? (
        <StateBanner
          tone={banner.tone}
          title={banner.tone === "error" ? "Action Failed" : "Status Updated"}
          description={banner.text}
        />
      ) : null}

      {/* Monitoring & Export */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-bold text-[#0f2744]">{copy.adminMonitoringTitle}</h2>
          <a
            href="/api/admin/export"
            download="schemeproof-governance-report.json"
            className="inline-flex min-h-[38px] items-center rounded-lg bg-[#0f2744] px-3.5 text-xs font-semibold text-white hover:bg-[#1d4ed8]"
          >
            {copy.adminExportBtn}
          </a>
        </div>

        {loading ? (
          <p className="mt-3 text-xs text-slate-500">Loading runtime diagnostics...</p>
        ) : monitoring ? (
          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
              <p className="text-slate-500">Database / AI</p>
              <p className="mt-1 font-bold text-[#0f2744]">
                {monitoring.system.database_up ? "DB UP" : "DB DOWN"} · {monitoring.system.ai_provider}
              </p>
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
              <p className="text-slate-500">OCR Engine</p>
              <p className="mt-1 break-words font-bold text-[#0f2744]">
                {monitoring.system.ocr_ready ? "READY" : "NOT WARM"} ({monitoring.system.ocr_engine})
              </p>
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
              <p className="text-slate-500">Telegram Bot</p>
              <p className="mt-1 font-bold text-[#0f2744]">
                {monitoring.system.telegram_mode}
                {monitoring.system.telegram_polling_active ? " (active)" : ""}
              </p>
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
              <p className="text-slate-500">R2 Hybrid Verifier</p>
              <p className="mt-1 font-bold text-[#0f2744]">
                {monitoring.r2_evaluation_summary?.macro_f1 != null
                  ? `F1 ${monitoring.r2_evaluation_summary.macro_f1.toFixed(4)}`
                  : "N/A"}
              </p>
            </div>
          </div>
        ) : null}
      </section>

      {/* Fraud Report Moderation Queue */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <h2 className="text-lg font-bold text-[#0f2744]">
          {copy.adminFraudQueueTitle} ({reports.length})
        </h2>
        {reports.length === 0 ? (
          <p className="mt-3 text-xs text-slate-500">No citizen fraud reports in queue yet.</p>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50 text-slate-600">
                <tr>
                  <th className="px-3 py-2 font-semibold">Redacted Excerpt</th>
                  <th className="px-2 py-2 font-semibold">Verdict / Risk</th>
                  <th className="px-2 py-2 font-semibold">Status</th>
                  <th className="px-3 py-2 font-semibold">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {reports.map((rep) => (
                  <tr key={rep.id}>
                    <td className="max-w-xs px-3 py-2.5 break-words text-slate-700">
                      {rep.redacted_excerpt}
                    </td>
                    <td className="px-2 py-2.5 whitespace-nowrap font-mono text-[11px] text-slate-800">
                      {rep.auto_verdict} ({rep.risk_score})
                    </td>
                    <td className="px-2 py-2.5 whitespace-nowrap font-semibold text-[#0f2744]">
                      {rep.moderation_status}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      <div className="flex flex-wrap gap-1.5">
                        <button
                          type="button"
                          onClick={() => void moderate(rep.id, "CONFIRMED_SCAM")}
                          className="rounded border border-rose-300 bg-rose-50 px-2 py-1 text-[11px] font-semibold text-rose-900 hover:bg-rose-100"
                        >
                          Confirm Scam
                        </button>
                        <button
                          type="button"
                          onClick={() => void moderate(rep.id, "NEEDS_INFO")}
                          className="rounded border border-amber-300 bg-amber-50 px-2 py-1 text-[11px] font-semibold text-amber-900 hover:bg-amber-100"
                        >
                          Needs Info
                        </button>
                        <button
                          type="button"
                          onClick={() => void moderate(rep.id, "DISMISSED")}
                          className="rounded border border-slate-300 bg-slate-50 px-2 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-100"
                        >
                          Dismiss
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Official Source Registry & Freshness */}
      {registry ? (
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="text-lg font-bold text-[#0f2744]">
            {copy.adminSourceFreshnessTitle} ({registry.summary.total_sources} sources)
          </h2>
          <p className="mt-1 text-xs text-slate-600">
            FRESH: {registry.summary.freshness_counts.FRESH ?? 0} · AGING:{" "}
            {registry.summary.freshness_counts.AGING ?? 0} · STALE:{" "}
            {registry.summary.freshness_counts.STALE ?? 0}
          </p>
          <div className="mt-4 overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50 text-slate-600">
                <tr>
                  <th className="px-3 py-2 font-semibold">Scheme</th>
                  <th className="px-2 py-2 font-semibold">Level</th>
                  <th className="px-2 py-2 font-semibold">Status</th>
                  <th className="px-2 py-2 font-semibold">Rules (V/R)</th>
                  <th className="px-3 py-2 font-semibold">SHA-256 Fingerprint</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {registry.schemes.map((s) => (
                  <tr key={s.slug}>
                    <td className="px-3 py-2 font-medium text-[#0f2744]">{s.slug}</td>
                    <td className="px-2 py-2 text-slate-600">
                      {s.government_level}
                      {s.state_code ? ` (${s.state_code})` : ""}
                    </td>
                    <td className="px-2 py-2 font-semibold text-slate-800">
                      {s.verification_status}
                    </td>
                    <td className="px-2 py-2 text-slate-600">
                      {s.verified_rules_count} / {s.needs_review_rules_count}
                    </td>
                    <td className="px-3 py-2 font-mono text-[11px] text-slate-600">
                      {s.change_fingerprint}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}
    </div>
  );
}
