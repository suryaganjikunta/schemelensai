"use client";

import type { ReactNode } from "react";

import {
  AlertTriangleIcon,
  BuildingIcon,
  CheckCircleIcon,
  CloseIcon,
  FileTextIcon,
  LayersIcon,
  ShieldCheckIcon,
  UserIcon,
} from "@/components/ui/Icons";

export type AdminSectionId =
  | "overview"
  | "schemes"
  | "users"
  | "verifications"
  | "eligibility"
  | "audit-logs"
  | "security";

export const ADMIN_NAV_ITEMS: Array<{
  id: AdminSectionId;
  label: string;
  description: string;
  icon: (props: { className?: string }) => ReactNode;
}> = [
  { id: "overview", label: "Overview", description: "KPIs, trends & system health", icon: LayersIcon },
  { id: "schemes", label: "Schemes", description: "CRUD, sources & status", icon: BuildingIcon },
  { id: "users", label: "Users", description: "Roles, accounts & activity", icon: UserIcon },
  { id: "verifications", label: "Verifications", description: "R1/R2 monitor & moderation", icon: AlertTriangleIcon },
  { id: "eligibility", label: "Eligibility", description: "R3 stats & rule freshness", icon: CheckCircleIcon },
  { id: "audit-logs", label: "Audit Logs", description: "Security & admin trail", icon: FileTextIcon },
  { id: "security", label: "Security Center", description: "Auth, RBAC & env checks", icon: ShieldCheckIcon },
];

export function AdminSidebar({
  active,
  onSelect,
  mobileOpen,
  onCloseMobile,
  pendingFraudCount,
}: {
  active: AdminSectionId;
  onSelect: (id: AdminSectionId) => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  pendingFraudCount?: number;
}) {
  const navContent = (
    <div className="flex h-full flex-col justify-between bg-[#0f2744] text-slate-100">
      <div>
        <div className="flex items-center justify-between border-b border-white/10 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-white/10 text-white">
              <ShieldCheckIcon className="h-4.5 w-4.5" />
            </span>
            <div>
              <p className="text-sm font-bold tracking-tight text-white">SchemeProof Admin</p>
              <p className="text-[10px] uppercase tracking-wider text-slate-300">Governance Console</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onCloseMobile}
            aria-label="Close admin sidebar"
            className="rounded-md p-1 text-slate-300 hover:bg-white/10 hover:text-white lg:hidden"
          >
            <CloseIcon className="h-5 w-5" />
          </button>
        </div>

        <nav aria-label="Admin sections" className="space-y-1 p-3">
          {ADMIN_NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isActive = active === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  onSelect(item.id);
                  onCloseMobile();
                }}
                aria-current={isActive ? "page" : undefined}
                className={`flex w-full items-center justify-between gap-2 rounded-lg px-3 py-2.5 text-left text-xs transition-colors ${
                  isActive
                    ? "bg-white font-semibold text-[#0f2744] shadow-xs"
                    : "text-slate-200 hover:bg-white/10 hover:text-white"
                }`}
              >
                <span className="flex min-w-0 items-center gap-2.5">
                  <Icon className="h-4 w-4 shrink-0" />
                  <span className="truncate">{item.label}</span>
                </span>
                {item.id === "verifications" && (pendingFraudCount ?? 0) > 0 ? (
                  <span
                    className={`rounded-full px-1.5 py-0.5 text-[10px] font-bold ${
                      isActive ? "bg-rose-600 text-white" : "bg-rose-500 text-white"
                    }`}
                  >
                    {pendingFraudCount}
                  </span>
                ) : null}
              </button>
            );
          })}
        </nav>
      </div>

      <div className="border-t border-white/10 p-4">
        <a
          href="/api/admin/export"
          download="schemeproof-governance-report.json"
          className="flex min-h-[38px] w-full items-center justify-center rounded-lg border border-white/20 bg-white/10 px-3 text-xs font-semibold text-white transition-colors hover:bg-white/20"
        >
          Export Governance JSON
        </a>
        <p className="mt-2.5 text-center text-[10px] text-slate-300">
          RBAC Enforced · Audit Logged
        </p>
      </div>
    </div>
  );

  return (
    <>
      <aside className="hidden w-60 shrink-0 overflow-hidden rounded-2xl border border-slate-200 shadow-xs lg:block">
        {navContent}
      </aside>

      {mobileOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden" role="dialog" aria-modal="true" aria-label="Admin navigation">
          <div className="fixed inset-0 bg-slate-900/50" onClick={onCloseMobile} aria-hidden="true" />
          <div className="relative z-10 h-full w-64 max-w-[85vw] shadow-xl">{navContent}</div>
        </div>
      ) : null}
    </>
  );
}
