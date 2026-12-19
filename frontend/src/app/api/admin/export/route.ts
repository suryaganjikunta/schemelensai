import { NextRequest, NextResponse } from "next/server";

import { AUTH_COOKIE_NAME } from "@/lib/authCookie";
import { getApiBaseUrl } from "@/services/api";

export async function GET(request: NextRequest) {
  const token = request.cookies.get(AUTH_COOKIE_NAME)?.value;
  if (!token) {
    return NextResponse.json(
      { success: false, error: { code: "unauthorized", message: "Authentication required.", details: null } },
      { status: 401, headers: { "Cache-Control": "no-store" } },
    );
  }

  let upstream: Response;
  try {
    upstream = await fetch(`${getApiBaseUrl()}/api/v1/admin/export/report`, {
      method: "GET",
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
      signal: AbortSignal.timeout(15000),
    });
  } catch {
    return NextResponse.json(
      { success: false, error: { code: "backend_unavailable", message: "Export service unavailable.", details: null } },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }

  const text = await upstream.text();
  return new NextResponse(text, {
    status: upstream.status,
    headers: {
      "Cache-Control": "no-store",
      "Content-Type": upstream.headers.get("content-type") || "application/json",
      ...(upstream.ok
        ? {
            "Content-Disposition":
              'attachment; filename="schemeproof-governance-report.json"',
          }
        : {}),
    },
  });
}
