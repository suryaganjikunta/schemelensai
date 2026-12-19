import Link from "next/link";

import { SchemeCard } from "@/components/schemes/SchemeCard";
import {
  ArrowRightIcon,
  BuildingIcon,
  FileTextIcon,
  HelpCircleIcon,
  LayersIcon,
  MessageSquareIcon,
  ShieldCheckIcon,
  SparklesIcon,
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
      ? `${copy.statusRunningAi} (${assistantStatusResult.data.configured_provider})`
      : copy.statusRunningFallback
    : copy.statusUnavailable;

  const services = [
    [copy.statusApi, health.api],
    [copy.statusDatabase, health.database],
  ] as const;

  const verificationSteps = [
    {
      icon: FileTextIcon,
      title: copy.step1Title,
      body: copy.step1Body,
    },
    {
      icon: ShieldCheckIcon,
      title: copy.step2Title,
      body: copy.step2Body,
    },
    {
      icon: HelpCircleIcon,
      title: copy.step3Title,
      body: copy.step3Body,
    },
  ];

  const totalSchemesCount = schemesResult.ok ? schemesResult.data.total : 0;
  const totalCategoriesCount = categoriesResult.ok ? categoriesResult.data.items.length : 0;

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <section className="hero-gradient relative overflow-hidden rounded-2xl p-6 text-white shadow-lg sm:p-10 lg:p-12">
        <div className="grid gap-8 lg:grid-cols-12 lg:items-center">
          <div className="lg:col-span-8">
            <p className="inline-flex items-center gap-2 rounded-full border border-white/20 bg-white/10 px-3.5 py-1 text-xs font-semibold uppercase tracking-wider text-blue-100 backdrop-blur-xs">
              <ShieldCheckIcon className="h-3.5 w-3.5 text-emerald-300" />
              {copy.tagline}
            </p>

            <h1 className="mt-5 max-w-3xl text-3xl font-bold tracking-tight text-white sm:text-4xl lg:text-[2.75rem] lg:leading-[1.12]">
              {copy.heroTitle}
            </h1>

            <p className="mt-4 max-w-2xl text-base leading-relaxed text-slate-200 sm:text-lg">
              {copy.heroSubtitle}
            </p>

            <div className="mt-8 flex flex-wrap items-center gap-3">
              <Link
                href={withLang("/schemes", lang)}
                className="inline-flex min-h-[44px] items-center gap-2 rounded-lg bg-[#2563eb] px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition-all duration-150 hover:bg-blue-500"
              >
                {copy.exploreSchemes}
                <ArrowRightIcon className="h-4 w-4" />
              </Link>
              <Link
                href={withLang("/verify", lang)}
                className="inline-flex min-h-[44px] items-center gap-2 rounded-lg border border-white/25 bg-white/10 px-4 py-2.5 text-sm font-semibold text-white backdrop-blur-xs transition-colors hover:bg-white/20"
              >
                <ShieldCheckIcon className="h-4 w-4 text-emerald-300" />
                {copy.verifyMessageBtn}
              </Link>
              <Link
                href={withLang("/assistant", lang)}
                className="inline-flex min-h-[44px] items-center gap-2 rounded-lg border border-white/20 bg-white px-4 py-2.5 text-sm font-semibold text-[#0f2744] shadow-xs transition-colors hover:bg-slate-100"
              >
                <MessageSquareIcon className="h-4 w-4 text-[#1d4ed8]" />
                {copy.askAssistantBtn}
              </Link>
              <a
                href="#how-verification-works"
                className="inline-flex min-h-[44px] items-center rounded-lg px-3.5 py-2.5 text-sm font-medium text-blue-100 transition-colors hover:bg-white/10 hover:text-white"
              >
                {copy.howItWorksBtn}
              </a>
            </div>
          </div>

          <div className="lg:col-span-4">
            <div className="rounded-xl border border-white/15 bg-white/10 p-5 backdrop-blur-sm">
              <div className="flex items-center justify-between border-b border-white/15 pb-3">
                <span className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-blue-100">
                  <SparklesIcon className="h-4 w-4 text-emerald-300" />
                  {copy.systemStatus}
                </span>
                <span
                  className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                    health.api === "up"
                      ? "bg-emerald-400/20 text-emerald-200"
                      : "bg-rose-400/20 text-rose-200"
                  }`}
                >
                  <span
                    aria-hidden="true"
                    className={`h-1.5 w-1.5 rounded-full ${
                      health.api === "up" ? "bg-emerald-300" : "bg-rose-300"
                    }`}
                  />
                  {health.api === "up" ? copy.statusUp : copy.statusDown}
                </span>
              </div>

              <div className="mt-4 grid grid-cols-2 gap-3">
                <div className="rounded-lg bg-white/10 p-3">
                  <p className="text-[11px] font-medium text-blue-200">{copy.navSchemes}</p>
                  <p className="mt-1 text-2xl font-bold text-white">
                    {schemesResult.ok ? totalSchemesCount : "—"}
                  </p>
                </div>
                <div className="rounded-lg bg-white/10 p-3">
                  <p className="text-[11px] font-medium text-blue-200">{copy.categoriesTitle}</p>
                  <p className="mt-1 text-2xl font-bold text-white">
                    {categoriesResult.ok ? totalCategoriesCount : "—"}
                  </p>
                </div>
              </div>

              <div className="mt-3 rounded-lg bg-white/10 px-3 py-2.5 text-xs text-blue-100">
                <span className="font-semibold text-white">{copy.statusAssistant}:</span>{" "}
                {assistantState}
              </div>
            </div>
          </div>
        </div>
      </section>

      <section id="how-verification-works" className="mt-14">
        <h2 className="text-xl font-bold tracking-tight text-[#0f2744] sm:text-2xl">
          {copy.howItWorksTitle}
        </h2>
        <div className="mt-5 grid gap-5 md:grid-cols-3">
          {verificationSteps.map((step, idx) => {
            const Icon = step.icon;
            return (
              <div
                key={step.title}
                className="surface-card card-hover rounded-xl p-6"
              >
                <div className="flex items-center justify-between">
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-50 text-[#1d4ed8]">
                    <Icon className="h-5 w-5" />
                  </div>
                  <span className="rounded-full bg-slate-100 px-2.5 py-0.5 font-mono text-xs font-semibold text-slate-500">
                    0{idx + 1}
                  </span>
                </div>
                <h3 className="mt-4 text-base font-bold text-[#0f2744]">{step.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-600">{step.body}</p>
              </div>
            );
          })}
        </div>
      </section>

      <section className="mt-14">
        <div className="flex items-center justify-between gap-4">
          <h2 className="text-xl font-bold tracking-tight text-[#0f2744] sm:text-2xl">
            {copy.categoriesTitle}
          </h2>
          <Link
            href={withLang("/schemes", lang)}
            className="inline-flex items-center gap-1 text-sm font-semibold text-[#1d4ed8] transition-colors hover:text-blue-800"
          >
            {copy.viewAllSchemes}
            <ArrowRightIcon className="h-3.5 w-3.5" />
          </Link>
        </div>

        <div className="mt-5">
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
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {categoriesResult.data.items.map((cat) => {
                const name = pickLocalized(cat.name, lang);
                const desc = pickLocalized(cat.description, lang);
                return (
                  <Link
                    key={cat.slug}
                    href={withLang(`/schemes?category=${encodeURIComponent(cat.slug)}`, lang)}
                    className="surface-card card-hover group flex flex-col justify-between rounded-xl p-5 hover:border-blue-300"
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-100 text-[#0f2744] transition-colors group-hover:bg-blue-50 group-hover:text-[#1d4ed8]">
                          <LayersIcon className="h-4 w-4" />
                        </span>
                        <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-xs font-semibold text-slate-700">
                          {cat.scheme_count}{" "}
                          {cat.scheme_count === 1 ? copy.schemeCountOne : copy.schemeCountMany}
                        </span>
                      </div>
                      <h3 className="mt-3.5 text-base font-bold text-[#0f2744] transition-colors group-hover:text-[#1d4ed8]">
                        {name.text}
                      </h3>
                      {desc.text ? (
                        <p className="mt-1.5 line-clamp-2 text-xs leading-relaxed text-slate-600">
                          {desc.text}
                        </p>
                      ) : null}
                    </div>
                  </Link>
                );
              })}
            </div>
          )}
        </div>
      </section>

      <section className="mt-14">
        <div className="flex items-center justify-between gap-4">
          <h2 className="text-xl font-bold tracking-tight text-[#0f2744] sm:text-2xl">
            {copy.featuredSchemesTitle}
          </h2>
          <Link
            href={withLang("/schemes", lang)}
            className="inline-flex items-center gap-1 text-sm font-semibold text-[#1d4ed8] transition-colors hover:text-blue-800"
          >
            {copy.viewAllSchemes}
            <ArrowRightIcon className="h-3.5 w-3.5" />
          </Link>
        </div>

        <div className="mt-5">
          {!schemesResult.ok ? (
            <StateBanner
              tone="warning"
              title={copy.statusUnavailable}
              description={schemesResult.message}
            />
          ) : schemesResult.data.items.length === 0 ? (
            <StateBanner
              tone="info"
              title={copy.noSchemesTitle}
              description={copy.noSchemesBody}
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

      <section className="mt-14">
        <h2 className="text-xl font-bold tracking-tight text-[#0f2744]">{copy.systemStatus}</h2>
        <div className="mt-4 grid gap-4 sm:grid-cols-3">
          {services.map(([name, state]) => (
            <div
              key={name}
              className="surface-card flex items-center justify-between rounded-xl p-4 text-sm"
            >
              <span className="inline-flex items-center gap-2.5 font-semibold text-slate-800">
                <BuildingIcon className="h-4 w-4 text-slate-400" />
                {name}
              </span>
              <span
                className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                  state === "up"
                    ? "bg-emerald-50 text-emerald-700"
                    : "bg-rose-50 text-rose-700"
                }`}
              >
                <span
                  aria-hidden="true"
                  className={`h-2 w-2 rounded-full ${
                    state === "up" ? "bg-emerald-600" : "bg-rose-600"
                  }`}
                />
                {state === "up" ? copy.statusUp : copy.statusDown}
              </span>
            </div>
          ))}
          <div className="surface-card flex items-center justify-between gap-2 rounded-xl p-4 text-sm">
            <span className="inline-flex items-center gap-2.5 font-semibold text-slate-800">
              <SparklesIcon className="h-4 w-4 text-[#1d4ed8]" />
              {copy.statusAssistant}
            </span>
            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                assistantStatusResult.ok
                  ? "bg-emerald-50 text-emerald-700"
                  : "bg-rose-50 text-rose-700"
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
          </div>
        </div>
      </section>
    </div>
  );
}
