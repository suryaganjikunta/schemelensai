"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { AuditLogsSection } from "@/components/admin/sections/AuditLogsSection";
import { EligibilityMonitoringSection } from "@/components/admin/sections/EligibilityMonitoringSection";
import { OverviewSection } from "@/components/admin/sections/OverviewSection";
import { SchemeManagementSection } from "@/components/admin/sections/SchemeManagementSection";
import { SecurityCenterSection } from "@/components/admin/sections/SecurityCenterSection";
import { UserManagementSection } from "@/components/admin/sections/UserManagementSection";
import { VerificationMonitoringSection } from "@/components/admin/sections/VerificationMonitoringSection";
import { AdminHeader } from "@/components/admin/ui/AdminHeader";
import {
  ADMIN_NAV_ITEMS,
  AdminSidebar,
  type AdminSectionId,
} from "@/components/admin/ui/AdminSidebar";
import { ToastBanner, type ToastNotice } from "@/components/admin/ui/ToastBanner";
import { StateBanner } from "@/components/ui/StateBanner";
import { UI_COPY, withLang } from "@/lib/i18n";
import type {
  AdminDashboardStats,
  ApiEnvelope,
  Language,
  SessionState,
  UserProfile,
} from "@/types/api";

export function AdminDashboard({ lang }: { lang: Language }) {
  const copy = UI_COPY[lang];
  const router = useRouter();

  const [activeSection, setActiveSection] = useState<AdminSectionId>("overview");
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [authStatus, setAuthStatus] = useState<number | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [adminUser, setAdminUser] = useState<UserProfile | null>(null);
  const [stats, setStats] = useState<AdminDashboardStats | null>(null);
  const [toast, setToast] = useState<ToastNotice | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  const fetchOverview = useCallback(async () => {
    const [statsRes, meRes] = await Promise.all([
      fetch("/api/admin/dashboard-stats", { cache: "no-store" }),
      fetch("/api/auth/me", { cache: "no-store" }),
    ]);

    if (statsRes.status === 401 || statsRes.status === 403) {
      setAuthStatus(statsRes.status);
      setStats(null);
      return;
    }

    const statsBody = (await statsRes.json()) as Partial<ApiEnvelope<AdminDashboardStats>>;
    if (!statsRes.ok || statsBody.success !== true || !statsBody.data) {
      setErrorMsg(
        statsBody.success === false && statsBody.error
          ? statsBody.error.message
          : `Unexpected API status ${statsRes.status}`,
      );
      return;
    }

    if (meRes.ok) {
      const meBody = (await meRes.json()) as Partial<ApiEnvelope<SessionState>>;
      if (meBody.success === true && meBody.data?.authenticated && meBody.data.user) {
        setAdminUser(meBody.data.user);
      }
    }

    setAuthStatus(200);
    setErrorMsg(null);
    setStats(statsBody.data);
  }, []);

  const handleRefresh = useCallback(async () => {
    setRefreshing(true);
    try {
      await fetchOverview();
      setRefreshKey((k) => k + 1);
    } catch {
      setErrorMsg("Unable to reach the admin governance service.");
    } finally {
      setRefreshing(false);
    }
  }, [fetchOverview]);

  useEffect(() => {
    let active = true;
    const init = async () => {
      try {
        await fetchOverview();
      } catch {
        if (active) setErrorMsg("Unable to reach the admin governance service.");
      } finally {
        if (active) setLoading(false);
      }
    };
    void init();
    return () => {
      active = false;
    };
  }, [fetchOverview]);

  async function handleLogout() {
    try {
      await fetch("/api/auth/logout", { method: "POST", cache: "no-store" });
    } finally {
      setAdminUser(null);
      setStats(null);
      window.dispatchEvent(new CustomEvent("schemeproof-auth-changed"));
      router.push(withLang("/login", lang));
      router.refresh();
    }
  }

  if (loading) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-8 text-sm text-slate-600 shadow-xs">
        Verifying administrator session and loading SchemeProof AI Governance Console...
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

  const currentMeta = ADMIN_NAV_ITEMS.find((item) => item.id === activeSection) ?? ADMIN_NAV_ITEMS[0];

  return (
    <div className="flex flex-col gap-5 lg:flex-row lg:items-start">
      <AdminSidebar
        active={activeSection}
        onSelect={setActiveSection}
        mobileOpen={mobileNavOpen}
        onCloseMobile={() => setMobileNavOpen(false)}
        pendingFraudCount={stats?.cards.pending_fraud_reports ?? 0}
      />

      <div className="min-w-0 flex-1 space-y-5 overflow-x-auto">
        <AdminHeader
          title={currentMeta.label === "Overview" ? copy.adminTitle : currentMeta.label}
          subtitle={currentMeta.description}
          adminUser={adminUser}
          pendingFraudReports={stats?.cards.pending_fraud_reports ?? 0}
          failedLoginsCount={stats?.cards.failed_logins_count ?? 0}
          onOpenMobileNav={() => setMobileNavOpen(true)}
          onRefresh={() => void handleRefresh()}
          onNavigate={(section) => setActiveSection(section)}
          onLogout={() => void handleLogout()}
          refreshing={refreshing}
        />

        <ToastBanner toast={toast} onDismiss={() => setToast(null)} />

        {activeSection === "overview" ? (
          <OverviewSection
            stats={stats}
            loading={refreshing && !stats}
            error={errorMsg}
            onNavigate={(sec) => setActiveSection(sec)}
          />
        ) : null}

        {activeSection === "schemes" ? (
          <SchemeManagementSection
            key={`schemes-${refreshKey}`}
            onNotify={setToast}
            onMutated={() => void fetchOverview()}
          />
        ) : null}

        {activeSection === "users" ? (
          <UserManagementSection
            key={`users-${refreshKey}`}
            currentAdminId={adminUser?.id}
            onNotify={setToast}
            onMutated={() => void fetchOverview()}
          />
        ) : null}

        {activeSection === "verifications" ? (
          <VerificationMonitoringSection
            key={`verifications-${refreshKey}`}
            onNotify={setToast}
            onMutated={() => void fetchOverview()}
          />
        ) : null}

        {activeSection === "eligibility" ? (
          <EligibilityMonitoringSection
            key={`eligibility-${refreshKey}`}
            onNotify={setToast}
            onMutated={() => void fetchOverview()}
          />
        ) : null}

        {activeSection === "audit-logs" ? (
          <AuditLogsSection key={`audit-${refreshKey}`} />
        ) : null}

        {activeSection === "security" ? (
          <SecurityCenterSection key={`security-${refreshKey}`} />
        ) : null}
      </div>
    </div>
  );
}
