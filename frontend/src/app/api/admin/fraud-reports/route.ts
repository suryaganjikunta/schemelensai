import { NextRequest } from "next/server";

import { proxyAuthenticatedJson } from "@/lib/authCookie";

export async function GET(request: NextRequest) {
  const sp = request.nextUrl.searchParams;
  const qs = new URLSearchParams();
  const status = sp.get("status");
  if (status) qs.set("status", status);
  qs.set("limit", sp.get("limit") || "25");
  qs.set("offset", sp.get("offset") || "0");
  return proxyAuthenticatedJson(request, `/api/v1/admin/fraud-reports?${qs.toString()}`, {
    method: "GET",
  });
}
