"use client";

import { useCallback, useEffect, useState } from "react";

import { DailyTrendBarChart, HorizontalDistributionChart } from "@/components/admin/ui/AdminCharts";
import { AdminTableSkeleton, PaginationBar } from "@/components/admin/ui/PaginationBar";
import type { ToastNotice } from "@/components/admin/ui/ToastBanner";
import { StateBanner } from "@/components/ui/StateBanner";
import type { AdminEligibilityMonitoring, ApiEnvelope, VerificationStatus } from "@/types/api";

const LIMIT = 15;

export function EligibilityMonitoringSection({
  onNotify,
  onMutated,
}: {
  onNotify: (toast: ToastNotice) => void;
  onMutated: () => void;
}) {
  const [data, setData] = useState<AdminEligibilityMonitoring | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    const qs = new URLSearchParams({ limit: String(LIMIT), offset: String(offset) });
    if (search.trim()) qs.set("search", search.trim());
    try {
      const res = await fetch(`/api/admin/eligibility-monitoring?${qs.toString()}`, { cache: "no-store" });
      const body = (await res.json()) as Partial<ApiEnvelope<AdminEligibilityMonitoring>>;
      if (res.ok && body.success === true && body.data) {
        setData(body.data);
      } else {
        setError(body.success === false && body.error ? body.error.message : `HTTP ${res.status}`);
      }
    } catch {
      setError("Unable to load eligibility monitoring metrics.");
    } finally {
      setLoading(false);
    }
  }, [offset, search]);

  useEffect(() => {
    void Promise.resolve().then(loadData);
  }, [loadData]);

  async function refreshVerificationTimestamp(slug: string, status: VerificationStatus) {
    try {
      const res = await fetch(`/api/admin/schemes/${encodeURIComponent(slug)}/verification`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        body: JSON.stringify({
          verification_status: status,
          review_note: "Last-verified date refreshed via Eligibility Monitoring",
        }),
      });
      if (!res.ok) {
        onNotify({ tone: "error", text: `Failed to refresh '${slug}' (HTTP ${res.status}).` });
        return;
      }
      onNotify({ tone: "success", text: `Updated last-verified timestamp for '${slug}'.` });
      await loadData();
      onMutated();
    } catch {
      onNotify({ tone: "error", text: "Network error updating verification date." });
    }
  }

  return (
    <div className="space-y-5">
      {data ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <p className="text-xs text-slate-500">Total Checks</p>
              <p className="mt-1 text-2xl font-bold text-[#0f2744]">{data.summary.total_checks}</p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <p className="text-xs text-slate-500">Eligible</p>
              <p className="mt-1 text-2xl font-bold text-emerald-700">{data.summary.eligible_count}</p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <p className="text-xs text-slate-500">Potentially Eligible</p>
              <p className="mt-1 text-2xl font-bold text-sky-700">{data.summary.potentially_eligible_count}</p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <p className="text-xs text-slate-500">Missing-Info Cases</p>
              <p className="mt-1 text-2xl font-bold text-amber-700">{data.summary.missing_info_cases}</p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <p className="text-xs text-slate-500">Manual Review</p>
              <p className="mt-1 text-2xl font-bold text-slate-700">{data.summary.manual_review_count}</p>
            </div>
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            <HorizontalDistributionChart
              title="Eligibility Result Distribution"
              subtitle="Aggregate anonymized R3 outcomes (zero private citizen profile data)"
              data={data.outcome_distribution}
              emptyMessage="No eligibility checks recorded yet."
            />
            <DailyTrendBarChart
              title="Daily Eligibility Check Activity"
              data={data.daily_trend}
              emptyMessage="No daily eligibility trend recorded yet."
              barColor="#0f2744"
            />
          </div>

          {data.most_checked_schemes.length > 0 ? (
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <p className="text-sm font-bold text-[#0f2744]">Most Frequently Checked Schemes</p>
              <div className="mt-2.5 flex flex-wrap gap-2">
                {data.most_checked_schemes.map((item) => (
                  <span
                    key={item.scheme_slug}
                    className="rounded-full border border-blue-200 bg-blue-50 px-3 py-1 text-xs font-medium text-[#0f2744]"
                  >
                    {item.scheme_slug} <strong className="ml-1">{item.count}</strong>
                  </span>
                ))}
              </div>
            </div>
          ) : null}
        </>
      ) : null}

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm font-bold text-[#0f2744]">Scheme Verification & Sources Review</p>
          <input
            type="search"
            value={search}
            onChange={(e) => {
              setOffset(0);
              setSearch(e.target.value);
            }}
            placeholder="Filter schemes..."
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
          />
        </div>
      </div>

      {error ? <StateBanner tone="error" title="Load Error" description={error} /> : null}

      <div className="rounded-xl border border-slate-200 bg-white shadow-xs">
        {loading ? (
          <AdminTableSkeleton rows={5} />
        ) : !data || data.schemes.length === 0 ? (
          <p className="p-8 text-center text-xs text-slate-500">No schemes found.</p>
        ) : (
          <div className="p-4">
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                <thead className="bg-slate-50 text-slate-600">
                  <tr>
                    <th className="px-3 py-2 font-semibold">Scheme</th>
                    <th className="px-2 py-2 font-semibold">Status</th>
                    <th className="px-2 py-2 font-semibold">Rules (V/R)</th>
                    <th className="px-2 py-2 font-semibold">Checks</th>
                    <th className="px-2 py-2 font-semibold">Last Verified</th>
                    <th className="px-3 py-2 font-semibold">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.schemes.map((s) => (
                    <tr key={s.slug}>
                      <td className="px-3 py-2">
                        <p className="font-semibold text-[#0f2744]">{s.name.en}</p>
                        {s.official_url ? (
                          <a href={s.official_url} target="_blank" rel="noopener noreferrer" className="text-[11px] text-[#1d4ed8] hover:underline">
                            {s.sources_count} official source(s)
                          </a>
                        ) : (
                          <span className="text-[11px] text-slate-500">{s.sources_count} source(s)</span>
                        )}
                      </td>
                      <td className="px-2 py-2 font-semibold text-slate-800">{s.verification_status}</td>
                      <td className="px-2 py-2 text-slate-600">{s.verified_rules_count} / {s.unverified_rules_count}</td>
                      <td className="px-2 py-2 font-semibold text-[#0f2744]">{s.checks_count}</td>
                      <td className="px-2 py-2 whitespace-nowrap text-slate-500">
                        {s.last_verified_at ? s.last_verified_at.slice(0, 10) : "Unset"}
                      </td>
                      <td className="px-3 py-2 whitespace-nowrap">
                        <button
                          type="button"
                          onClick={() => void refreshVerificationTimestamp(s.slug, s.verification_status)}
                          className="rounded border border-blue-200 bg-blue-50 px-2.5 py-1 text-[11px] font-semibold text-[#1d4ed8] hover:bg-blue-100"
                        >
                          Mark Re-Verified Today
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="mt-3">
              <PaginationBar total={data.schemes_total} limit={LIMIT} offset={offset} onPageChange={setOffset} />
            </div>
          </div>
        )}
      </div>

      {data && data.recent_checks.length > 0 ? (
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h3 className="text-sm font-bold text-[#0f2744]">Recent Anonymized Eligibility Activity</h3>
          <div className="mt-3 overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50 text-slate-600">
                <tr>
                  <th className="px-3 py-2 font-semibold">Timestamp (UTC)</th>
                  <th className="px-2 py-2 font-semibold">Scheme</th>
                  <th className="px-2 py-2 font-semibold">Outcome</th>
                  <th className="px-2 py-2 font-semibold">Missing</th>
                  <th className="px-2 py-2 font-semibold">Conflicts</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.recent_checks.map((ev) => (
                  <tr key={ev.id}>
                    <td className="px-3 py-2 whitespace-nowrap text-slate-500">
                      {ev.created_at ? ev.created_at.slice(0, 19).replace("T", " ") : "-"}
                    </td>
                    <td className="px-2 py-2 font-medium text-[#0f2744]">{ev.scheme_slug}</td>
                    <td className="px-2 py-2 font-semibold text-slate-800">{ev.outcome}</td>
                    <td className="px-2 py-2 text-slate-600">{ev.missing_fields_count}</td>
                    <td className="px-2 py-2 text-slate-600">{ev.conflicts_count}</td>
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
