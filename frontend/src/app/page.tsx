import { getHealth } from "@/services/api";

export const dynamic = "force-dynamic";

export default async function Home() {
  const health = await getHealth();
  const services = [["API", health.api], ["Database", health.database]] as const;
  return (
    <main className="mx-auto max-w-2xl px-6 py-16">
      <p className="font-semibold">SchemeProof AI</p>
      <h1 className="mt-8 text-4xl font-bold">Government benefits should reach everyone.</h1>
      <p className="mt-4 text-lg">Scheme discovery and eligibility checks are being built.</p>
      <h2 className="mt-12 text-xl font-semibold">System status</h2>
      <ul className="mt-3 divide-y rounded-lg border bg-white">
        {services.map(([name, state]) => (
          <li key={name} className="flex justify-between p-4">
            <span>{name}</span>
            <span className={state === "up" ? "text-green-700" : "text-red-700"}>
              {state === "up" ? "Running" : "Unavailable"}
            </span>
          </li>
        ))}
      </ul>
    </main>
  );
}
