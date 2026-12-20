import { NextRequest, NextResponse } from "next/server";

import { NO_STORE_HEADERS, proxyAuthenticatedJson } from "@/lib/authCookie";

export async function GET(request: NextRequest) {
  return proxyAuthenticatedJson(request, "/api/v1/citizen/eligibility-history", { method: "GET" });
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
  return proxyAuthenticatedJson(request, "/api/v1/citizen/eligibility-history", {
    method: "POST",
    body: payload,
  });
}
