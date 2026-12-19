import { NextResponse } from "next/server";

import { getApiBaseUrl } from "@/services/api";

const NO_STORE_HEADERS = { "Cache-Control": "no-store" };

export async function GET() {
  let upstream: Response;
  try {
    upstream = await fetch(`${getApiBaseUrl()}/api/v1/sources/registry`, {
      method: "GET",
      cache: "no-store",
      signal: AbortSignal.timeout(10000),
    });
  } catch {
    return NextResponse.json(
      { success: false, error: { code: "backend_unavailable", message: "Source registry service is unavailable.", details: null } },
      { status: 503, headers: NO_STORE_HEADERS },
    );
  }

  const data = await upstream.json().catch(() => ({
    success: false,
    error: { code: "invalid_response", message: "Invalid response from source registry endpoint.", details: null },
  }));
  return NextResponse.json(data, { status: upstream.status, headers: NO_STORE_HEADERS });
}
