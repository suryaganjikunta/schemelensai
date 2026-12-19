import { NextRequest } from "next/server";

import { proxyAuthenticatedJson } from "@/lib/authCookie";

export async function PATCH(
  request: NextRequest,
  context: { params: Promise<{ reportId: string }> },
) {
  const { reportId } = await context.params;
  const rawBody = await request.text();
  return proxyAuthenticatedJson(
    request,
    `/api/v1/admin/fraud-reports/${encodeURIComponent(reportId)}`,
    { method: "PATCH", body: rawBody },
  );
}
