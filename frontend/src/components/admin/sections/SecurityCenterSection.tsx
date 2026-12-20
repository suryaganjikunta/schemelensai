"use client";

import { useCallback, useEffect, useState } from "react";

import { AdminTableSkeleton } from "@/components/admin/ui/PaginationBar";
import { StateBanner } from "@/components/ui/StateBanner";
import type { AdminSecurityCenter, ApiEnvelope } from "@/types/api";

export function SecurityCenterSection() {
  const [data, setData] = useState<AdminSecurityCenter | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadCenter = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch("/api/admin/security-center", { cache: "no-store" });
      const body = (await res.json()) as Partial<ApiEnvelope<AdminSecurityCenter>>;
      if (res.ok && body.success === true && body.data) {
        setData(body.data);
      } else {
        setError(body.success === false && body.error ? body.error.message : `HTTP ${res.status}`);
      }
    } catch {
      setError("Unable to reach Security Center endpoint.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void Promise.resolve().then(loadCenter);
  }, [loadCenter]);

  if (loading && !data) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white shadow-xs">
        <AdminTableSkeleton rows={6} />
      </div>
    );
  }

  if (error || !data) {
    return <StateBanner tone="error" title="Security Center Unavailable" description={error ?? "No data returned."} />;
  }

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-700">
        <strong>Factual Telemetry Only:</strong> No synthetic security score is displayed. All indicators below reflect live runtime settings and real database event counts (zero secrets exposed).
      </div>

      {/* Real Event Counters */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-xs text-slate-500">Successful Logins</p>
          <p className="mt-1 text-2xl font-bold text-emerald-700">{data.event_counts.successful_logins}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-xs text-slate-500">Failed Logins</p>
          <p className="mt-1 text-2xl font-bold text-rose-700">{data.event_counts.failed_logins}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-xs text-slate-500">RBAC 403 Denials</p>
          <p className="mt-1 text-2xl font-bold text-amber-700">{data.event_counts.rbac_forbidden}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-xs text-slate-500">IDOR 403 Denials</p>
          <p className="mt-1 text-2xl font-bold text-rose-700">{data.event_counts.idor_denied}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-xs text-slate-500">Rate Limit 429s</p>
          <p className="mt-1 text-2xl font-bold text-[#0f2744]">{data.event_counts.rate_limit_exceeded}</p>
        </div>
      </div>

      {/* Config Cards */}
      <div className="grid gap-5 lg:grid-cols-2">
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs text-xs space-y-2">
          <h3 className="text-sm font-bold text-[#0f2744]">Authentication & RBAC Status</h3>
          <p><strong>Password KDF:</strong> {data.authentication.password_kdf}</p>
          <p><strong>Session Transport:</strong> {data.authentication.session_transport}</p>
          <p><strong>Token TTL:</strong> {data.authentication.token_ttl_minutes} minutes</p>
          <p><strong>Persistent Revocation:</strong> {data.authentication.persistent_token_revocation ? "Enabled (DB-backed)" : "Disabled"}</p>
          <p><strong>AUTH_SECRET_KEY Set:</strong> {data.authentication.auth_secret_configured ? "Yes (hidden)" : "No (dev ephemeral key)"}</p>
          <p><strong>RBAC Roles:</strong> {data.rbac.roles.join(", ")} (backend-enforced)</p>
          <p><strong>Citizen IDOR Protection:</strong> {data.rbac.citizen_idor_protection ? "Active" : "Inactive"}</p>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs text-xs space-y-2">
          <h3 className="text-sm font-bold text-[#0f2744]">Infrastructure, Limits & Env Config</h3>
          <p><strong>API / Database:</strong> {data.infrastructure.api_status} / {data.infrastructure.database_up ? `UP (${data.infrastructure.database_dialect})` : "DOWN"}</p>
          <p><strong>PostgreSQL Live-Tested:</strong> {data.infrastructure.postgresql_live_tested ? "Yes" : "No (SQLite dev verified; PG schema compatible)"}</p>
          <p><strong>Environment:</strong> {data.environment.app_env} · Wildcard CORS: {data.environment.wildcard_cors ? "YES" : "No"} ({data.environment.cors_origins_count} origin(s))</p>
          <p><strong>Rate Limits ({data.rate_limits.window_seconds}s window):</strong> Login {data.rate_limits.auth_login_limit} · Protected {data.rate_limits.protected_api_limit} · Verify/Elig {data.rate_limits.verify_and_eligibility_limit}</p>
          <p><strong>Max Request Body:</strong> {data.rate_limits.max_request_body_bytes.toLocaleString()} bytes</p>
          <p><strong>AI / Telegram:</strong> {data.environment.ai_provider} · {data.environment.telegram_mode} (Token set: {data.environment.telegram_token_set ? "Yes" : "No"})</p>
        </section>
      </div>

      {/* Security Headers & Saved Evaluation Artifacts */}
      <div className="grid gap-5 lg:grid-cols-2">
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs text-xs">
          <h3 className="text-sm font-bold text-[#0f2744]">Active HTTP Security Headers</h3>
          <ul className="mt-2.5 space-y-1.5 font-mono text-[11px] text-slate-700">
            {data.infrastructure.security_headers.map((hdr) => (
              <li key={hdr} className="rounded bg-slate-50 px-2.5 py-1.5">{hdr}</li>
            ))}
          </ul>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs text-xs space-y-2">
          <h3 className="text-sm font-bold text-[#0f2744]">Saved Evaluation Artifacts (Read-Only)</h3>
          {data.evaluation_artifacts.r2_hybrid_verifier ? (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <p className="font-semibold text-[#0f2744]">R2 Hybrid Verifier ({data.evaluation_artifacts.r2_hybrid_verifier.dataset_version})</p>
              <p className="mt-0.5 text-slate-600">
                Accuracy: {data.evaluation_artifacts.r2_hybrid_verifier.accuracy != null ? `${(data.evaluation_artifacts.r2_hybrid_verifier.accuracy * 100).toFixed(2)}%` : "N/A"} ·
                Macro F1: {data.evaluation_artifacts.r2_hybrid_verifier.macro_f1?.toFixed(4) ?? "N/A"}
              </p>
            </div>
          ) : (
            <p className="text-slate-500">No saved R2 evaluation JSON found.</p>
          )}
          {data.evaluation_artifacts.r3_rule_engine ? (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <p className="font-semibold text-[#0f2744]">R3 Rule Engine ({data.evaluation_artifacts.r3_rule_engine.total_profiles} profiles)</p>
              <p className="mt-0.5 text-slate-600">
                Passed: {data.evaluation_artifacts.r3_rule_engine.passed_profiles} ·
                Accuracy: {data.evaluation_artifacts.r3_rule_engine.rule_engine_accuracy != null ? `${(data.evaluation_artifacts.r3_rule_engine.rule_engine_accuracy * 100).toFixed(2)}%` : "N/A"}
              </p>
            </div>
          ) : (
            <p className="text-slate-500">No saved R3 evaluation report artifact yet (run <code>python -m app.eligibility.r3_evaluation</code> locally).</p>
          )}
        </section>
      </div>

      {/* Latest Security Events */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <h3 className="text-sm font-bold text-[#0f2744]">Latest Security Events</h3>
        {data.recent_security_events.length === 0 ? (
          <p className="mt-2 text-xs text-slate-500">No security audit events recorded yet.</p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50 text-slate-600">
                <tr>
                  <th className="px-3 py-2 font-semibold">Timestamp (UTC)</th>
                  <th className="px-2 py-2 font-semibold">Actor</th>
                  <th className="px-2 py-2 font-semibold">Action</th>
                  <th className="px-2 py-2 font-semibold">Target</th>
                  <th className="px-2 py-2 font-semibold">Result</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.recent_security_events.map((ev) => (
                  <tr key={ev.id}>
                    <td className="px-3 py-2 whitespace-nowrap text-slate-500">{ev.timestamp.slice(0, 19).replace("T", " ")}</td>
                    <td className="px-2 py-2 text-slate-700">{ev.actor_username ?? ev.actor_role}</td>
                    <td className="px-2 py-2 font-mono text-[11px] text-[#0f2744]">{ev.action}</td>
                    <td className="max-w-xs truncate px-2 py-2 text-slate-600">{ev.target_resource}</td>
                    <td className="px-2 py-2">
                      <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${ev.success ? "bg-emerald-50 text-emerald-800" : "bg-rose-50 text-rose-800"}`}>
                        {ev.success ? "SUCCESS" : "DENIED/FAIL"}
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
  );
}
