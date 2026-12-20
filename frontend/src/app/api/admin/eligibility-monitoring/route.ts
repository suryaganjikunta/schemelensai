import { NextRequest } from "next/server";

import { proxyAuthenticatedJson } from "@/lib/authCookie";

export async function GET(request: NextRequest) {
  const qs = request.nextUrl.searchParams.toString();
  const path = qs
    ? `/api/v1/admin/eligibility-monitoring?${qs}`
    : "/api/v1/admin/eligibility-monitoring";
  return proxyAuthenticatedJson(request, path, { method: "GET" });
}
