import { NextRequest, NextResponse } from "next/server";

import { NO_STORE_HEADERS, proxyAuthenticatedJson } from "@/lib/authCookie";

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ slug: string }> },
) {
  const { slug } = await context.params;
  return proxyAuthenticatedJson(
    request,
    `/api/v1/admin/schemes/${encodeURIComponent(slug)}`,
    { method: "GET" },
  );
}

export async function PATCH(
  request: NextRequest,
  context: { params: Promise<{ slug: string }> },
) {
  const { slug } = await context.params;
  let payload: unknown;
  try {
    payload = await request.json();
  } catch {
    return NextResponse.json(
      { success: false, error: { code: "bad_request", message: "Invalid JSON body.", details: null } },
      { status: 400, headers: NO_STORE_HEADERS },
    );
  }
  return proxyAuthenticatedJson(
    request,
    `/api/v1/admin/schemes/${encodeURIComponent(slug)}`,
    { method: "PATCH", body: payload },
  );
}

export async function DELETE(
  request: NextRequest,
  context: { params: Promise<{ slug: string }> },
) {
  const { slug } = await context.params;
  return proxyAuthenticatedJson(
    request,
    `/api/v1/admin/schemes/${encodeURIComponent(slug)}`,
    { method: "DELETE" },
  );
}
