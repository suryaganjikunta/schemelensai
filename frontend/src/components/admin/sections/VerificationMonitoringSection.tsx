"use client";

import { useCallback, useEffect, useState } from "react";

import { DailyTrendBarChart, HorizontalDistributionChart } from "@/components/admin/ui/AdminCharts";
import { AdminTableSkeleton, PaginationBar } from "@/components/admin/ui/PaginationBar";
import type { ToastNotice } from "@/components/admin/ui/ToastBanner";
import { StateBanner } from "@/components/ui/StateBanner";
import type {
  AdminFraudReportList,
  AdminVerificationEventItem,
  AdminVerificationMonitoring,
  ApiEnvelope,
  FraudModerationStatus,
  FraudReportItem,
} from "@/types/api";

const LIMIT = 15;

export function VerificationMonitoringSection({
  onNotify,
  onMutated,
}: {
  onNotify: (toast: ToastNotice) => void;
  onMutated: () => void;
}) {
  const [data, setData] = useState<AdminVerificationMonitoring | null>(null);
  const [reports, setReports] = useState<FraudReportItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [search, setSearch] = useState("");
  const [verdict, setVerdict] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [offset, setOffset] = useState(0);
  const [selectedEvent, setSelectedEvent] = useState<AdminVerificationEventItem | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    const qs = new URLSearchParams({ limit: String(LIMIT), offset: String(offset) });
    if (search.trim()) qs.set("search", search.trim());
    if (verdict) qs.set("verdict", verdict);
    if (dateFrom) qs.set("date_from", dateFrom);
    if (dateTo) qs.set("date_to", dateTo);

    try {
      const [verRes, repRes] = await Promise.all([
        fetch(`/api/admin/verifications?${qs.toString()}`, { cache: "no-store" }),
        fetch("/api/admin/fraud-reports?limit=20&offset=0", { cache: "no-store" }),
      ]);
      const verBody = (await verRes.json()) as Partial<ApiEnvelope<AdminVerificationMonitoring>>;
      const repBody = (await repRes.json()) as Partial<ApiEnvelope<AdminFraudReportList>>;
      if (verRes.ok && verBody.success === true && verBody.data) {
        setData(verBody.data);
      } else {
        setError(verBody.success === false && verBody.error ? verBody.error.message : `HTTP ${verRes.status}`);
      }
      if (repRes.ok && repBody.success === true && repBody.data) {
        setReports(repBody.data.items);
      }
    } catch {
      setError("Unable to load verification monitoring data.");
    } finally {
      setLoading(false);
    }
  }, [offset, search, verdict, dateFrom, dateTo]);

  useEffect(() => {
    void Promise.resolve().then(loadAll);
  }, [loadAll]);

  async function moderateReport(reportId: string, nextStatus: FraudModerationStatus) {
    try {
      const res = await fetch(`/api/admin/fraud-reports/${encodeURIComponent(reportId)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        body: JSON.stringify({ moderation_status: nextStatus }),
      });
      if (!res.ok) {
        onNotify({ tone: "error", text: `Moderation failed (HTTP ${res.status}).` });
        return;
      }
      onNotify({ tone: "success", text: `Fraud report updated to ${nextStatus}.` });
      await loadAll();
      onMutated();
    } catch {
      onNotify({ tone: "error", text: "Network error moderating fraud report." });
    }
  }

  return (
    <div className="space-y-5">
      {/* Live Classifier Lock Banner */}
      <div className="rounded-xl border border-blue-200 bg-blue-50/70 px-4 py-3 text-xs text-[#0f2744]">
        <strong>Read-Only Production Classifier:</strong>{" "}
        {data?.classifier_info.active_model ?? "SchemeLinearClassifier (v2 train n=336)"} ·{" "}
        <span className="font-medium">v3_linear NOT deployed</span> ·{" "}
        <span className="font-medium">UNKNOWN_NEEDS_REVIEW enforced</span> ·{" "}
        <span className="font-medium">ML cannot independently grant LIKELY_GENUINE</span>.
      </div>

      {data ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <p className="text-xs text-slate-500">Total Requests</p>
              <p className="mt-1 text-2xl font-bold text-[#0f2744]">{data.summary.total_requests}</p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <p className="text-xs text-slate-500">Likely Fake</p>
              <p className="mt-1 text-2xl font-bold text-rose-700">{data.summary.likely_fake_count}</p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <p className="text-xs text-slate-500">Misleading</p>
              <p className="mt-1 text-2xl font-bold text-amber-700">{data.summary.misleading_count}</p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <p className="text-xs text-slate-500">Likely Genuine</p>
              <p className="mt-1 text-2xl font-bold text-emerald-700">{data.summary.likely_genuine_count}</p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <p className="text-xs text-slate-500">Unknown / Review</p>
              <p className="mt-1 text-2xl font-bold text-slate-700">{data.summary.unknown_needs_review_count}</p>
            </div>
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            <HorizontalDistributionChart
              title="Verdict Distribution"
              data={data.distribution}
              emptyMessage="No verification records yet."
            />
            <DailyTrendBarChart
              title="Daily Detection Trend"
              data={data.daily_trend}
              emptyMessage="No daily trend data recorded yet."
              barColor="#b91c1c"
            />
          </div>

          {data.top_risk_categories.length > 0 ? (
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <p className="text-sm font-bold text-[#0f2744]">Common Risk Categories</p>
              <div className="mt-2.5 flex flex-wrap gap-2">
                {data.top_risk_categories.map((cat) => (
                  <span
                    key={cat.category}
                    className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-800"
                  >
                    {cat.category} <strong className="ml-1 text-[#0f2744]">{cat.count}</strong>
                  </span>
                ))}
              </div>
            </div>
          ) : null}
        </>
      ) : null}

      {/* Filter Bar + Redacted Events Table */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
        <p className="text-sm font-bold text-[#0f2744]">Redacted Verification Log (Privacy-Safe)</p>
        <div className="mt-3 grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
          <input
            type="search"
            value={search}
            onChange={(e) => {
              setOffset(0);
              setSearch(e.target.value);
            }}
            placeholder="Search excerpt or scheme..."
            className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
          />
          <select
            value={verdict}
            onChange={(e) => {
              setOffset(0);
              setVerdict(e.target.value);
            }}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
          >
            <option value="">All Verdicts</option>
            <option value="LIKELY_FAKE">LIKELY_FAKE</option>
            <option value="MISLEADING">MISLEADING</option>
            <option value="LIKELY_GENUINE">LIKELY_GENUINE</option>
            <option value="UNKNOWN_NEEDS_REVIEW">UNKNOWN_NEEDS_REVIEW</option>
          </select>
          <input type="date" value={dateFrom} onChange={(e) => { setOffset(0); setDateFrom(e.target.value); }} aria-label="From date" className="rounded-lg border border-slate-300 px-3 py-2 text-xs" />
          <input type="date" value={dateTo} onChange={(e) => { setOffset(0); setDateTo(e.target.value); }} aria-label="To date" className="rounded-lg border border-slate-300 px-3 py-2 text-xs" />
        </div>
      </div>

      {error ? <StateBanner tone="error" title="Load Error" description={error} /> : null}

      <div className="rounded-xl border border-slate-200 bg-white shadow-xs">
        {loading ? (
          <AdminTableSkeleton rows={5} />
        ) : !data || data.items.length === 0 ? (
          <p className="p-8 text-center text-xs text-slate-500">
            No redacted verification events match your filter yet.
          </p>
        ) : (
          <div className="p-4">
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                <thead className="bg-slate-50 text-slate-600">
                  <tr>
                    <th className="px-3 py-2 font-semibold">Timestamp (UTC)</th>
                    <th className="px-2 py-2 font-semibold">Verdict</th>
                    <th className="px-2 py-2 font-semibold">Risk</th>
                    <th className="px-3 py-2 font-semibold">Redacted Excerpt</th>
                    <th className="px-2 py-2 font-semibold">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.items.map((item) => (
                    <tr key={item.id}>
                      <td className="px-3 py-2 whitespace-nowrap text-slate-500">
                        {item.created_at ? item.created_at.slice(0, 19).replace("T", " ") : "-"}
                      </td>
                      <td className="px-2 py-2 whitespace-nowrap font-mono text-[11px] font-semibold text-[#0f2744]">
                        {item.verdict}
                      </td>
                      <td className="px-2 py-2 whitespace-nowrap font-semibold text-slate-700">
                        {item.risk_score}/100
                      </td>
                      <td className="max-w-xs px-3 py-2 break-words text-slate-600">
                        {item.redacted_excerpt}
                      </td>
                      <td className="px-2 py-2 whitespace-nowrap">
                        <button
                          type="button"
                          onClick={() => setSelectedEvent(item)}
                          className="rounded border border-slate-300 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                        >
                          Explain
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="mt-3">
              <PaginationBar total={data.total} limit={LIMIT} offset={offset} onPageChange={setOffset} />
            </div>
          </div>
        )}
      </div>

      {/* Citizen Fraud Report Moderation Queue */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <h3 className="text-sm font-bold text-[#0f2744]">Citizen Fraud Report Moderation Queue ({reports.length})</h3>
        {reports.length === 0 ? (
          <p className="mt-2 text-xs text-slate-500">No citizen fraud reports awaiting moderation.</p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50 text-slate-600">
                <tr>
                  <th className="px-3 py-2 font-semibold">Redacted Excerpt</th>
                  <th className="px-2 py-2 font-semibold">Auto Verdict</th>
                  <th className="px-2 py-2 font-semibold">Status</th>
                  <th className="px-3 py-2 font-semibold">Moderate</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {reports.map((rep) => (
                  <tr key={rep.id}>
                    <td className="max-w-xs px-3 py-2.5 break-words text-slate-700">{rep.redacted_excerpt}</td>
                    <td className="px-2 py-2.5 whitespace-nowrap font-mono text-[11px]">{rep.auto_verdict} ({rep.risk_score})</td>
                    <td className="px-2 py-2.5 whitespace-nowrap font-semibold text-[#0f2744]">{rep.moderation_status}</td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      <div className="flex flex-wrap gap-1">
                        <button type="button" onClick={() => void moderateReport(rep.id, "CONFIRMED_SCAM")} className="rounded border border-rose-200 bg-rose-50 px-2 py-1 text-[11px] font-semibold text-rose-800">Confirm</button>
                        <button type="button" onClick={() => void moderateReport(rep.id, "NEEDS_INFO")} className="rounded border border-amber-200 bg-amber-50 px-2 py-1 text-[11px] font-semibold text-amber-800">Needs Info</button>
                        <button type="button" onClick={() => void moderateReport(rep.id, "DISMISSED")} className="rounded border border-slate-200 bg-slate-50 px-2 py-1 text-[11px] font-semibold text-slate-700">Dismiss</button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {selectedEvent ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
          <div className="fixed inset-0 bg-slate-900/50" onClick={() => setSelectedEvent(null)} aria-hidden="true" />
          <div className="relative z-10 w-full max-w-lg space-y-3 rounded-2xl border border-slate-200 bg-white p-6 shadow-xl text-xs">
            <h3 className="text-base font-bold text-[#0f2744]">Verification Explanation (Read-Only)</h3>
            <p><strong>Verdict:</strong> {selectedEvent.verdict} · <strong>Risk Score:</strong> {selectedEvent.risk_score}/100 · <strong>Confidence:</strong> {selectedEvent.confidence_level}</p>
            <p><strong>Explanation:</strong> {selectedEvent.explanation_summary}</p>
            <p><strong>Redacted Text:</strong> <span className="text-slate-600">{selectedEvent.redacted_excerpt}</span></p>
            <p><strong>Risk Categories:</strong> {selectedEvent.risk_categories.length > 0 ? selectedEvent.risk_categories.join(", ") : "None flagged"}</p>
            <div className="flex justify-end">
              <button type="button" onClick={() => setSelectedEvent(null)} className="min-h-[36px] rounded-lg border border-slate-300 px-4 font-semibold text-slate-700">Close</button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
