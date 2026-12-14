import Link from "next/link";

import { SchemeCard } from "@/components/schemes/SchemeCard";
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
    if (lang === "te") qs.set("lang", "te");
    if (targetPage > 1) qs.set("page", String(targetPage));
    const query = qs.toString();
    return query ? `/schemes?${query}` : "/schemes";
  }

  return (
    <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6">
      <div className="max-w-3xl">
        <h1 className="text-3xl font-bold tracking-tight text-[#0f2744]">{copy.discoverTitle}</h1>
        <p className="mt-2 text-base text-slate-600">{copy.discoverSubtitle}</p>
      </div>

      {lang === "te" ? (
        <div className="mt-5">
          <StateBanner tone="info" title="భాషా గమనిక" description={copy.fallbackNotice} />
        </div>
      ) : null}

      <div className="mt-6">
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
            title="Scheme registry currently unavailable"
            description={
              schemesResult.status === 503
                ? "The scheme database is currently unavailable (HTTP 503). Verify PostgreSQL/DATABASE_URL and try again."
                : schemesResult.message
            }
            action={
              <Link
                href={withLang("/schemes", lang)}
                className="inline-block rounded-md bg-[#0f2744] px-3.5 py-1.5 text-xs font-medium text-white hover:bg-[#16365d]"
              >
                Retry
              </Link>
            }
          />
        ) : schemesResult.data.items.length === 0 ? (
          <StateBanner
            tone="info"
            title="No matching schemes found"
            description="No government schemes matched your current search or filter criteria. Clear filters to view all registered schemes."
            action={
              <Link
                href={withLang("/schemes", lang)}
                className="inline-block rounded-md border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Show all schemes
              </Link>
            }
          />
        ) : (
          <>
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2 text-sm text-slate-600">
              <p>
                Showing{" "}
                <span className="font-semibold text-slate-900">
                  {offset + 1}–{offset + schemesResult.data.items.length}
                </span>{" "}
                of <span className="font-semibold text-slate-900">{total}</span> registered scheme
                {total === 1 ? "" : "s"}
              </p>
              {totalPages > 1 ? (
                <p>
                  Page {pageNum} of {totalPages}
                </p>
              ) : null}
            </div>

            <div className="grid gap-5 md:grid-cols-2">
              {schemesResult.data.items.map((scheme) => (
                <SchemeCard key={scheme.slug} scheme={scheme} lang={lang} />
              ))}
            </div>

            {totalPages > 1 ? (
              <nav
                aria-label="Pagination"
                className="mt-8 flex items-center justify-between border-t border-slate-200 pt-5"
              >
                {pageNum > 1 ? (
                  <Link
                    href={pageHref(pageNum - 1)}
                    className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                  >
                    Previous
                  </Link>
                ) : (
                  <span className="rounded-md border border-slate-200 bg-slate-100 px-4 py-2 text-sm font-medium text-slate-400">
                    Previous
                  </span>
                )}

                {pageNum < totalPages ? (
                  <Link
                    href={pageHref(pageNum + 1)}
                    className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                  >
                    Next
                  </Link>
                ) : (
                  <span className="rounded-md border border-slate-200 bg-slate-100 px-4 py-2 text-sm font-medium text-slate-400">
                    Next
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
