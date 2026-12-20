import { NextRequest } from "next/server";

import { proxyAuthenticatedJson } from "@/lib/authCookie";

export async function DELETE(
  request: NextRequest,
  context: { params: Promise<{ slug: string }> },
) {
  const { slug } = await context.params;
  return proxyAuthenticatedJson(
    request,
    `/api/v1/citizen/bookmarks/${encodeURIComponent(slug)}`,
    { method: "DELETE" },
  );
}
