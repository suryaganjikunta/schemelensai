import { NextRequest } from "next/server";

import { proxyAuthenticatedJson } from "@/lib/authCookie";

export async function DELETE(request: NextRequest) {
  return proxyAuthenticatedJson(request, "/api/v1/citizen/data", { method: "DELETE" });
}
