import Link from "next/link";
import { notFound } from "next/navigation";

import { SchemeAssistant } from "@/components/assistant/SchemeAssistant";
import { SchemeExplainer } from "@/components/assistant/SchemeExplainer";
import { EligibilityChecker } from "@/components/eligibility/EligibilityChecker";
import { DocumentsList } from "@/components/schemes/DocumentsList";
import { RulesList } from "@/components/schemes/RulesList";
import { SourcesPanel } from "@/components/schemes/SourcesPanel";
import { GovernmentLevelBadge, VerificationBadge } from "@/components/ui/Badges";
import { ExternalLinkIcon } from "@/components/ui/Icons";
import { StateBanner } from "@/components/ui/StateBanner";
import { parseLanguage, pickLocalized, UI_COPY, withLang } from "@/lib/i18n";
import { getSchemeDetail } from "@/services/api";

export const dynamic = "force-dynamic";

export default async function SchemeDetailPage({
  params,
  searchParams,
}: {
  params: Promise<{ slug: string }>;
  searchParams: Promise<{ lang?: string | string[] }>;
}) {
  const [{ slug }, query] = await Promise.all([params, searchParams]);
  const lang = parseLanguage(query.lang);
  const copy = UI_COPY[lang];

  const result = await getSchemeDetail(slug);
  if (!result.ok) {
    if (result.status === 404) {
      notFound();
    }
    return (
      <div className="mx-auto max-w-4xl px-4 py-12 sm:px-6">
        <StateBanner
          tone="warning"
          title={copy.statusUnavailable}
          description={result.message}
          action={
            <Link
              href={withLang("/schemes", lang)}
              className="inline-flex min-h-[36px] items-center rounded-md bg-[#0f2744] px-3.5 py-1.5 text-xs font-medium text-white"
            >
              {copy.backToSchemes}
            </Link>
          }
        />
      </div>
    );
  }

  const scheme = result.data;
  const title = pickLocalized(scheme.name, lang);
  const shortDesc = pickLocalized(scheme.short_description, lang);
  const benefit = pickLocalized(scheme.benefit_summary, lang);
  const applicationProcess = pickLocalized(scheme.application_process, lang);
  const applyHref = scheme.application_url || scheme.official_url;
  const department = pickLocalized(scheme.department, lang);
  const categoryName = pickLocalized(scheme.category.name, lang);

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-10">
      <nav aria-label="Breadcrumb" className="text-xs text-slate-500">
        <Link href={withLang("/", lang)} className="hover:text-[#0f2744]">
          {copy.navHome}
        </Link>{" "}
        /{" "}
        <Link href={withLang("/schemes", lang)} className="hover:text-[#0f2744]">
          {copy.navSchemes}
        </Link>{" "}
        / <span className="text-slate-800">{title.text}</span>
      </nav>

      {lang !== "en" ? (
        <div className="mt-4">
          <StateBanner tone="info" title={copy.langNoteTitle} description={copy.fallbackNotice} />
        </div>
      ) : null}

      <header className="surface-card mt-4 rounded-2xl border-t-4 border-t-[#0f2744] p-6 sm:p-7">
        <div className="flex flex-wrap items-center gap-2">
          <GovernmentLevelBadge
            level={scheme.government_level}
            stateCode={scheme.state_code}
            lang={lang}
          />
          <VerificationBadge status={scheme.verification_status} lang={lang} />
          <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-xs font-medium text-slate-700">
            {categoryName.text}
          </span>
        </div>

        <h1 className="mt-4 text-2xl font-bold tracking-tight text-[#0f2744] sm:text-3xl">
          {title.text}
        </h1>
        <p className="mt-2 text-sm font-medium text-slate-600">{department.text}</p>
        <p className="mt-3 max-w-3xl text-base leading-relaxed text-slate-700">{shortDesc.text}</p>

        <div className="mt-5 flex flex-wrap items-center justify-between gap-4 border-t border-slate-100 pt-4 text-xs text-slate-600">
          {scheme.last_verified_at ? (
            <span className="inline-flex items-center rounded-md bg-slate-100 px-2.5 py-1 font-medium text-slate-700">
              {copy.lastVerifiedLabel} {scheme.last_verified_at.slice(0, 10)}
            </span>
          ) : (
            <span />
          )}
          {scheme.official_url ? (
            <a
              href={scheme.official_url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border border-blue-200 bg-blue-50/70 px-3.5 py-1.5 font-semibold text-[#1d4ed8] transition-colors hover:bg-blue-100"
            >
              {copy.officialPortalLabel}
              <ExternalLinkIcon className="h-3.5 w-3.5" />
            </a>
          ) : null}
        </div>
      </header>

      {scheme.verification_status !== "VERIFIED" ? (
        <div className="mt-5">
          <StateBanner
            tone="warning"
            title={`${copy.filterVerificationLabel}: ${scheme.verification_status}`}
            description={copy.pendingRulesNote}
          />
        </div>
      ) : null}

      <div className="mt-8 grid gap-8 lg:grid-cols-12">
        <div className="space-y-8 lg:col-span-7">
          {benefit.text ? (
            <section
              aria-labelledby="benefit-heading"
              className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
            >
              <h2 id="benefit-heading" className="text-base font-semibold text-[#0f2744]">
                {copy.benefitSummaryTitle}
              </h2>
              <p className="mt-2 text-sm leading-relaxed text-slate-700">{benefit.text}</p>
            </section>
          ) : null}

          {applicationProcess.text ? (
            <section
              aria-labelledby="apply-heading"
              className="rounded-xl border border-blue-200/80 bg-blue-50/40 p-5 shadow-xs"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 id="apply-heading" className="text-base font-semibold text-[#0f2744]">
                  {copy.applicationProcessTitle}
                </h2>
                {applyHref ? (
                  <a
                    href={applyHref}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex min-h-[36px] items-center gap-1.5 rounded-md bg-[#1d4ed8] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-blue-800"
                  >
                    {copy.applyOfficialPortalBtn}
                    <ExternalLinkIcon className="h-3.5 w-3.5" />
                  </a>
                ) : null}
              </div>
              <p className="mt-2 text-sm leading-relaxed text-slate-700">{applicationProcess.text}</p>
            </section>
          ) : null}

          <SchemeExplainer
            schemeSlug={scheme.slug}
            schemeName={title.text}
            verificationStatus={scheme.verification_status}
            lang={lang}
          />

          <div id="eligibility-checker" className="scroll-mt-6">
            <EligibilityChecker
              schemeSlug={scheme.slug}
              rules={scheme.eligibility_rules}
              lang={lang}
            />
          </div>

          <SchemeAssistant
            lang={lang}
            fixedSchemeSlug={scheme.slug}
            fixedSchemeName={title.text}
          />
        </div>

        <aside className="space-y-6 lg:col-span-5">
          <DocumentsList documents={scheme.required_documents} lang={lang} />
          <RulesList rules={scheme.eligibility_rules} lang={lang} />
          <SourcesPanel sources={scheme.sources} lang={lang} />
        </aside>
      </div>
    </div>
  );
}
