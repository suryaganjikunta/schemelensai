import { NextResponse } from "next/server";

import { getApiBaseUrl } from "@/services/api";

const NO_STORE_HEADERS = { "Cache-Control": "no-store" };

export async function GET() {
  let upstream: Response;
  try {
    upstream = await fetch(`${getApiBaseUrl()}/api/v1/verify/ocr/status`, {
      method: "GET",
      cache: "no-store",
      signal: AbortSignal.timeout(12000),
    });
  } catch (err) {
    const timedOut = err instanceof Error && err.name === "TimeoutError";
    return NextResponse.json(
      {
        success: false,
        error: {
          code: timedOut ? "timeout" : "backend_unavailable",
          message: timedOut
            ? "OCR capability check timed out."
            : "OCR capability service is currently unavailable.",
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
          message: "Received an invalid response from the OCR capability endpoint.",
          details: null,
        },
      },
      { status: 502, headers: NO_STORE_HEADERS },
    );
  }

  return NextResponse.json(data, { status: upstream.status, headers: NO_STORE_HEADERS });
}
