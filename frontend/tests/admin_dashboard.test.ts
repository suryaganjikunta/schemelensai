import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const TESTS_DIR = path.dirname(fileURLToPath(import.meta.url));
const FRONTEND_DIR = path.resolve(TESTS_DIR, "..");

function readFrontend(relPath: string): string {
  return fs.readFileSync(path.join(FRONTEND_DIR, relPath), "utf-8");
}

test("Admin Dashboard wires all 7 functional sections, sidebar, header, logout, and RBAC gates", () => {
  const dash = readFrontend("src/components/admin/AdminDashboard.tsx");
  assert.ok(dash.includes("OverviewSection"));
  assert.ok(dash.includes("SchemeManagementSection"));
  assert.ok(dash.includes("UserManagementSection"));
  assert.ok(dash.includes("VerificationMonitoringSection"));
  assert.ok(dash.includes("EligibilityMonitoringSection"));
  assert.ok(dash.includes("AuditLogsSection"));
  assert.ok(dash.includes("SecurityCenterSection"));
  assert.ok(dash.includes("authStatus === 401"));
  assert.ok(dash.includes("authStatus === 403"));
  assert.ok(dash.includes("overflow-x-auto"));
  assert.ok(dash.includes("/api/auth/logout"));
});

test("All admin API proxy routes exist and use proxyAuthenticatedJson", () => {
  const proxies = [
    "src/app/api/admin/dashboard-stats/route.ts",
    "src/app/api/admin/schemes/route.ts",
    "src/app/api/admin/schemes/[slug]/route.ts",
    "src/app/api/admin/users/[id]/role/route.ts",
    "src/app/api/admin/users/[id]/activity/route.ts",
    "src/app/api/admin/users/[id]/status/route.ts",
    "src/app/api/admin/verifications/route.ts",
    "src/app/api/admin/eligibility-monitoring/route.ts",
    "src/app/api/admin/security-center/route.ts",
    "src/app/api/admin/security-audit-logs/route.ts",
  ];
  for (const rel of proxies) {
    const src = readFrontend(rel);
    assert.ok(src.includes("proxyAuthenticatedJson"), `${rel} must use proxyAuthenticatedJson`);
  }
});

test("Admin charts provide honest empty states, Security Center has no fake score, and R2 classifier stays read-only", () => {
  const charts = readFrontend("src/components/admin/ui/AdminCharts.tsx");
  assert.ok(charts.includes("emptyMessage"));
  assert.ok(charts.includes("total === 0"));
  assert.ok(charts.includes("data.length === 0"));

  const sec = readFrontend("src/components/admin/sections/SecurityCenterSection.tsx");
  assert.ok(sec.includes("No synthetic security score"));
  assert.ok(sec.includes("postgresql_live_tested"));

  const ver = readFrontend("src/components/admin/sections/VerificationMonitoringSection.tsx");
  assert.ok(ver.includes("Read-Only Production Classifier"));
  assert.ok(ver.includes("v3_linear NOT deployed"));
  assert.ok(ver.includes("UNKNOWN_NEEDS_REVIEW enforced"));
});

test("Destructive actions and role changes require ConfirmDialog", () => {
  const schemes = readFrontend("src/components/admin/sections/SchemeManagementSection.tsx");
  const users = readFrontend("src/components/admin/sections/UserManagementSection.tsx");
  assert.ok(schemes.includes("<ConfirmDialog"));
  assert.ok(users.includes("<ConfirmDialog"));
  assert.ok(users.includes("Revoke ADMIN Role"));
  assert.ok(users.includes("Assign ADMIN Role"));
});
