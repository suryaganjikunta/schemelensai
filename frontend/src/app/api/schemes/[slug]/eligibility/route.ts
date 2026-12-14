import { NextRequest, NextResponse } from "next/server";

import { getApiBaseUrl } from "@/services/api";

const NO_STORE_HEADERS = { "Cache-Control": "no-store" };

export async function POST(
  request: NextRequest,
  context: { params: Promise<{ slug: string }> },
) {
  const { slug } = await context.params;
  if (!slug || !slug.trim()) {
    return NextResponse.json(
      {
        success: false,
        error: { code: "validation_error", message: "Scheme slug is required.", details: null },
      },
      { status: 400, headers: NO_STORE_HEADERS },
    );
  }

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

  const targetUrl = `${getApiBaseUrl()}/api/v1/schemes/${encodeURIComponent(slug)}/eligibility`;

  let upstream: Response;
  try {
    upstream = await fetch(targetUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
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
            ? "Eligibility service timed out. Please try again."
            : "Eligibility verification service is currently unavailable.",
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
          message: "Received an invalid response from the eligibility service.",
          details: null,
        },
      },
      { status: 502, headers: NO_STORE_HEADERS },
    );
  }

  return NextResponse.json(data, {
    status: upstream.status,
    headers: NO_STORE_HEADERS,
  });
}
