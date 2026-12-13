export type Health = { api: "up" | "down"; database: "up" | "down" };

export async function getHealth(): Promise<Health> {
  const base = process.env.API_URL ?? "http://localhost:8000";
  try {
    const res = await fetch(`${base}/api/v1/health`, { cache: "no-store", signal: AbortSignal.timeout(5000) });
    return (await res.json()).data as Health;
  } catch {
    return { api: "down", database: "down" };
  }
}
