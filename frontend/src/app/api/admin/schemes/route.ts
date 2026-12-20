import { NextRequest, NextResponse } from "next/server";

import { NO_STORE_HEADERS, proxyAuthenticatedJson } from "@/lib/authCookie";

export async function GET(request: NextRequest) {
  const qs = request.nextUrl.searchParams.toString();
  const path = qs ? `/api/v1/admin/schemes?${qs}` : "/api/v1/admin/schemes";
  return proxyAuthenticatedJson(request, path, { method: "GET" });
}

export async function POST(request: NextRequest) {
  let payload: unknown;
  try {
    payload = await request.json();
  } catch {
    return NextResponse.json(
      { success: false, error: { code: "bad_request", message: "Invalid JSON body.", details: null } },
      { status: 400, headers: NO_STORE_HEADERS },
    );
  }
  return proxyAuthenticatedJson(request, "/api/v1/admin/schemes", {
    method: "POST",
    body: payload,
  });
}
