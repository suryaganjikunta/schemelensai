import { ReviewStatusBadge } from "@/components/ui/Badges";
import { pickLocalized, UI_COPY } from "@/lib/i18n";
import type { Language, RequiredDocument } from "@/types/api";

export function DocumentsList({
  documents,
  lang,
}: {
  documents: RequiredDocument[];
  lang: Language;
}) {
  const copy = UI_COPY[lang];
  return (
    <section
      aria-labelledby="documents-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
    >
      <h2 id="documents-heading" className="text-base font-semibold text-[#0f2744]">
        {copy.requiredDocumentsTitle} ({documents.length})
      </h2>
      {documents.length === 0 ? (
        <p className="mt-3 text-sm text-slate-500">—</p>
      ) : (
        <ul className="mt-3 divide-y divide-slate-100">
          {documents.map((doc) => {
            const name = pickLocalized(doc.name, lang);
            const desc = pickLocalized(doc.description, lang);
            return (
              <li key={doc.document_key} className="py-3 first:pt-1 last:pb-0">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <p className="text-sm font-medium text-slate-900">{name.text}</p>
                  <ReviewStatusBadge status={doc.review_status} lang={lang} />
                </div>
                {desc.text ? <p className="mt-1 text-xs text-slate-600">{desc.text}</p> : null}
                <p className="mt-1 text-xs text-slate-500">
                  {doc.is_mandatory ? copy.mandatoryLabel : copy.optionalLabel} · {doc.source_key}
                </p>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
