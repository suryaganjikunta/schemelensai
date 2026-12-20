import { NextRequest } from "next/server";

import { proxyAuthenticatedJson } from "@/lib/authCookie";

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ id: string }> },
) {
  const { id } = await context.params;
  return proxyAuthenticatedJson(
    request,
    `/api/v1/admin/users/${encodeURIComponent(id)}/activity`,
    { method: "GET" },
  );
}
