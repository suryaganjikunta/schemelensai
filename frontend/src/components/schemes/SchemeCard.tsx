import Link from "next/link";

import { GovernmentLevelBadge, VerificationBadge } from "@/components/ui/Badges";
import { ArrowRightIcon, FileTextIcon, ShieldCheckIcon } from "@/components/ui/Icons";
import { pickLocalized, UI_COPY, withLang } from "@/lib/i18n";
import type { Language, SchemeSummary } from "@/types/api";

export function SchemeCard({ scheme, lang }: { scheme: SchemeSummary; lang: Language }) {
  const title = pickLocalized(scheme.name, lang);
  const desc = pickLocalized(scheme.short_description, lang);
  const cat = pickLocalized(scheme.category.name, lang);

  return (
    <article className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 shadow-xs transition-colors duration-150 hover:border-slate-300">
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <GovernmentLevelBadge level={scheme.government_level} stateCode={scheme.state_code} />
          <VerificationBadge status={scheme.verification_status} />
        </div>

        <h3 className="mt-3.5 text-lg font-semibold leading-snug text-[#0f2744]">
          <Link href={withLang(`/schemes/${scheme.slug}`, lang)} className="hover:underline">
            {title.text}
          </Link>
        </h3>

        <p className="mt-1 text-xs font-medium text-slate-500">{cat.text}</p>
        <p className="mt-2.5 text-sm leading-relaxed text-slate-600">{desc.text}</p>
      </div>

      <div className="mt-5 border-t border-slate-100 pt-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
          <span className="inline-flex items-center gap-1.5">
            <ShieldCheckIcon className="h-3.5 w-3.5 text-emerald-700" />
            {scheme.verified_rules_count} verified rule
            {scheme.verified_rules_count === 1 ? "" : "s"}
            {scheme.unverified_rules_count > 0
              ? ` · ${scheme.unverified_rules_count} needs review`
              : ""}
          </span>
          <span className="inline-flex items-center gap-1">
            <FileTextIcon className="h-3.5 w-3.5 text-slate-400" />
            {scheme.sources_count} source{scheme.sources_count === 1 ? "" : "s"}
          </span>
        </div>

        <Link
          href={withLang(`/schemes/${scheme.slug}`, lang)}
          className="mt-3.5 inline-flex items-center gap-1.5 text-sm font-semibold text-[#1d4ed8] hover:text-blue-800"
        >
          {UI_COPY[lang].checkEligibility}
          <ArrowRightIcon className="h-4 w-4" />
        </Link>
      </div>
    </article>
  );
}
