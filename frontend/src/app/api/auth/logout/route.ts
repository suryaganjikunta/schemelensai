import { NextRequest, NextResponse } from "next/server";

import { clearSessionCookie, getBearerHeaders, NO_STORE_HEADERS } from "@/lib/authCookie";
import { getApiBaseUrl } from "@/services/api";

export async function POST(request: NextRequest) {
  const authHeaders = getBearerHeaders(request);
  if (authHeaders) {
    try {
      await fetch(`${getApiBaseUrl()}/api/v1/auth/logout`, {
        method: "POST",
        headers: authHeaders,
        cache: "no-store",
        signal: AbortSignal.timeout(5000),
      });
    } catch {
      // Clear local session cookie even if backend is temporarily unreachable.
    }
  }

  const res = NextResponse.json(
    { success: true, data: { revoked: true } },
    { status: 200, headers: NO_STORE_HEADERS },
  );
  clearSessionCookie(res, request);
  return res;
}
