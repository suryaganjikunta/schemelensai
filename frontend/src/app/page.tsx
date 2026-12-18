import Link from "next/link";

import { SchemeCard } from "@/components/schemes/SchemeCard";
import {
  ArrowRightIcon,
  FileTextIcon,
  HelpCircleIcon,
  MessageSquareIcon,
  ShieldCheckIcon,
} from "@/components/ui/Icons";
import { StateBanner } from "@/components/ui/StateBanner";
import { parseLanguage, pickLocalized, UI_COPY, withLang } from "@/lib/i18n";
import { getAssistantStatus, getCategories, getHealth, getSchemes } from "@/services/api";

export const dynamic = "force-dynamic";

export default async function Home({
  searchParams,
}: {
  searchParams: Promise<{ lang?: string | string[] }>;
}) {
  const params = await searchParams;
  const lang = parseLanguage(params.lang);
  const copy = UI_COPY[lang];

  const [health, categoriesResult, schemesResult, assistantStatusResult] = await Promise.all([
    getHealth(),
    getCategories(),
    getSchemes({ limit: 4 }),
    getAssistantStatus(),
  ]);

  const assistantState = assistantStatusResult.ok
    ? assistantStatusResult.data.llm_enabled
      ? `Running (${assistantStatusResult.data.configured_provider} + fallback)`
      : "Running (Grounded Offline Fallback)"
    : "Unavailable";

  const services = [
    ["API", health.api],
    ["Database", health.database],
  ] as const;

  const verificationSteps = [
    {
      icon: FileTextIcon,
      title: "1. Official Government Sources",
      body: "Every scheme and criterion cites official .gov.in portals, guidelines, or Government Orders with recorded access dates.",
    },
    {
      icon: ShieldCheckIcon,
      title: "2. Deterministic Python Engine",
      body: "Eligibility is evaluated strictly by auditable Python logic. Rules marked NEEDS_REVIEW never produce definitive ELIGIBLE decisions.",
    },
    {
      icon: HelpCircleIcon,
      title: "3. Transparent Explanations",
      body: "See rule-by-rule pass/fail reasons, missing inputs, conflicts, and official source links—without assuming missing answers.",
    },
  ];

  return (
    <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6 sm:py-14">
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs sm:p-10">
        <p className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-semibold uppercase tracking-wide text-[#0f2744]">
          <ShieldCheckIcon className="h-3.5 w-3.5 text-emerald-700" />
          {copy.tagline}
        </p>

        <h1 className="mt-5 max-w-3xl text-3xl font-bold tracking-tight text-[#0f2744] sm:text-4xl">
          {copy.heroTitle}
        </h1>

        <p className="mt-4 max-w-2xl text-base leading-relaxed text-slate-600 sm:text-lg">
          {copy.heroSubtitle}
        </p>

        <div className="mt-7 flex flex-wrap items-center gap-3">
          <Link
            href={withLang("/schemes", lang)}
            className="inline-flex items-center gap-2 rounded-md bg-[#1d4ed8] px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-blue-800"
          >
            {copy.exploreSchemes}
            <ArrowRightIcon className="h-4 w-4" />
          </Link>
          <Link
            href={withLang("/assistant", lang)}
            className="inline-flex items-center gap-2 rounded-md border border-[#0f2744] bg-white px-4 py-2.5 text-sm font-semibold text-[#0f2744] transition-colors hover:bg-slate-50"
          >
            <MessageSquareIcon className="h-4 w-4 text-[#1d4ed8]" />
            {copy.askAssistantBtn}
          </Link>
          <a
            href="#how-verification-works"
            className="inline-flex items-center rounded-md border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50"
          >
            {copy.howItWorksBtn}
          </a>
        </div>
      </section>

      <section id="how-verification-works" className="mt-12">
        <h2 className="text-xl font-semibold text-[#0f2744]">How verification works</h2>
        <div className="mt-4 grid gap-4 md:grid-cols-3">
          {verificationSteps.map((step) => {
            const Icon = step.icon;
            return (
              <div
                key={step.title}
                className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
              >
                <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-100 text-[#0f2744]">
                  <Icon className="h-5 w-5" />
                </div>
                <h3 className="mt-3.5 text-base font-semibold text-[#0f2744]">{step.title}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-slate-600">{step.body}</p>
              </div>
            );
          })}
        </div>
      </section>

      <section className="mt-12">
        <div className="flex items-center justify-between gap-4">
          <h2 className="text-xl font-semibold text-[#0f2744]">{copy.categoriesTitle}</h2>
          <Link
            href={withLang("/schemes", lang)}
            className="text-sm font-medium text-[#1d4ed8] hover:underline"
          >
            {copy.viewAllSchemes}
          </Link>
        </div>

        <div className="mt-4">
          {!categoriesResult.ok ? (
            <StateBanner
              tone="warning"
              title="Categories unavailable"
              description={categoriesResult.message}
            />
          ) : categoriesResult.data.items.length === 0 ? (
            <StateBanner
              tone="info"
              title="No categories seeded yet"
              description="Run database migrations and seed data to display registered scheme categories."
            />
          ) : (
            <div className="grid gap-4 sm:grid-cols-2">
              {categoriesResult.data.items.map((cat) => {
                const name = pickLocalized(cat.name, lang);
                const desc = pickLocalized(cat.description, lang);
                return (
                  <Link
                    key={cat.slug}
                    href={withLang(`/schemes?category=${encodeURIComponent(cat.slug)}`, lang)}
                    className="group rounded-xl border border-slate-200 bg-white p-5 shadow-xs transition-colors hover:border-blue-300"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <h3 className="text-base font-semibold text-[#0f2744] group-hover:text-[#1d4ed8]">
                        {name.text}
                      </h3>
                      <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                        {cat.scheme_count} scheme{cat.scheme_count === 1 ? "" : "s"}
                      </span>
                    </div>
                    {desc.text ? (
                      <p className="mt-2 text-sm text-slate-600">{desc.text}</p>
                    ) : null}
                  </Link>
                );
              })}
            </div>
          )}
        </div>
      </section>

      <section className="mt-12">
        <div className="flex items-center justify-between gap-4">
          <h2 className="text-xl font-semibold text-[#0f2744]">{copy.featuredSchemesTitle}</h2>
          <Link
            href={withLang("/schemes", lang)}
            className="text-sm font-medium text-[#1d4ed8] hover:underline"
          >
            {copy.viewAllSchemes}
          </Link>
        </div>

        <div className="mt-4">
          {!schemesResult.ok ? (
            <StateBanner
              tone="warning"
              title="Schemes unavailable"
              description={
                schemesResult.status === 503
                  ? "The scheme database is currently unavailable (HTTP 503). Verify DATABASE_URL and database connectivity."
                  : schemesResult.message
              }
            />
          ) : schemesResult.data.items.length === 0 ? (
            <StateBanner
              tone="info"
              title="No schemes registered"
              description="No active government schemes were returned by the API."
            />
          ) : (
            <div className="grid gap-5 md:grid-cols-2">
              {schemesResult.data.items.map((scheme) => (
                <SchemeCard key={scheme.slug} scheme={scheme} lang={lang} />
              ))}
            </div>
          )}
        </div>
      </section>

      <section className="mt-12">
        <h2 className="text-xl font-semibold text-[#0f2744]">{copy.systemStatus}</h2>
        <ul className="mt-3 divide-y divide-slate-200 rounded-xl border border-slate-200 bg-white shadow-xs">
          {services.map(([name, state]) => (
            <li key={name} className="flex items-center justify-between p-4 text-sm">
              <span className="font-medium text-slate-800">{name}</span>
              <span
                className={`inline-flex items-center gap-1.5 font-semibold ${
                  state === "up" ? "text-emerald-700" : "text-rose-700"
                }`}
              >
                <span
                  aria-hidden="true"
                  className={`h-2 w-2 rounded-full ${
                    state === "up" ? "bg-emerald-600" : "bg-rose-600"
                  }`}
                />
                {state === "up" ? "Running" : "Unavailable"}
              </span>
            </li>
          ))}
          <li className="flex items-center justify-between p-4 text-sm">
            <span className="font-medium text-slate-800">AI Assistant</span>
            <span
              className={`inline-flex items-center gap-1.5 font-semibold ${
                assistantStatusResult.ok ? "text-emerald-700" : "text-rose-700"
              }`}
            >
              <span
                aria-hidden="true"
                className={`h-2 w-2 rounded-full ${
                  assistantStatusResult.ok ? "bg-emerald-600" : "bg-rose-600"
                }`}
              />
              {assistantState}
            </span>
          </li>
        </ul>
      </section>
    </div>
  );
}
