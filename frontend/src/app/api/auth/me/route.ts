import { NextRequest, NextResponse } from "next/server";

import {
  clearSessionCookie,
  getBearerHeaders,
  NO_STORE_HEADERS,
  proxyAuthenticatedJson,
} from "@/lib/authCookie";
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

export async function PATCH(request: NextRequest) {
  let payload: unknown;
  try {
    payload = await request.json();
  } catch {
    return NextResponse.json(
      {
        success: false,
        error: { code: "bad_request", message: "Invalid JSON request body.", details: null },
      },
      { status: 400, headers: NO_STORE_HEADERS },
    );
  }
  return proxyAuthenticatedJson(request, "/api/v1/auth/me", { method: "PATCH", body: payload });
}
