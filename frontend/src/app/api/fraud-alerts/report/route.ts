import { NextRequest, NextResponse } from "next/server";

import { getApiBaseUrl } from "@/services/api";

const NO_STORE_HEADERS = { "Cache-Control": "no-store" };

export async function POST(request: NextRequest) {
  let payload: unknown;
  try {
    payload = await request.json();
  } catch {
    return NextResponse.json(
      { success: false, error: { code: "invalid_json", message: "Invalid JSON body.", details: null } },
      { status: 400, headers: NO_STORE_HEADERS },
    );
  }

  let upstream: Response;
  try {
    upstream = await fetch(`${getApiBaseUrl()}/api/v1/fraud-alerts/report`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
      signal: AbortSignal.timeout(15000),
    });
  } catch {
    return NextResponse.json(
      { success: false, error: { code: "backend_unavailable", message: "Fraud reporting service is unavailable.", details: null } },
      { status: 503, headers: NO_STORE_HEADERS },
    );
  }

  const data = await upstream.json().catch(() => ({
    success: false,
    error: { code: "invalid_response", message: "Invalid response from fraud reporting service.", details: null },
  }));
  return NextResponse.json(data, { status: upstream.status, headers: NO_STORE_HEADERS });
}
