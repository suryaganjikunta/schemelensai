"use client";

import { useCallback, useEffect, useState } from "react";

import { AdminTableSkeleton, PaginationBar } from "@/components/admin/ui/PaginationBar";
import { StateBanner } from "@/components/ui/StateBanner";
import type {
  AdminAuditLogItem,
  AdminAuditLogList,
  ApiEnvelope,
  SecurityAuditLogItem,
  SecurityAuditLogList,
} from "@/types/api";

const LIMIT = 20;

export function AuditLogsSection() {
  const [tab, setTab] = useState<"security" | "governance">("security");
  const [secLogs, setSecLogs] = useState<SecurityAuditLogItem[]>([]);
  const [secTotal, setSecTotal] = useState(0);
  const [govLogs, setGovLogs] = useState<AdminAuditLogItem[]>([]);
  const [govTotal, setGovTotal] = useState(0);

  const [offset, setOffset] = useState(0);
  const [search, setSearch] = useState("");
  const [action, setAction] = useState("");
  const [actor, setActor] = useState("");
  const [successFilter, setSuccessFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedSec, setSelectedSec] = useState<SecurityAuditLogItem | null>(null);

  const loadLogs = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      if (tab === "security") {
        const qs = new URLSearchParams({ limit: String(LIMIT), offset: String(offset) });
        if (search.trim()) qs.set("search", search.trim());
        if (action.trim()) qs.set("action", action.trim());
        if (actor.trim()) qs.set("actor", actor.trim());
        if (successFilter !== "") qs.set("success", successFilter);
        if (dateFrom) qs.set("date_from", dateFrom);
        if (dateTo) qs.set("date_to", dateTo);
        const res = await fetch(`/api/admin/security-audit-logs?${qs.toString()}`, { cache: "no-store" });
        const body = (await res.json()) as Partial<ApiEnvelope<SecurityAuditLogList>>;
        if (res.ok && body.success === true && body.data) {
          setSecLogs(body.data.items);
          setSecTotal(body.data.total);
        } else {
          setError(body.success === false && body.error ? body.error.message : `HTTP ${res.status}`);
        }
      } else {
        const qs = new URLSearchParams({ limit: String(LIMIT), offset: String(offset) });
        const res = await fetch(`/api/admin/audit-logs?${qs.toString()}`, { cache: "no-store" });
        const body = (await res.json()) as Partial<ApiEnvelope<AdminAuditLogList>>;
        if (res.ok && body.success === true && body.data) {
          setGovLogs(body.data.items);
          setGovTotal(body.data.total);
        } else {
          setError(body.success === false && body.error ? body.error.message : `HTTP ${res.status}`);
        }
      }
    } catch {
      setError("Unable to load audit logs.");
    } finally {
      setLoading(false);
    }
  }, [tab, offset, search, action, actor, successFilter, dateFrom, dateTo]);

  useEffect(() => {
    void Promise.resolve().then(loadLogs);
  }, [loadLogs]);

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-sm font-bold text-[#0f2744]">Audit Logs (Read-Only & Redacted)</p>
            <p className="text-xs text-slate-500">
              Restricted strictly to ADMIN role. Passwords, tokens, OTPs, and sensitive PII are scrubbed prior to storage.
            </p>
          </div>
          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-1 text-xs font-semibold">
            <button
              type="button"
              onClick={() => { setOffset(0); setTab("security"); }}
              className={`rounded-md px-3 py-1.5 ${tab === "security" ? "bg-[#0f2744] text-white" : "text-slate-600"}`}
            >
              Security Events ({secTotal})
            </button>
            <button
              type="button"
              onClick={() => { setOffset(0); setTab("governance"); }}
              className={`rounded-md px-3 py-1.5 ${tab === "governance" ? "bg-[#0f2744] text-white" : "text-slate-600"}`}
            >
              Admin Governance ({govTotal})
            </button>
          </div>
        </div>

        {tab === "security" ? (
          <div className="mt-3 grid gap-2.5 sm:grid-cols-2 lg:grid-cols-6">
            <input type="search" value={search} onChange={(e) => { setOffset(0); setSearch(e.target.value); }} placeholder="Search resource/action..." className="rounded-lg border border-slate-300 px-3 py-2 text-xs" />
            <input type="text" value={action} onChange={(e) => { setOffset(0); setAction(e.target.value); }} placeholder="Exact event type..." className="rounded-lg border border-slate-300 px-3 py-2 text-xs" />
            <input type="text" value={actor} onChange={(e) => { setOffset(0); setActor(e.target.value); }} placeholder="Actor / role..." className="rounded-lg border border-slate-300 px-3 py-2 text-xs" />
            <select value={successFilter} onChange={(e) => { setOffset(0); setSuccessFilter(e.target.value); }} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs">
              <option value="">All Outcomes</option>
              <option value="true">SUCCESS</option>
              <option value="false">DENIED / FAIL</option>
            </select>
            <input type="date" value={dateFrom} onChange={(e) => { setOffset(0); setDateFrom(e.target.value); }} aria-label="From date" className="rounded-lg border border-slate-300 px-3 py-2 text-xs" />
            <input type="date" value={dateTo} onChange={(e) => { setOffset(0); setDateTo(e.target.value); }} aria-label="To date" className="rounded-lg border border-slate-300 px-3 py-2 text-xs" />
          </div>
        ) : null}
      </div>

      {error ? <StateBanner tone="error" title="Load Error" description={error} /> : null}

      <div className="rounded-xl border border-slate-200 bg-white shadow-xs">
        {loading ? (
          <AdminTableSkeleton rows={6} />
        ) : tab === "security" ? (
          secLogs.length === 0 ? (
            <p className="p-8 text-center text-xs text-slate-500">No security audit events match the filter.</p>
          ) : (
            <div className="p-4">
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                  <thead className="bg-slate-50 text-slate-600">
                    <tr>
                      <th className="px-3 py-2 font-semibold">Timestamp (UTC)</th>
                      <th className="px-2 py-2 font-semibold">Actor</th>
                      <th className="px-2 py-2 font-semibold">Action</th>
                      <th className="px-2 py-2 font-semibold">Target</th>
                      <th className="px-2 py-2 font-semibold">Result</th>
                      <th className="px-2 py-2 font-semibold">Inspect</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {secLogs.map((log) => (
                      <tr key={log.id}>
                        <td className="px-3 py-2 whitespace-nowrap text-slate-500">{log.timestamp.slice(0, 19).replace("T", " ")}</td>
                        <td className="px-2 py-2">
                          <span className="font-semibold text-[#0f2744]">{log.actor_username ?? "—"}</span>
                          <span className="ml-1.5 font-mono text-[10px] text-slate-500">({log.actor_role})</span>
                        </td>
                        <td className="px-2 py-2 font-mono text-[11px] text-[#0f2744]">{log.action}</td>
                        <td className="max-w-xs truncate px-2 py-2 text-slate-600">{log.target_resource}</td>
                        <td className="px-2 py-2">
                          <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${log.success ? "bg-emerald-50 text-emerald-800" : "bg-rose-50 text-rose-800"}`}>
                            {log.success ? "SUCCESS" : "DENIED/FAIL"}
                          </span>
                        </td>
                        <td className="px-2 py-2">
                          <button type="button" onClick={() => setSelectedSec(log)} className="rounded border border-slate-300 bg-white px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50">
                            Details
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="mt-3">
                <PaginationBar total={secTotal} limit={LIMIT} offset={offset} onPageChange={setOffset} />
              </div>
            </div>
          )
        ) : govLogs.length === 0 ? (
          <p className="p-8 text-center text-xs text-slate-500">No admin governance audit logs recorded yet.</p>
        ) : (
          <div className="p-4">
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                <thead className="bg-slate-50 text-slate-600">
                  <tr>
                    <th className="px-3 py-2 font-semibold">Timestamp (UTC)</th>
                    <th className="px-2 py-2 font-semibold">Admin</th>
                    <th className="px-2 py-2 font-semibold">Action</th>
                    <th className="px-2 py-2 font-semibold">Target</th>
                    <th className="px-3 py-2 font-semibold">Summary</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {govLogs.map((log) => (
                    <tr key={log.id}>
                      <td className="px-3 py-2 whitespace-nowrap text-slate-500">{log.created_at.slice(0, 19).replace("T", " ")}</td>
                      <td className="px-2 py-2 font-semibold text-[#0f2744]">{log.admin_username ?? log.admin_user_id}</td>
                      <td className="px-2 py-2 font-mono text-[11px] text-[#0f2744]">{log.action}</td>
                      <td className="px-2 py-2 text-slate-600">{log.target_type ? `${log.target_type}:${log.target_id ?? "-"}` : "-"}</td>
                      <td className="px-3 py-2 text-slate-700">{log.summary}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="mt-3">
              <PaginationBar total={govTotal} limit={LIMIT} offset={offset} onPageChange={setOffset} />
            </div>
          </div>
        )}
      </div>

      {selectedSec ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
          <div className="fixed inset-0 bg-slate-900/50" onClick={() => setSelectedSec(null)} aria-hidden="true" />
          <div className="relative z-10 w-full max-w-lg space-y-3 rounded-2xl border border-slate-200 bg-white p-6 shadow-xl text-xs">
            <h3 className="text-base font-bold text-[#0f2744]">Audit Event Details</h3>
            <p><strong>Event ID:</strong> <code className="font-mono text-[11px]">{selectedSec.id}</code></p>
            <p><strong>Timestamp:</strong> {selectedSec.timestamp}</p>
            <p><strong>Actor:</strong> {selectedSec.actor_username ?? "Anonymous"} ({selectedSec.actor_role}) {selectedSec.actor_id ? `· ID: ${selectedSec.actor_id}` : ""}</p>
            <p><strong>Action:</strong> <code className="font-mono">{selectedSec.action}</code></p>
            <p><strong>Target:</strong> {selectedSec.target_resource}</p>
            <p><strong>Outcome:</strong> {selectedSec.success ? "SUCCESS" : "DENIED / FAILURE"}</p>
            <div>
              <p className="font-semibold text-[#0f2744]">Safe Sanitized Metadata</p>
              <pre className="mt-1 overflow-x-auto rounded-lg border border-slate-200 bg-slate-50 p-3 font-mono text-[11px] text-slate-800">
                {JSON.stringify(selectedSec.metadata_json, null, 2)}
              </pre>
            </div>
            <div className="flex justify-end">
              <button type="button" onClick={() => setSelectedSec(null)} className="min-h-[36px] rounded-lg border border-slate-300 px-4 font-semibold text-slate-700">Close</button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
