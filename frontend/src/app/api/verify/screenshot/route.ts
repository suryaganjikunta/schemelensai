import { NextRequest, NextResponse } from "next/server";

import { getApiBaseUrl } from "@/services/api";

const NO_STORE_HEADERS = { "Cache-Control": "no-store" };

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
    upstream = await fetch(`${getApiBaseUrl()}/api/v1/verify/screenshot`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
      signal: AbortSignal.timeout(25000),
    });
  } catch (err) {
    const timedOut = err instanceof Error && err.name === "TimeoutError";
    return NextResponse.json(
      {
        success: false,
        error: {
          code: timedOut ? "timeout" : "backend_unavailable",
          message: timedOut
            ? "Screenshot OCR verification timed out. Please retry with a clearer image or paste the text."
            : "Screenshot verification service is currently unavailable.",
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
          message: "Received an invalid response from the screenshot verification service.",
          details: null,
        },
      },
      { status: 502, headers: NO_STORE_HEADERS },
    );
  }

  return NextResponse.json(data, { status: upstream.status, headers: NO_STORE_HEADERS });
}
