"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { AdminMonitoringPanels } from "@/components/admin/AdminMonitoringPanels";
import { StateBanner } from "@/components/ui/StateBanner";
import { UI_COPY, withLang } from "@/lib/i18n";
import type {
  AdminAuditLogItem,
  AdminAuditLogList,
  AdminOverview,
  AdminUserList,
  ApiEnvelope,
  Language,
  UserProfile,
  VerificationStatus,
} from "@/types/api";

export function AdminDashboard({ lang }: { lang: Language }) {
  const copy = UI_COPY[lang];
  const [loading, setLoading] = useState(true);
  const [authStatus, setAuthStatus] = useState<number | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [overview, setOverview] = useState<AdminOverview | null>(null);
  const [users, setUsers] = useState<UserProfile[]>([]);
  const [logs, setLogs] = useState<AdminAuditLogItem[]>([]);
  const [schemeSlug, setSchemeSlug] = useState("ap-post-matric-scholarship-rtf-mtf");
  const [nextStatus, setNextStatus] = useState<VerificationStatus>("PARTIALLY_VERIFIED");
  const [reviewNote, setReviewNote] = useState("");
  const [actionBanner, setActionBanner] = useState<{ tone: "info" | "error"; text: string } | null>(
    null,
  );

  const fetchDashboardData = useCallback(async () => {
    const overviewRes = await fetch("/api/admin/overview", { cache: "no-store" });
    if (overviewRes.status === 401 || overviewRes.status === 403) {
      setAuthStatus(overviewRes.status);
      setOverview(null);
      setUsers([]);
      setLogs([]);
      return;
    }

    const overviewBody = (await overviewRes.json()) as Partial<ApiEnvelope<AdminOverview>>;
    if (!overviewRes.ok || overviewBody.success !== true || !overviewBody.data) {
      setErrorMsg(
        overviewBody.success === false && overviewBody.error
          ? overviewBody.error.message
          : `Unexpected API status ${overviewRes.status}`,
      );
      return;
    }

    const [usersRes, logsRes] = await Promise.all([
      fetch("/api/admin/users?limit=25&offset=0", { cache: "no-store" }),
      fetch("/api/admin/audit-logs?limit=25&offset=0", { cache: "no-store" }),
    ]);

    const usersBody = (await usersRes.json()) as Partial<ApiEnvelope<AdminUserList>>;
    const logsBody = (await logsRes.json()) as Partial<ApiEnvelope<AdminAuditLogList>>;

    setAuthStatus(200);
    setOverview(overviewBody.data);
    setUsers(usersRes.ok && usersBody.success === true && usersBody.data ? usersBody.data.items : []);
    setLogs(logsRes.ok && logsBody.success === true && logsBody.data ? logsBody.data.items : []);
  }, []);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      await fetchDashboardData();
    } catch {
      setErrorMsg("Unable to reach the admin governance service.");
    } finally {
      setLoading(false);
    }
  }, [fetchDashboardData]);

  useEffect(() => {
    let active = true;
    const init = async () => {
      try {
        await fetchDashboardData();
      } catch {
        if (active) {
          setErrorMsg("Unable to reach the admin governance service.");
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    };
    void init();
    return () => {
      active = false;
    };
  }, [fetchDashboardData]);

  async function toggleUserActive(user: UserProfile) {
    setActionBanner(null);
    const res = await fetch(`/api/admin/users/${encodeURIComponent(user.id)}/status`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      cache: "no-store",
      body: JSON.stringify({ is_active: !user.is_active }),
    });
    const body = (await res.json()) as Partial<ApiEnvelope<UserProfile>>;
    if (res.ok && body.success === true) {
      setActionBanner({
        tone: "info",
        text: `Updated '${user.username}' active=${String(!user.is_active)}. Audit log recorded.`,
      });
      await loadDashboard();
      return;
    }
    setActionBanner({
      tone: "error",
      text: body.success === false && body.error ? body.error.message : `Failed (HTTP ${res.status})`,
    });
  }

  async function handleSchemeStatusSubmit(e: React.FormEvent) {
    e.preventDefault();
    setActionBanner(null);
    const res = await fetch(`/api/admin/schemes/${encodeURIComponent(schemeSlug.trim())}/verification`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      cache: "no-store",
      body: JSON.stringify({
        verification_status: nextStatus,
        review_note: reviewNote.trim() || null,
      }),
    });
    const body = (await res.json()) as Partial<ApiEnvelope<{ slug: string }>>;
    if (res.ok && body.success === true) {
      setActionBanner({
        tone: "info",
        text: `Scheme '${schemeSlug.trim()}' updated to ${nextStatus} and logged.`,
      });
      setReviewNote("");
      await loadDashboard();
      return;
    }
    setActionBanner({
      tone: "error",
      text: body.success === false && body.error ? body.error.message : `Failed (HTTP ${res.status})`,
    });
  }

  if (loading) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
        Verifying administrator session and loading governance data...
      </div>
    );
  }

  if (authStatus === 401) {
    return (
      <StateBanner
        tone="warning"
        title={copy.adminAuthRequiredTitle}
        description={copy.loginSubtitle}
        action={
          <Link
            href={withLang("/login", lang)}
            className="inline-flex min-h-[40px] items-center rounded-md bg-[#0f2744] px-4 py-2 text-xs font-semibold text-white"
          >
            {copy.navLogin}
          </Link>
        }
      />
    );
  }

  if (authStatus === 403) {
    return (
      <StateBanner
        tone="error"
        title={copy.adminForbiddenTitle}
        description={copy.adminSubtitle}
        action={
          <Link
            href={withLang("/schemes", lang)}
            className="inline-flex min-h-[40px] items-center rounded-md bg-[#0f2744] px-4 py-2 text-xs font-semibold text-white"
          >
            {copy.backToSchemes}
          </Link>
        }
      />
    );
  }

  if (errorMsg || !overview) {
    return (
      <StateBanner
        tone="error"
        title={copy.statusUnavailable}
        description={errorMsg ?? "Unexpected service error."}
      />
    );
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-[#0f2744] sm:text-3xl">{copy.adminTitle}</h1>
          <p className="mt-1 text-sm text-slate-600">{copy.adminSubtitle}</p>
        </div>
        <button
          type="button"
          onClick={() => void loadDashboard()}
          className="min-h-[40px] rounded-md border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
        >
          {copy.adminRefreshBtn}
        </button>
      </div>

      {actionBanner ? (
        <StateBanner
          tone={actionBanner.tone}
          title={actionBanner.tone === "info" ? copy.adminTitle : copy.statusUnavailable}
          description={actionBanner.text}
        />
      ) : null}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-xs font-medium text-slate-500">{copy.adminTotalUsers}</p>
          <p className="mt-1 text-2xl font-bold text-[#0f2744]">{overview.total_users}</p>
          <p className="mt-1 text-xs text-slate-600">
            {overview.admin_users} admin · {overview.citizen_users} citizen
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-xs font-medium text-slate-500">{copy.adminActiveAccounts}</p>
          <p className="mt-1 text-2xl font-bold text-emerald-700">{overview.active_users}</p>
          <p className="mt-1 text-xs text-slate-600">RBAC</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-xs font-medium text-slate-500">{copy.adminCatalogSchemes}</p>
          <p className="mt-1 text-2xl font-bold text-[#0f2744]">{overview.total_schemes}</p>
          <p className="mt-1 text-xs text-slate-600">
            {Object.entries(overview.schemes_by_verification_status)
              .map(([k, v]) => `${k}: ${v}`)
              .join(" · ")}
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-xs font-medium text-slate-500">{copy.adminAuditEvents}</p>
          <p className="mt-1 text-2xl font-bold text-[#0f2744]">{overview.total_audit_logs}</p>
          <p className="mt-1 text-xs text-slate-600">{copy.privacySafeguard}</p>
        </div>
      </div>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <h2 className="text-lg font-bold text-[#0f2744]">{copy.adminUpdateSchemeTitle}</h2>
        <form onSubmit={handleSchemeStatusSubmit} className="mt-4 grid gap-4 sm:grid-cols-4">
          <div className="sm:col-span-2">
            <label htmlFor="admin-scheme-slug" className="block text-xs font-semibold text-slate-700">
              Scheme Slug
            </label>
            <input
              id="admin-scheme-slug"
              type="text"
              required
              value={schemeSlug}
              onChange={(e) => setSchemeSlug(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900"
            />
          </div>
          <div>
            <label htmlFor="admin-verif-status" className="block text-xs font-semibold text-slate-700">
              {copy.filterVerificationLabel}
            </label>
            <select
              id="admin-verif-status"
              value={nextStatus}
              onChange={(e) => setNextStatus(e.target.value as VerificationStatus)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
            >
              <option value="VERIFIED">VERIFIED</option>
              <option value="PARTIALLY_VERIFIED">PARTIALLY_VERIFIED</option>
              <option value="UNVERIFIED">UNVERIFIED</option>
              <option value="OUTDATED">OUTDATED</option>
            </select>
          </div>
          <div>
            <label htmlFor="admin-review-note" className="block text-xs font-semibold text-slate-700">
              Audit Note
            </label>
            <input
              id="admin-review-note"
              type="text"
              maxLength={250}
              value={reviewNote}
              onChange={(e) => setReviewNote(e.target.value)}
              placeholder="G.O. review ref..."
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900"
            />
          </div>
          <div className="sm:col-span-4">
            <button
              type="submit"
              className="min-h-[40px] rounded-md bg-[#1d4ed8] px-4 py-2 text-xs font-semibold text-white hover:bg-blue-800"
            >
              {copy.adminUpdateSchemeTitle}
            </button>
          </div>
        </form>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <h2 className="text-lg font-bold text-[#0f2744]">
          {copy.adminUsersTitle} ({users.length})
        </h2>
        <div
          tabIndex={0}
          role="region"
          aria-label={copy.adminUsersTitle}
          className="mt-4 overflow-x-auto"
        >
          <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
            <thead className="bg-slate-50 text-slate-600">
              <tr>
                <th className="px-3 py-2 font-semibold">Username</th>
                <th className="px-3 py-2 font-semibold">Email</th>
                <th className="px-3 py-2 font-semibold">Role</th>
                <th className="px-3 py-2 font-semibold">Status</th>
                <th className="px-3 py-2 font-semibold">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {users.map((u) => (
                <tr key={u.id}>
                  <td className="px-3 py-2.5 font-medium text-[#0f2744]">{u.username}</td>
                  <td className="px-3 py-2.5 text-slate-600">{u.email}</td>
                  <td className="px-3 py-2.5">
                    <span className="rounded bg-slate-100 px-2 py-0.5 font-semibold text-slate-800">
                      {u.role}
                    </span>
                  </td>
                  <td className="px-3 py-2.5">
                    <span
                      className={`font-medium ${u.is_active ? "text-emerald-700" : "text-red-700"}`}
                    >
                      {u.is_active ? "Active" : "Disabled"}
                    </span>
                  </td>
                  <td className="px-3 py-2.5">
                    <button
                      type="button"
                      onClick={() => void toggleUserActive(u)}
                      className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      {u.is_active ? "Disable" : "Enable"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <h2 className="text-lg font-bold text-[#0f2744]">
          {copy.adminAuditLogsTitle} ({logs.length})
        </h2>
        <div
          tabIndex={0}
          role="region"
          aria-label={copy.adminAuditLogsTitle}
          className="mt-4 overflow-x-auto"
        >
          <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
            <thead className="bg-slate-50 text-slate-600">
              <tr>
                <th className="px-3 py-2 font-semibold">Timestamp (UTC)</th>
                <th className="px-3 py-2 font-semibold">Admin</th>
                <th className="px-3 py-2 font-semibold">Action</th>
                <th className="px-3 py-2 font-semibold">Target</th>
                <th className="px-3 py-2 font-semibold">Summary</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {logs.map((log) => (
                <tr key={log.id}>
                  <td className="px-3 py-2.5 whitespace-nowrap text-slate-500">
                    {log.created_at.slice(0, 19).replace("T", " ")}
                  </td>
                  <td className="px-3 py-2.5 font-medium text-[#0f2744]">
                    {log.admin_username ?? log.admin_user_id}
                  </td>
                  <td className="px-3 py-2.5 font-mono text-[11px] text-slate-700">{log.action}</td>
                  <td className="px-3 py-2.5 text-slate-600">
                    {log.target_type ? `${log.target_type}:${log.target_id ?? "-"}` : "-"}
                  </td>
                  <td className="px-3 py-2.5 text-slate-700">{log.summary}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <AdminMonitoringPanels lang={lang} onAfterModeration={() => void loadDashboard()} />
    </div>
  );
}
