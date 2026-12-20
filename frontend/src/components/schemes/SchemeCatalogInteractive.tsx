"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { SchemeCard } from "@/components/schemes/SchemeCard";
import { pickLocalized, UI_COPY, withLang } from "@/lib/i18n";
import type { ApiEnvelope, CitizenBookmarkList, Language, SchemeSummary } from "@/types/api";

const BOOKMARKS_KEY = "schemeproof_bookmarked_schemes_v1";

export function SchemeCatalogInteractive({
  schemes,
  lang,
}: {
  schemes: SchemeSummary[];
  lang: Language;
}) {
  const copy = UI_COPY[lang];
  const [bookmarks, setBookmarks] = useState<string[]>([]);
  const [serverSynced, setServerSynced] = useState(false);
  const [savedOnly, setSavedOnly] = useState(false);
  const [compareSlugs, setCompareSlugs] = useState<string[]>([]);

  useEffect(() => {
    let active = true;
    const loadBookmarks = async () => {
      try {
        const res = await fetch("/api/citizen/bookmarks", { cache: "no-store" });
        if (res.ok && active) {
          const body = (await res.json()) as Partial<ApiEnvelope<CitizenBookmarkList>>;
          if (body.success === true && body.data) {
            setServerSynced(true);
            setBookmarks(body.data.items.map((item) => item.scheme_slug));
            return;
          }
        }
      } catch {
        // Fallback to localStorage for guest users or offline mode.
      }
      if (!active) return;
      try {
        const raw = window.localStorage.getItem(BOOKMARKS_KEY);
        if (raw) {
          const parsed = JSON.parse(raw);
          if (Array.isArray(parsed)) {
            setBookmarks(parsed.filter((item): item is string => typeof item === "string"));
          }
        }
      } catch {
        // Ignore storage failures cleanly.
      }
    };
    void loadBookmarks();
    return () => {
      active = false;
    };
  }, []);

  function toggleBookmark(slug: string) {
    const isRemoving = bookmarks.includes(slug);
    setBookmarks((prev) => {
      const next = isRemoving ? prev.filter((s) => s !== slug) : [...prev, slug];
      if (!serverSynced) {
        try {
          window.localStorage.setItem(BOOKMARKS_KEY, JSON.stringify(next));
        } catch {
          // Ignore storage failures.
        }
      }
      return next;
    });

    if (serverSynced) {
      if (isRemoving) {
        void fetch(`/api/citizen/bookmarks/${encodeURIComponent(slug)}`, {
          method: "DELETE",
          cache: "no-store",
        });
      } else {
        void fetch("/api/citizen/bookmarks", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          cache: "no-store",
          body: JSON.stringify({ scheme_slug: slug }),
        });
      }
    }
  }

  function toggleCompare(slug: string) {
    setCompareSlugs((prev) => {
      if (prev.includes(slug)) return prev.filter((s) => s !== slug);
      if (prev.length >= 3) return [...prev.slice(1), slug];
      return [...prev, slug];
    });
  }

  const displayed = savedOnly ? schemes.filter((s) => bookmarks.includes(s.slug)) : schemes;
  const comparedSchemes = schemes.filter((s) => compareSlugs.includes(s.slug));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs">
        <label className="inline-flex min-h-[34px] cursor-pointer items-center gap-2 font-medium text-slate-700">
          <input
            type="checkbox"
            checked={savedOnly}
            onChange={(e) => setSavedOnly(e.target.checked)}
            className="h-4 w-4 rounded border-slate-300"
          />
          {copy.recSavedOnlyLabel} ({bookmarks.length})
        </label>
        {compareSlugs.length > 0 ? (
          <button
            type="button"
            onClick={() => setCompareSlugs([])}
            className="font-semibold text-[#1d4ed8] hover:underline"
          >
            {copy.recClearCompareBtn} ({compareSlugs.length}/3)
          </button>
        ) : (
          <span className="text-slate-500">Select up to 3 schemes to compare</span>
        )}
      </div>

      {comparedSchemes.length >= 2 ? (
        <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
          <h3 className="text-sm font-bold text-[#0f2744]">{copy.recCompareTitle}</h3>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full min-w-[420px] border-collapse text-left text-xs">
              <thead className="bg-slate-50 text-slate-600">
                <tr>
                  <th className="px-3 py-2 font-semibold">Attribute</th>
                  {comparedSchemes.map((s) => (
                    <th key={s.slug} className="px-3 py-2 font-bold text-[#0f2744]">
                      <Link href={withLang(`/schemes/${s.slug}`, lang)} className="hover:underline">
                        {pickLocalized(s.name, lang).text}
                      </Link>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                <tr>
                  <td className="px-3 py-2 font-semibold text-slate-700">Level</td>
                  {comparedSchemes.map((s) => (
                    <td key={s.slug} className="px-3 py-2 text-slate-700">
                      {s.government_level}
                      {s.state_code ? ` (${s.state_code})` : ""}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="px-3 py-2 font-semibold text-slate-700">Status</td>
                  {comparedSchemes.map((s) => (
                    <td key={s.slug} className="px-3 py-2 font-medium text-slate-800">
                      {s.verification_status}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="px-3 py-2 font-semibold text-slate-700">Summary</td>
                  {comparedSchemes.map((s) => (
                    <td key={s.slug} className="px-3 py-2 text-slate-700">
                      {pickLocalized(s.short_description, lang).text}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="px-3 py-2 font-semibold text-slate-700">Verified / Review Rules</td>
                  {comparedSchemes.map((s) => (
                    <td key={s.slug} className="px-3 py-2 text-slate-700">
                      {s.verified_rules_count} / {s.unverified_rules_count}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="px-3 py-2 font-semibold text-slate-700">Official Sources</td>
                  {comparedSchemes.map((s) => (
                    <td key={s.slug} className="px-3 py-2 text-slate-700">
                      {s.sources_count}
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      <div className="grid gap-5 md:grid-cols-2">
        {displayed.map((scheme) => {
          const isSaved = bookmarks.includes(scheme.slug);
          const isCompared = compareSlugs.includes(scheme.slug);
          return (
            <div key={scheme.slug} className="flex min-w-0 flex-col gap-2">
              <SchemeCard scheme={scheme} lang={lang} />
              <div className="flex flex-wrap items-center gap-2 px-1">
                <button
                  type="button"
                  onClick={() => toggleBookmark(scheme.slug)}
                  aria-pressed={isSaved}
                  className={`inline-flex min-h-[34px] items-center rounded-md border px-3 text-xs font-semibold transition-colors ${
                    isSaved
                      ? "border-amber-300 bg-amber-50 text-amber-900"
                      : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  {isSaved ? copy.recBookmarkedBtn : copy.recBookmarkBtn}
                </button>
                <button
                  type="button"
                  onClick={() => toggleCompare(scheme.slug)}
                  aria-pressed={isCompared}
                  className={`inline-flex min-h-[34px] items-center rounded-md border px-3 text-xs font-semibold transition-colors ${
                    isCompared
                      ? "border-[#1d4ed8] bg-blue-50 text-[#1d4ed8]"
                      : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  {isCompared ? `✓ ${copy.recCompareBtn}` : copy.recCompareBtn}
                </button>
              </div>
            </div>
          );
        })}
      </div>

      {savedOnly && displayed.length === 0 ? (
        <p className="rounded-xl border border-slate-200 bg-white p-4 text-center text-sm text-slate-600">
          No bookmarked schemes on this page yet. Click Bookmark on any scheme card.
        </p>
      ) : null}
    </div>
  );
}
