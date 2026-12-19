import Link from "next/link";

import { GovernmentLevelBadge, VerificationBadge } from "@/components/ui/Badges";
import { ArrowRightIcon, FileTextIcon, LayersIcon, ShieldCheckIcon } from "@/components/ui/Icons";
import { pickLocalized, UI_COPY, withLang } from "@/lib/i18n";
import type { Language, SchemeSummary } from "@/types/api";

export function SchemeCard({ scheme, lang }: { scheme: SchemeSummary; lang: Language }) {
  const title = pickLocalized(scheme.name, lang);
  const desc = pickLocalized(scheme.short_description, lang);
  const cat = pickLocalized(scheme.category.name, lang);
  const copy = UI_COPY[lang];

  const accentBar =
    scheme.verification_status === "VERIFIED"
      ? "border-t-emerald-500"
      : scheme.verification_status === "PARTIALLY_VERIFIED"
        ? "border-t-amber-400"
        : "border-t-slate-300";

  return (
    <article
      className={`surface-card card-hover group flex flex-col justify-between rounded-xl border-t-[3px] p-5 sm:p-6 ${accentBar}`}
    >
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <GovernmentLevelBadge
            level={scheme.government_level}
            stateCode={scheme.state_code}
            lang={lang}
          />
          <VerificationBadge status={scheme.verification_status} lang={lang} />
        </div>

        <h3 className="mt-4 text-lg font-bold leading-snug text-[#0f2744]">
          <Link
            href={withLang(`/schemes/${scheme.slug}`, lang)}
            className="transition-colors group-hover:text-[#1d4ed8]"
          >
            {title.text}
          </Link>
        </h3>

        <p className="mt-1.5 inline-flex items-center gap-1.5 text-xs font-medium text-slate-500">
          <LayersIcon className="h-3.5 w-3.5 text-slate-400" />
          {cat.text}
        </p>
        <p className="mt-3 text-sm leading-relaxed text-slate-600">{desc.text}</p>
      </div>

      <div className="mt-5 border-t border-slate-100 pt-4">
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-50/80 px-3 py-2 text-xs text-slate-600">
          <span className="inline-flex items-center gap-1.5 font-medium">
            <ShieldCheckIcon className="h-3.5 w-3.5 text-emerald-700" />
            {scheme.verified_rules_count} {copy.verifiedRulesWord}
            {scheme.unverified_rules_count > 0
              ? ` · ${scheme.unverified_rules_count} ${copy.needsReviewWord}`
              : ""}
          </span>
          <span className="inline-flex items-center gap-1 font-medium text-slate-600">
            <FileTextIcon className="h-3.5 w-3.5 text-slate-400" />
            {scheme.sources_count} {copy.sourcesWord}
          </span>
        </div>

        <Link
          href={withLang(`/schemes/${scheme.slug}`, lang)}
          className="mt-4 inline-flex min-h-[38px] items-center gap-1.5 text-sm font-semibold text-[#1d4ed8] transition-colors hover:text-blue-800"
        >
          {copy.checkEligibility}
          <ArrowRightIcon className="h-4 w-4 transition-transform duration-150 group-hover:translate-x-0.5" />
        </Link>
      </div>
    </article>
  );
}
