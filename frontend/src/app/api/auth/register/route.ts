import { NextRequest, NextResponse } from "next/server";

import { NO_STORE_HEADERS } from "@/lib/authCookie";
import { getApiBaseUrl } from "@/services/api";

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
    upstream = await fetch(`${getApiBaseUrl()}/api/v1/auth/register`, {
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

  let data: unknown;
  try {
    data = await upstream.json();
  } catch {
    return NextResponse.json(
      {
        success: false,
        error: { code: "invalid_response", message: "Invalid API response.", details: null },
      },
      { status: 502, headers: NO_STORE_HEADERS },
    );
  }

  return NextResponse.json(data, { status: upstream.status, headers: NO_STORE_HEADERS });
}
