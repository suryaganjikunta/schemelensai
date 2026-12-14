export type Health = { api: "up" | "down"; database: "up" | "down" };

type State = Health["api"];

const isState = (value: unknown): value is State => value === "up" || value === "down";

const down = (): Health => ({ api: "down", database: "down" });

// Accepts only {"data": {"api": "up"|"down", "database": "up"|"down"}}.
function parseHealth(body: unknown): Health | null {
  if (typeof body !== "object" || body === null) return null;
  const data: unknown = (body as { data?: unknown }).data;
  if (typeof data !== "object" || data === null) return null;
  const { api, database } = data as Record<string, unknown>;
  return isState(api) && isState(database) ? { api, database } : null;
}

export async function getHealth(): Promise<Health> {
  const base = process.env.API_URL ?? "http://localhost:8000";

  let res: Response;
  try {
    res = await fetch(`${base}/api/v1/health`, { cache: "no-store", signal: AbortSignal.timeout(5000) });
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
