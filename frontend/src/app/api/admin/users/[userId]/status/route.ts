import { NextRequest, NextResponse } from "next/server";

import { NO_STORE_HEADERS, proxyAuthenticatedJson } from "@/lib/authCookie";

export async function PATCH(
  request: NextRequest,
  context: { params: Promise<{ userId: string }> },
) {
  const { userId } = await context.params;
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
  return proxyAuthenticatedJson(
    request,
    `/api/v1/admin/users/${encodeURIComponent(userId)}/status`,
    { method: "PATCH", body: payload },
  );
}
