import { NextRequest, NextResponse } from "next/server";

import { clearSessionCookie, getBearerHeaders, NO_STORE_HEADERS } from "@/lib/authCookie";
import { getApiBaseUrl } from "@/services/api";

export async function GET(request: NextRequest) {
  const authHeaders = getBearerHeaders(request);
  if (!authHeaders) {
    return NextResponse.json(
      { success: true, data: { authenticated: false, user: null } },
      { status: 200, headers: NO_STORE_HEADERS },
    );
  }

  try {
    const upstream = await fetch(`${getApiBaseUrl()}/api/v1/auth/me`, {
      method: "GET",
      headers: authHeaders,
      cache: "no-store",
      signal: AbortSignal.timeout(8000),
    });
    const body = await upstream.json();
    if (upstream.ok && body?.success === true && body?.data) {
      return NextResponse.json(
        { success: true, data: { authenticated: true, user: body.data } },
        { status: 200, headers: NO_STORE_HEADERS },
      );
    }

    const res = NextResponse.json(
      { success: true, data: { authenticated: false, user: null } },
      { status: 200, headers: NO_STORE_HEADERS },
    );
    if (upstream.status === 401) {
      clearSessionCookie(res);
    }
    return res;
  } catch {
    return NextResponse.json(
      { success: true, data: { authenticated: false, user: null } },
      { status: 200, headers: NO_STORE_HEADERS },
    );
  }
}
