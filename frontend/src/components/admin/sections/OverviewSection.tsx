"use client";

import { DailyTrendBarChart, HorizontalDistributionChart } from "@/components/admin/ui/AdminCharts";
import { AdminTableSkeleton } from "@/components/admin/ui/PaginationBar";
import { StateBanner } from "@/components/ui/StateBanner";
import type { AdminDashboardStats } from "@/types/api";

export function OverviewSection({
  stats,
  loading,
  error,
  onNavigate,
}: {
  stats: AdminDashboardStats | null;
  loading: boolean;
  error: string | null;
  onNavigate: (section: "schemes" | "users" | "verifications" | "eligibility" | "audit-logs" | "security") => void;
}) {
  if (loading && !stats) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white shadow-xs">
        <AdminTableSkeleton rows={6} />
      </div>
    );
  }

  if (error || !stats) {
    return (
      <StateBanner
        tone="error"
        title="Unable to load overview statistics"
        description={error ?? "Dashboard data is currently unavailable."}
      />
    );
  }

  const c = stats.cards;
  const kpis = [
    { label: "Total Registered Users", value: c.total_users, note: `${c.active_users} active`, target: "users" as const },
    { label: "Citizen Accounts", value: c.citizen_users, note: "Role: CITIZEN", target: "users" as const },
    { label: "Admin Accounts", value: c.admin_users, note: "Role: ADMIN", target: "users" as const },
    { label: "Government Schemes", value: c.total_schemes, note: `${c.active_schemes} active`, target: "schemes" as const },
    { label: "Message Verifications", value: c.total_verifications, note: "R1/R2 recorded", target: "verifications" as const },
    { label: "Fake / Suspicious Detected", value: c.suspicious_verifications, note: "Fake + Misleading", target: "verifications" as const },
    { label: "Eligibility Checks", value: c.total_eligibility_checks, note: "R3 anonymized", target: "eligibility" as const },
    { label: "Admin Activities", value: c.total_admin_activities, note: `${c.pending_fraud_reports} pending reports`, target: "audit-logs" as const },
  ];

  const sys = stats.system_status;

  return (
    <div className="space-y-6">
      {/* Real KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {kpis.map((card) => (
          <button
            key={card.label}
            type="button"
            onClick={() => onNavigate(card.target)}
            className="rounded-xl border border-slate-200 bg-white p-4 text-left shadow-xs transition-colors hover:border-[#1d4ed8]/40 hover:bg-slate-50/70"
          >
            <p className="text-xs font-medium text-slate-500">{card.label}</p>
            <p className="mt-1.5 text-2xl font-bold text-[#0f2744]">{card.value}</p>
            <p className="mt-1 text-[11px] text-slate-500">{card.note}</p>
          </button>
        ))}
      </div>

      {/* System Status Bar */}
      <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <p className="font-bold text-[#0f2744]">System Status Indicators</p>
          <span className="text-[11px] text-slate-500">
            Updated {stats.generated_at.slice(0, 19).replace("T", " ")} UTC
          </span>
        </div>
        <div className="mt-3 grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
          <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
            <p className="text-slate-500">Backend API</p>
            <p className="mt-0.5 font-semibold text-emerald-700">{sys.api_status}</p>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
            <p className="text-slate-500">Database</p>
            <p className={`mt-0.5 font-semibold ${sys.database_up ? "text-emerald-700" : "text-rose-700"}`}>
              {sys.database_up ? "Connected" : "Unavailable"}
            </p>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
            <p className="text-slate-500">OCR Engine</p>
            <p className="mt-0.5 truncate font-semibold text-[#0f2744]">
              {sys.ocr_ready ? "Ready" : "Not Warm"} ({sys.ocr_engine})
            </p>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
            <p className="text-slate-500">AI / Telegram</p>
            <p className="mt-0.5 truncate font-semibold text-[#0f2744]">
              {sys.ai_provider} · {sys.telegram_mode}
            </p>
          </div>
        </div>
      </section>

      {/* 4 Real Charts */}
      <div className="grid gap-5 lg:grid-cols-2">
        <DailyTrendBarChart
          title="Message Verification Trends"
          subtitle="Real recorded verification requests by UTC day"
          data={stats.charts.verification_daily_trend}
          emptyMessage="No message verification events recorded yet. Verify a message on /verify to populate real trends."
          barColor="#1d4ed8"
        />
        <HorizontalDistributionChart
          title="Fake vs. Genuine vs. Unknown Results"
          subtitle="Cumulative verdict breakdown from verification_events"
          data={stats.charts.verification_verdict_distribution}
          emptyMessage="No verification verdicts recorded yet."
        />
        <DailyTrendBarChart
          title="Scheme Eligibility Check Activity"
          subtitle="Anonymized daily R3 eligibility evaluations"
          data={stats.charts.eligibility_daily_trend}
          emptyMessage="No eligibility checks recorded yet. Run any scheme checker to record real activity."
          barColor="#0f2744"
        />
        <DailyTrendBarChart
          title="User Registration Trends"
          subtitle="Daily account creation counts from users table"
          data={stats.charts.user_registration_daily_trend}
          emptyMessage="No registered users found."
          barColor="#047857"
        />
      </div>

      {/* Bottom Tables: Recent Admin Activities & Latest Scheme Updates */}
      <div className="grid gap-5 lg:grid-cols-2">
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-bold text-[#0f2744]">Recent Admin Activity</h3>
            <button
              type="button"
              onClick={() => onNavigate("audit-logs")}
              className="text-xs font-semibold text-[#1d4ed8] hover:underline"
            >
              View all
            </button>
          </div>
          {stats.recent_activities.length === 0 ? (
            <p className="mt-3 text-xs text-slate-500">No admin activity recorded yet.</p>
          ) : (
            <div className="mt-3 overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                <thead className="bg-slate-50 text-slate-600">
                  <tr>
                    <th className="px-2.5 py-2 font-semibold">Action</th>
                    <th className="px-2.5 py-2 font-semibold">Actor</th>
                    <th className="px-2.5 py-2 font-semibold">Summary</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {stats.recent_activities.map((item) => (
                    <tr key={item.id}>
                      <td className="px-2.5 py-2 font-mono text-[11px] text-[#0f2744]">{item.action}</td>
                      <td className="px-2.5 py-2 text-slate-600">{item.actor}</td>
                      <td className="max-w-xs px-2.5 py-2 text-slate-700">{item.summary}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-bold text-[#0f2744]">Latest Scheme Updates</h3>
            <button
              type="button"
              onClick={() => onNavigate("schemes")}
              className="text-xs font-semibold text-[#1d4ed8] hover:underline"
            >
              Manage schemes
            </button>
          </div>
          {stats.latest_scheme_updates.length === 0 ? (
            <p className="mt-3 text-xs text-slate-500">No schemes in database.</p>
          ) : (
            <div className="mt-3 overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                <thead className="bg-slate-50 text-slate-600">
                  <tr>
                    <th className="px-2.5 py-2 font-semibold">Scheme</th>
                    <th className="px-2.5 py-2 font-semibold">Verification</th>
                    <th className="px-2.5 py-2 font-semibold">State</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {stats.latest_scheme_updates.map((s) => (
                    <tr key={s.slug}>
                      <td className="px-2.5 py-2 font-medium text-[#0f2744]">{s.name.en || s.slug}</td>
                      <td className="px-2.5 py-2 font-semibold text-slate-700">{s.verification_status}</td>
                      <td className="px-2.5 py-2">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                            s.is_active ? "bg-emerald-50 text-emerald-800" : "bg-slate-100 text-slate-600"
                          }`}
                        >
                          {s.is_active ? "Active" : "Archived"}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
