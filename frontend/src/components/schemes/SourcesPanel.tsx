import { ExternalLinkIcon } from "@/components/ui/Icons";
import { UI_COPY } from "@/lib/i18n";
import type { Language, SourceReference } from "@/types/api";

export function SourcesPanel({
  sources,
  lang = "en",
}: {
  sources: SourceReference[];
  lang?: Language;
}) {
  const copy = UI_COPY[lang];
  return (
    <section
      aria-labelledby="sources-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
    >
      <h2 id="sources-heading" className="text-base font-semibold text-[#0f2744]">
        {copy.officialSourcesTitle} ({sources.length})
      </h2>
      {sources.length === 0 ? (
        <p className="mt-3 text-sm text-slate-500">—</p>
      ) : (
        <ul className="mt-3 divide-y divide-slate-100">
          {sources.map((src) => (
            <li key={src.source_key} className="py-3 first:pt-1 last:pb-0">
              <a
                href={src.url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-start gap-1.5 text-sm font-medium text-[#1d4ed8] hover:underline"
              >
                <span>{src.title}</span>
                <ExternalLinkIcon className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              </a>
              <p className="mt-1 text-xs text-slate-600">{src.authority}</p>
              <div className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-xs text-slate-500">
                <span>{src.document_type}</span>
                <span>{src.accessed_at}</span>
                {src.published_date ? <span>{src.published_date}</span> : null}
              </div>
              {src.notes ? <p className="mt-1.5 text-xs text-slate-600">{src.notes}</p> : null}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
