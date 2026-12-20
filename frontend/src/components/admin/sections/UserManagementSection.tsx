"use client";

import { useCallback, useEffect, useState } from "react";

import { ConfirmDialog } from "@/components/admin/ui/ConfirmDialog";
import { AdminTableSkeleton, PaginationBar } from "@/components/admin/ui/PaginationBar";
import type { ToastNotice } from "@/components/admin/ui/ToastBanner";
import { StateBanner } from "@/components/ui/StateBanner";
import type { AdminUserActivity, AdminUserList, ApiEnvelope, UserProfile, UserRole } from "@/types/api";

const LIMIT = 15;

export function UserManagementSection({
  currentAdminId,
  onNotify,
  onMutated,
}: {
  currentAdminId?: string;
  onNotify: (toast: ToastNotice) => void;
  onMutated: () => void;
}) {
  const [users, setUsers] = useState<UserProfile[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [activeFilter, setActiveFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [activityModal, setActivityModal] = useState<AdminUserActivity | null>(null);
  const [confirmStatus, setConfirmStatus] = useState<UserProfile | null>(null);
  const [confirmRole, setConfirmRole] = useState<{ user: UserProfile; nextRole: UserRole } | null>(null);
  const [busy, setBusy] = useState(false);

  const loadUsers = useCallback(async () => {
    setLoading(true);
    setError(null);
    const qs = new URLSearchParams({ limit: String(LIMIT), offset: String(offset) });
    if (search.trim()) qs.set("search", search.trim());
    if (roleFilter) qs.set("role", roleFilter);
    if (activeFilter !== "") qs.set("is_active", activeFilter);

    try {
      const res = await fetch(`/api/admin/users?${qs.toString()}`, { cache: "no-store" });
      const body = (await res.json()) as Partial<ApiEnvelope<AdminUserList>>;
      if (res.ok && body.success === true && body.data) {
        setUsers(body.data.items);
        setTotal(body.data.total);
      } else {
        setError(body.success === false && body.error ? body.error.message : `HTTP ${res.status}`);
      }
    } catch {
      setError("Unable to load registered users.");
    } finally {
      setLoading(false);
    }
  }, [offset, search, roleFilter, activeFilter]);

  useEffect(() => {
    void Promise.resolve().then(loadUsers);
  }, [loadUsers]);

  async function viewActivity(userId: string) {
    try {
      const res = await fetch(`/api/admin/users/${encodeURIComponent(userId)}/activity`, { cache: "no-store" });
      const body = (await res.json()) as Partial<ApiEnvelope<AdminUserActivity>>;
      if (res.ok && body.success === true && body.data) {
        setActivityModal(body.data);
      } else {
        onNotify({ tone: "error", text: "Unable to load user activity." });
      }
    } catch {
      onNotify({ tone: "error", text: "Network error loading user activity." });
    }
  }

  async function applyStatusToggle() {
    if (!confirmStatus) return;
    setBusy(true);
    try {
      const res = await fetch(`/api/admin/users/${encodeURIComponent(confirmStatus.id)}/status`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        body: JSON.stringify({ is_active: !confirmStatus.is_active }),
      });
      const body = (await res.json()) as Partial<ApiEnvelope<UserProfile>>;
      if (res.ok && body.success === true) {
        onNotify({
          tone: "success",
          text: `Updated '${confirmStatus.username}' status to ${!confirmStatus.is_active ? "Active" : "Disabled"}.`,
        });
        setConfirmStatus(null);
        await loadUsers();
        onMutated();
      } else {
        onNotify({
          tone: "error",
          text: body.success === false && body.error ? body.error.message : `HTTP ${res.status}`,
        });
      }
    } catch {
      onNotify({ tone: "error", text: "Network error updating user status." });
    } finally {
      setBusy(false);
    }
  }

  async function applyRoleUpdate() {
    if (!confirmRole) return;
    setBusy(true);
    try {
      const res = await fetch(`/api/admin/users/${encodeURIComponent(confirmRole.user.id)}/role`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        body: JSON.stringify({ role: confirmRole.nextRole }),
      });
      const body = (await res.json()) as Partial<ApiEnvelope<UserProfile>>;
      if (res.ok && body.success === true) {
        onNotify({
          tone: "success",
          text: `Role for '${confirmRole.user.username}' changed to ${confirmRole.nextRole} and audited.`,
        });
        setConfirmRole(null);
        await loadUsers();
        onMutated();
      } else {
        onNotify({
          tone: "error",
          text: body.success === false && body.error ? body.error.message : `HTTP ${res.status}`,
        });
      }
    } catch {
      onNotify({ tone: "error", text: "Network error updating user role." });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
        <p className="text-sm font-bold text-[#0f2744]">Registered User Management ({total})</p>
        <p className="mt-0.5 text-xs text-slate-500">
          Password hashes and sensitive credentials are never exposed. Role and status changes require confirmation and are audit logged.
        </p>
        <div className="mt-3 grid gap-2.5 sm:grid-cols-3">
          <input
            type="search"
            value={search}
            onChange={(e) => {
              setOffset(0);
              setSearch(e.target.value);
            }}
            placeholder="Search username or email..."
            className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
          />
          <select
            value={roleFilter}
            onChange={(e) => {
              setOffset(0);
              setRoleFilter(e.target.value);
            }}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
          >
            <option value="">All Roles</option>
            <option value="CITIZEN">CITIZEN</option>
            <option value="ADMIN">ADMIN</option>
          </select>
          <select
            value={activeFilter}
            onChange={(e) => {
              setOffset(0);
              setActiveFilter(e.target.value);
            }}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
          >
            <option value="">All Statuses</option>
            <option value="true">Active Only</option>
            <option value="false">Disabled Only</option>
          </select>
        </div>
      </div>

      {error ? <StateBanner tone="error" title="Load Error" description={error} /> : null}

      <div className="rounded-xl border border-slate-200 bg-white shadow-xs">
        {loading ? (
          <AdminTableSkeleton rows={5} />
        ) : users.length === 0 ? (
          <p className="p-8 text-center text-xs text-slate-500">No users match the current filter.</p>
        ) : (
          <div className="p-4">
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                <thead className="bg-slate-50 text-slate-600">
                  <tr>
                    <th className="px-3 py-2 font-semibold">Username</th>
                    <th className="px-3 py-2 font-semibold">Email</th>
                    <th className="px-2 py-2 font-semibold">Role</th>
                    <th className="px-2 py-2 font-semibold">Status</th>
                    <th className="px-2 py-2 font-semibold">Created</th>
                    <th className="px-3 py-2 font-semibold">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {users.map((u) => {
                    const isSelf = currentAdminId === u.id;
                    const nextRole: UserRole = u.role === "ADMIN" ? "CITIZEN" : "ADMIN";
                    return (
                      <tr key={u.id}>
                        <td className="px-3 py-2.5 font-semibold text-[#0f2744]">
                          {u.username}
                          {isSelf ? <span className="ml-1.5 text-[10px] text-slate-400">(you)</span> : null}
                        </td>
                        <td className="px-3 py-2.5 text-slate-600">{u.email}</td>
                        <td className="px-2 py-2.5">
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                              u.role === "ADMIN" ? "bg-[#0f2744] text-white" : "bg-slate-100 text-slate-700"
                            }`}
                          >
                            {u.role}
                          </span>
                        </td>
                        <td className="px-2 py-2.5">
                          <span className={`font-semibold ${u.is_active ? "text-emerald-700" : "text-rose-700"}`}>
                            {u.is_active ? "Active" : "Disabled"}
                          </span>
                        </td>
                        <td className="px-2 py-2.5 whitespace-nowrap text-slate-500">
                          {u.created_at.slice(0, 10)}
                        </td>
                        <td className="px-3 py-2.5 whitespace-nowrap">
                          <div className="flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => void viewActivity(u.id)}
                              className="rounded border border-slate-300 bg-white px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                            >
                              Activity
                            </button>
                            <button
                              type="button"
                              disabled={isSelf && u.role === "ADMIN"}
                              onClick={() => setConfirmRole({ user: u, nextRole })}
                              className="rounded border border-blue-200 bg-blue-50 px-2 py-1 text-[11px] font-semibold text-[#1d4ed8] hover:bg-blue-100 disabled:opacity-40"
                            >
                              {u.role === "ADMIN" ? "Revoke Admin" : "Make Admin"}
                            </button>
                            <button
                              type="button"
                              disabled={isSelf && u.is_active}
                              onClick={() => setConfirmStatus(u)}
                              className="rounded border border-slate-300 bg-white px-2 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40"
                            >
                              {u.is_active ? "Disable" : "Enable"}
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <div className="mt-3">
              <PaginationBar total={total} limit={LIMIT} offset={offset} onPageChange={setOffset} />
            </div>
          </div>
        )}
      </div>

      {activityModal ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
          <div className="fixed inset-0 bg-slate-900/50" onClick={() => setActivityModal(null)} aria-hidden="true" />
          <div className="relative z-10 max-h-[85vh] w-full max-w-xl space-y-3 overflow-y-auto rounded-2xl border border-slate-200 bg-white p-6 shadow-xl text-xs">
            <h3 className="text-base font-bold text-[#0f2744]">
              Permitted Account Details: {activityModal.user.username}
            </h3>
            <div className="grid grid-cols-2 gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3">
              <p><strong>Role:</strong> {activityModal.user.role}</p>
              <p><strong>Status:</strong> {activityModal.user.is_active ? "Active" : "Disabled"}</p>
              <p><strong>Saved Bookmarks:</strong> {activityModal.bookmarks_count}</p>
              <p><strong>Saved Checks:</strong> {activityModal.saved_eligibility_records_count}</p>
            </div>
            <p className="font-semibold text-[#0f2744]">Recent Security Events</p>
            {activityModal.recent_events.length === 0 ? (
              <p className="text-slate-500">No security audit events recorded for this user yet.</p>
            ) : (
              <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                {activityModal.recent_events.map((ev) => (
                  <li key={ev.id} className="flex items-center justify-between gap-2 px-3 py-2">
                    <span className="font-mono text-[11px] text-[#0f2744]">{ev.action}</span>
                    <span className="text-slate-500">{ev.timestamp ? ev.timestamp.slice(0, 19).replace("T", " ") : "-"}</span>
                  </li>
                ))}
              </ul>
            )}
            <div className="flex justify-end">
              <button type="button" onClick={() => setActivityModal(null)} className="min-h-[36px] rounded-lg border border-slate-300 px-4 font-semibold text-slate-700">Close</button>
            </div>
          </div>
        </div>
      ) : null}

      <ConfirmDialog
        open={confirmStatus !== null}
        title={confirmStatus?.is_active ? "Disable User Account" : "Enable User Account"}
        description={
          confirmStatus?.is_active
            ? `Disable account '${confirmStatus.username}'? The user will no longer be able to sign in.`
            : `Re-enable account '${confirmStatus?.username ?? ""}'?`
        }
        confirmLabel={confirmStatus?.is_active ? "Disable" : "Enable"}
        destructive={Boolean(confirmStatus?.is_active)}
        busy={busy}
        onConfirm={() => void applyStatusToggle()}
        onCancel={() => setConfirmStatus(null)}
      />

      <ConfirmDialog
        open={confirmRole !== null}
        title={confirmRole?.nextRole === "ADMIN" ? "Assign ADMIN Role" : "Revoke ADMIN Role"}
        description={
          confirmRole
            ? `Change '${confirmRole.user.username}' from ${confirmRole.user.role} to ${confirmRole.nextRole}? This privilege change is recorded permanently in the audit log.`
            : ""
        }
        confirmLabel={confirmRole?.nextRole === "ADMIN" ? "Assign Admin" : "Revoke Admin"}
        destructive={confirmRole?.nextRole !== "ADMIN"}
        busy={busy}
        onConfirm={() => void applyRoleUpdate()}
        onCancel={() => setConfirmRole(null)}
      />
    </div>
  );
}
