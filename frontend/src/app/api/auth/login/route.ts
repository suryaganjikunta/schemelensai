import { NextRequest, NextResponse } from "next/server";

import { NO_STORE_HEADERS, setSessionCookie } from "@/lib/authCookie";
import { getApiBaseUrl } from "@/services/api";
import type { ApiEnvelope, AuthLoginPayload } from "@/types/api";

export async function POST(request: NextRequest) {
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

  let upstream: Response;
  try {
    upstream = await fetch(`${getApiBaseUrl()}/api/v1/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
      signal: AbortSignal.timeout(10000),
    });
  } catch {
    return NextResponse.json(
      {
        success: false,
        error: {
          code: "backend_unavailable",
          message: "Authentication service is currently unavailable.",
          details: null,
        },
      },
      { status: 503, headers: NO_STORE_HEADERS },
    );
  }

  let body: Partial<ApiEnvelope<AuthLoginPayload>>;
  try {
    body = (await upstream.json()) as Partial<ApiEnvelope<AuthLoginPayload>>;
  } catch {
    return NextResponse.json(
      {
        success: false,
        error: { code: "invalid_response", message: "Invalid API response.", details: null },
      },
      { status: 502, headers: NO_STORE_HEADERS },
    );
  }

  if (upstream.ok && body.success === true && body.data?.access_token && body.data.user) {
    // Store JWT strictly in an HttpOnly cookie; expose only sanitized user metadata to browser JS.
    const res = NextResponse.json(
      { success: true, data: { user: body.data.user } },
      { status: 200, headers: NO_STORE_HEADERS },
    );
    setSessionCookie(res, body.data.access_token, body.data.expires_in || 3600, request);
    return res;
  }

  return NextResponse.json(body, { status: upstream.status, headers: NO_STORE_HEADERS });
}
