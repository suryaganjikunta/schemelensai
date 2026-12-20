import { NextRequest } from "next/server";

import { proxyAuthenticatedJson } from "@/lib/authCookie";

export async function GET(request: NextRequest) {
  return proxyAuthenticatedJson(request, "/api/v1/admin/dashboard-stats", { method: "GET" });
}
