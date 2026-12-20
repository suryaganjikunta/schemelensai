"use client";

import { useState } from "react";

import { MenuIcon, RefreshIcon, UserIcon } from "@/components/ui/Icons";
import type { UserProfile } from "@/types/api";

export function AdminHeader({
  title,
  subtitle,
  adminUser,
  pendingFraudReports,
  failedLoginsCount,
  onOpenMobileNav,
  onRefresh,
  onNavigate,
  onLogout,
  refreshing,
}: {
  title: string;
  subtitle: string;
  adminUser: UserProfile | null;
  pendingFraudReports: number;
  failedLoginsCount: number;
  onOpenMobileNav: () => void;
  onRefresh: () => void;
  onNavigate: (section: "verifications" | "security") => void;
  onLogout: () => void;
  refreshing?: boolean;
}) {
  const [notifOpen, setNotifOpen] = useState(false);
  const totalNotices = (pendingFraudReports > 0 ? 1 : 0) + (failedLoginsCount > 0 ? 1 : 0);

  return (
    <header className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white px-4 py-3.5 shadow-xs sm:px-6">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileNav}
          aria-label="Open admin menu"
          className="inline-flex min-h-[38px] min-w-[38px] items-center justify-center rounded-lg border border-slate-200 text-slate-700 hover:bg-slate-50 lg:hidden"
        >
          <MenuIcon className="h-5 w-5" />
        </button>
        <div className="min-w-0">
          <h1 className="truncate text-lg font-bold text-[#0f2744] sm:text-xl">{title}</h1>
          <p className="truncate text-xs text-slate-500">{subtitle}</p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={onRefresh}
          disabled={refreshing}
          className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-60"
        >
          <RefreshIcon className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
          Refresh
        </button>

        <div className="relative">
          <button
            type="button"
            onClick={() => setNotifOpen((prev) => !prev)}
            aria-expanded={notifOpen}
            className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            Alerts
            {totalNotices > 0 ? (
              <span className="rounded-full bg-rose-600 px-1.5 py-0.5 text-[10px] font-bold text-white">
                {pendingFraudReports + failedLoginsCount}
              </span>
            ) : (
              <span className="rounded-full bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-slate-600">
                0
              </span>
            )}
          </button>

          {notifOpen ? (
            <div className="absolute right-0 z-30 mt-2 w-72 rounded-xl border border-slate-200 bg-white p-3 shadow-lg">
              <p className="text-xs font-bold text-[#0f2744]">Live Governance Notifications</p>
              <div className="mt-2 space-y-2 text-xs">
                {totalNotices === 0 ? (
                  <p className="text-slate-500">No pending fraud reports or failed logins recorded.</p>
                ) : (
                  <>
                    {pendingFraudReports > 0 ? (
                      <button
                        type="button"
                        onClick={() => {
                          setNotifOpen(false);
                          onNavigate("verifications");
                        }}
                        className="block w-full rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-left text-amber-950 hover:bg-amber-100"
                      >
                        <strong>{pendingFraudReports}</strong> pending citizen fraud report(s) awaiting moderation.
                      </button>
                    ) : null}
                    {failedLoginsCount > 0 ? (
                      <button
                        type="button"
                        onClick={() => {
                          setNotifOpen(false);
                          onNavigate("security");
                        }}
                        className="block w-full rounded-lg border border-rose-200 bg-rose-50 p-2.5 text-left text-rose-950 hover:bg-rose-100"
                      >
                        <strong>{failedLoginsCount}</strong> failed login attempt(s) logged in Security Audit Trail.
                      </button>
                    ) : null}
                  </>
                )}
              </div>
            </div>
          ) : null}
        </div>

        {adminUser ? (
          <div className="hidden items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs sm:flex">
            <UserIcon className="h-3.5 w-3.5 text-[#0f2744]" />
            <span className="font-semibold text-[#0f2744]">{adminUser.username}</span>
            <span className="rounded bg-[#0f2744] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-white">
              {adminUser.role}
            </span>
          </div>
        ) : null}

        <button
          type="button"
          onClick={onLogout}
          className="inline-flex min-h-[36px] items-center rounded-lg border border-slate-300 bg-white px-3 text-xs font-semibold text-slate-700 hover:bg-slate-50"
        >
          Logout
        </button>
      </div>
    </header>
  );
}
