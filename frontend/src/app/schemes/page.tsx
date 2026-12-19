import Link from "next/link";

import { PersonalizedDiscovery } from "@/components/schemes/PersonalizedDiscovery";
import { SchemeCatalogInteractive } from "@/components/schemes/SchemeCatalogInteractive";
import { SchemeFilters } from "@/components/schemes/SchemeFilters";
import { StateBanner } from "@/components/ui/StateBanner";
import { parseLanguage, UI_COPY, withLang } from "@/lib/i18n";
import { getCategories, getSchemes } from "@/services/api";
import type { GovernmentLevel, VerificationStatus } from "@/types/api";

export const dynamic = "force-dynamic";

const PAGE_SIZE = 10;

function firstParam(val: string | string[] | undefined): string {
  return (Array.isArray(val) ? val[0] : val) ?? "";
}

function parseGovernmentLevel(raw: string): GovernmentLevel | undefined {
  return raw === "CENTRAL" || raw === "STATE" ? raw : undefined;
}

function parseVerificationStatus(raw: string): VerificationStatus | undefined {
  return raw === "VERIFIED" ||
    raw === "PARTIALLY_VERIFIED" ||
    raw === "UNVERIFIED" ||
    raw === "OUTDATED"
    ? raw
    : undefined;
}

export default async function SchemesPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const lang = parseLanguage(params.lang);
  const copy = UI_COPY[lang];

  const search = firstParam(params.search).trim();
  const category = firstParam(params.category).trim();
  const governmentLevelRaw = firstParam(params.government_level).trim();
  const stateCode = firstParam(params.state_code).trim();
  const verificationRaw = firstParam(params.verification_status).trim();
  const pageNum = Math.max(1, Number.parseInt(firstParam(params.page) || "1", 10) || 1);

  const governmentLevel = parseGovernmentLevel(governmentLevelRaw);
  const verificationStatus = parseVerificationStatus(verificationRaw);
  const offset = (pageNum - 1) * PAGE_SIZE;

  const [categoriesResult, schemesResult] = await Promise.all([
    getCategories(),
    getSchemes({
      search: search || undefined,
      category: category || undefined,
      government_level: governmentLevel,
      state_code: stateCode || undefined,
      verification_status: verificationStatus,
      limit: PAGE_SIZE,
      offset,
    }),
  ]);

  const categories = categoriesResult.ok ? categoriesResult.data.items : [];
  const total = schemesResult.ok ? schemesResult.data.total : 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  function pageHref(targetPage: number): string {
    const qs = new URLSearchParams();
    if (search) qs.set("search", search);
    if (category) qs.set("category", category);
    if (governmentLevel) qs.set("government_level", governmentLevel);
    if (stateCode) qs.set("state_code", stateCode);
    if (verificationStatus) qs.set("verification_status", verificationStatus);
    if (lang !== "en") qs.set("lang", lang);
    if (targetPage > 1) qs.set("page", String(targetPage));
    const query = qs.toString();
    return query ? `/schemes?${query}` : "/schemes";
  }

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-10">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-3xl">
          <h1 className="text-3xl font-bold tracking-tight text-[#0f2744] sm:text-4xl">
            {copy.discoverTitle}
          </h1>
          <p className="mt-2 text-base leading-relaxed text-slate-600">{copy.discoverSubtitle}</p>
        </div>
        {schemesResult.ok ? (
          <span className="inline-flex items-center rounded-full border border-blue-200 bg-blue-50 px-3.5 py-1 text-xs font-semibold text-[#0f2744]">
            {total} {copy.schemesCountSummary}
          </span>
        ) : null}
      </div>

      {lang !== "en" ? (
        <div className="mt-5">
          <StateBanner tone="info" title={copy.langNoteTitle} description={copy.fallbackNotice} />
        </div>
      ) : null}

      <div className="mt-6 space-y-5">
        <PersonalizedDiscovery />
        <SchemeFilters
          categories={categories}
          lang={lang}
          initial={{
            search,
            category,
            government_level: governmentLevel ?? "",
            state_code: stateCode,
            verification_status: verificationStatus ?? "",
          }}
        />
      </div>

      <section aria-label="Scheme results" className="mt-8">
        {!schemesResult.ok ? (
          <StateBanner
            tone="warning"
            title={copy.statusUnavailable}
            description={schemesResult.message}
            action={
              <Link
                href={withLang("/schemes", lang)}
                className="inline-flex min-h-[36px] items-center rounded-md bg-[#0f2744] px-3.5 py-1.5 text-xs font-medium text-white hover:bg-[#16365d]"
              >
                {copy.resetBtn}
              </Link>
            }
          />
        ) : schemesResult.data.items.length === 0 ? (
          <StateBanner
            tone="info"
            title={copy.noSchemesTitle}
            description={copy.noSchemesBody}
            action={
              <Link
                href={withLang("/schemes", lang)}
                className="inline-flex min-h-[36px] items-center rounded-md border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                {copy.filterClearBtn}
              </Link>
            }
          />
        ) : (
          <>
            <div className="mb-5 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-600 shadow-xs">
              <p>
                <span className="font-semibold text-[#0f2744]">
                  {offset + 1}–{offset + schemesResult.data.items.length}
                </span>{" "}
                / <span className="font-semibold text-[#0f2744]">{total}</span>{" "}
                {copy.schemesCountSummary}
              </p>
              {totalPages > 1 ? (
                <p className="rounded-md bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">
                  {pageNum} / {totalPages}
                </p>
              ) : null}
            </div>

            <SchemeCatalogInteractive schemes={schemesResult.data.items} lang={lang} />

            {totalPages > 1 ? (
              <nav
                aria-label="Pagination"
                className="mt-8 flex items-center justify-between border-t border-slate-200 pt-5"
              >
                {pageNum > 1 ? (
                  <Link
                    href={pageHref(pageNum - 1)}
                    className="inline-flex min-h-[40px] items-center rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                  >
                    {copy.paginationPrev}
                  </Link>
                ) : (
                  <span className="inline-flex min-h-[40px] items-center rounded-md border border-slate-200 bg-slate-100 px-4 py-2 text-sm font-medium text-slate-400">
                    {copy.paginationPrev}
                  </span>
                )}

                {pageNum < totalPages ? (
                  <Link
                    href={pageHref(pageNum + 1)}
                    className="inline-flex min-h-[40px] items-center rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                  >
                    {copy.paginationNext}
                  </Link>
                ) : (
                  <span className="inline-flex min-h-[40px] items-center rounded-md border border-slate-200 bg-slate-100 px-4 py-2 text-sm font-medium text-slate-400">
                    {copy.paginationNext}
                  </span>
                )}
              </nav>
            ) : null}
          </>
        )}
      </section>
    </div>
  );
}
