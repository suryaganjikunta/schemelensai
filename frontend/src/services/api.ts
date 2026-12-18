import type {
  ApiEnvelope,
  ApiResult,
  AssistantStatus,
  CategoryList,
  GovernmentLevel,
  SchemeDetail,
  SchemeList,
  VerificationStatus,
} from "@/types/api";

export type Health = { api: "up" | "down"; database: "up" | "down" };

type State = Health["api"];

const isState = (value: unknown): value is State => value === "up" || value === "down";

const down = (): Health => ({ api: "down", database: "down" });

export function getApiBaseUrl(): string {
  return process.env.API_URL ?? "http://localhost:8000";
}

// Accepts only {"data": {"api": "up"|"down", "database": "up"|"down"}}.
function parseHealth(body: unknown): Health | null {
  if (typeof body !== "object" || body === null) return null;
  const data: unknown = (body as { data?: unknown }).data;
  if (typeof data !== "object" || data === null) return null;
  const { api, database } = data as Record<string, unknown>;
  return isState(api) && isState(database) ? { api, database } : null;
}

export async function getHealth(): Promise<Health> {
  const base = getApiBaseUrl();

  let res: Response;
  try {
    res = await fetch(`${base}/api/v1/health`, {
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    });
  } catch (err) {
    const reason = err instanceof Error && err.name === "TimeoutError" ? "timed out" : "unreachable";
    console.error(`Health check failed: API ${reason}`);
    return down();
  }

  // 503 is expected when the database is down; the body still describes each service.
  if (!res.ok && res.status !== 503) {
    console.error(`Health check failed: unexpected status ${res.status}`);
    return down();
  }

  let body: unknown;
  try {
    body = await res.json();
  } catch {
    console.error("Health check failed: response was not valid JSON");
    return down();
  }

  const health = parseHealth(body);
  if (!health) {
    console.error("Health check failed: unexpected response shape");
    return down();
  }
  return health;
}

async function fetchEnvelope<T>(path: string): Promise<ApiResult<T>> {
  const base = getApiBaseUrl();

  let res: Response;
  try {
    res = await fetch(`${base}${path}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    });
  } catch (err) {
    const timedOut = err instanceof Error && err.name === "TimeoutError";
    return {
      ok: false,
      status: 503,
      code: timedOut ? "timeout" : "backend_unavailable",
      message: timedOut
        ? "The scheme service took too long to respond."
        : "Unable to reach the scheme verification API.",
    };
  }

  let body: unknown;
  try {
    body = await res.json();
  } catch {
    return {
      ok: false,
      status: res.status || 502,
      code: "invalid_response",
      message: "The API returned an unreadable response.",
    };
  }

  if (typeof body !== "object" || body === null) {
    return {
      ok: false,
      status: res.status || 502,
      code: "invalid_response",
      message: "Unexpected response format from the API.",
    };
  }

  const envelope = body as Partial<ApiEnvelope<T>>;
  if (res.ok && envelope.success === true && "data" in envelope && envelope.data !== undefined) {
    return { ok: true, data: envelope.data };
  }

  if (envelope.success === false && envelope.error) {
    return {
      ok: false,
      status: res.status,
      code: envelope.error.code,
      message: envelope.error.message,
      details: envelope.error.details ?? null,
    };
  }

  return {
    ok: false,
    status: res.status || 502,
    code: "unexpected_error",
    message: "The API could not complete this request.",
  };
}

export async function getCategories(): Promise<ApiResult<CategoryList>> {
  return fetchEnvelope<CategoryList>("/api/v1/categories");
}

export type SchemeQueryParams = {
  category?: string;
  government_level?: GovernmentLevel;
  state_code?: string;
  verification_status?: VerificationStatus;
  active_only?: boolean;
  search?: string;
  limit?: number;
  offset?: number;
};

export async function getSchemes(params: SchemeQueryParams = {}): Promise<ApiResult<SchemeList>> {
  const qs = new URLSearchParams();
  if (params.category) qs.set("category", params.category);
  if (params.government_level) qs.set("government_level", params.government_level);
  if (params.state_code) qs.set("state_code", params.state_code);
  if (params.verification_status) qs.set("verification_status", params.verification_status);
  if (params.active_only !== undefined) qs.set("active_only", String(params.active_only));
  if (params.search) qs.set("search", params.search);
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));

  const query = qs.toString();
  return fetchEnvelope<SchemeList>(`/api/v1/schemes${query ? `?${query}` : ""}`);
}

export async function getSchemeDetail(slug: string): Promise<ApiResult<SchemeDetail>> {
  return fetchEnvelope<SchemeDetail>(`/api/v1/schemes/${encodeURIComponent(slug)}`);
}

export async function getAssistantStatus(): Promise<ApiResult<AssistantStatus>> {
  return fetchEnvelope<AssistantStatus>("/api/v1/assistant/status");
}
