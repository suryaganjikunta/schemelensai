import { NextRequest, NextResponse } from "next/server";

import { getApiBaseUrl } from "@/services/api";

export const AUTH_COOKIE_NAME = "schemeproof_session";
export const NO_STORE_HEADERS = { "Cache-Control": "no-store" };

export function isHttpsRequest(request?: NextRequest): boolean {
  if (!request) {
    return process.env.NODE_ENV === "production";
  }
  const forwardedProto = request.headers
    .get("x-forwarded-proto")
    ?.split(",")[0]
    ?.trim()
    .toLowerCase();
  if (forwardedProto) {
    return forwardedProto === "https";
  }
  return request.nextUrl.protocol === "https:";
}

export function setSessionCookie(
  response: NextResponse,
  token: string,
  maxAgeSeconds: number,
  request?: NextRequest,
): void {
  response.cookies.set(AUTH_COOKIE_NAME, token, {
    httpOnly: true,
    sameSite: "lax",
    secure: isHttpsRequest(request),
    path: "/",
    maxAge: maxAgeSeconds,
  });
}

export function clearSessionCookie(response: NextResponse, request?: NextRequest): void {
  response.cookies.set(AUTH_COOKIE_NAME, "", {
    httpOnly: true,
    sameSite: "lax",
    secure: isHttpsRequest(request),
    path: "/",
    maxAge: 0,
  });
}

export function getBearerHeaders(request: NextRequest): Record<string, string> | null {
  const token = request.cookies.get(AUTH_COOKIE_NAME)?.value;
  if (!token || !token.trim()) {
    return null;
  }
  return {
    Authorization: `Bearer ${token.trim()}`,
  };
}

export async function proxyAuthenticatedJson(
  request: NextRequest,
  backendPath: string,
  options: { method: "GET" | "POST" | "PATCH" | "DELETE"; body?: unknown } = { method: "GET" },
): Promise<NextResponse> {
  const authHeaders = getBearerHeaders(request);
  if (!authHeaders) {
    return NextResponse.json(
      {
        success: false,
        error: { code: "unauthorized", message: "Authentication required", details: null },
      },
      { status: 401, headers: NO_STORE_HEADERS },
    );
  }

  const headers: Record<string, string> = { ...authHeaders };
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  let upstream: Response;
  try {
    upstream = await fetch(`${getApiBaseUrl()}${backendPath}`, {
      method: options.method,
      headers,
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      cache: "no-store",
      signal: AbortSignal.timeout(10000),
    });
  } catch (err) {
    const timedOut = err instanceof Error && err.name === "TimeoutError";
    return NextResponse.json(
      {
        success: false,
        error: {
          code: timedOut ? "timeout" : "backend_unavailable",
          message: timedOut
            ? "Request timed out. Please try again."
            : "Backend service is currently unavailable.",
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
        error: {
          code: "invalid_response",
          message: "Received an invalid response from the backend API.",
          details: null,
        },
      },
      { status: 502, headers: NO_STORE_HEADERS },
    );
  }

  const res = NextResponse.json(data, {
    status: upstream.status,
    headers: NO_STORE_HEADERS,
  });
  if (upstream.status === 401) {
    clearSessionCookie(res, request);
  }
  return res;
}
