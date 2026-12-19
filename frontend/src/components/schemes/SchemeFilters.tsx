"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { FilterIcon, SearchIcon } from "@/components/ui/Icons";
import { pickLocalized, UI_COPY, withLang } from "@/lib/i18n";
import type { Category, Language } from "@/types/api";

export type SchemeFilterValues = {
  search: string;
  category: string;
  government_level: string;
  state_code: string;
  verification_status: string;
};

export function SchemeFilters({
  categories,
  initial,
  lang,
}: {
  categories: Category[];
  initial: SchemeFilterValues;
  lang: Language;
}) {
  const router = useRouter();
  const copy = UI_COPY[lang];
  const [search, setSearch] = useState(initial.search);
  const [category, setCategory] = useState(initial.category);
  const [governmentLevel, setGovernmentLevel] = useState(initial.government_level);
  const [stateCode, setStateCode] = useState(initial.state_code);
  const [verificationStatus, setVerificationStatus] = useState(initial.verification_status);

  function applyFilters(e: FormEvent) {
    e.preventDefault();
    const qs = new URLSearchParams();
    if (search.trim()) qs.set("search", search.trim());
    if (category) qs.set("category", category);
    if (governmentLevel) qs.set("government_level", governmentLevel);
    if (stateCode.trim()) qs.set("state_code", stateCode.trim().toUpperCase());
    if (verificationStatus) qs.set("verification_status", verificationStatus);
    const query = qs.toString();
    router.push(withLang(query ? `/schemes?${query}` : "/schemes", lang));
  }

  function resetFilters() {
    setSearch("");
    setCategory("");
    setGovernmentLevel("");
    setStateCode("");
    setVerificationStatus("");
    router.push(withLang("/schemes", lang));
  }

  const hasActiveFilter = Boolean(
    search.trim() || category || governmentLevel || stateCode.trim() || verificationStatus,
  );

  return (
    <form
      onSubmit={applyFilters}
      aria-label={copy.filterApplyBtn}
      className="surface-card rounded-2xl p-5 sm:p-6"
    >
      <div className="mb-4 flex items-center gap-2 border-b border-slate-100 pb-3 text-xs font-semibold uppercase tracking-wide text-slate-500">
        <FilterIcon className="h-3.5 w-3.5 text-[#1d4ed8]" />
        <span>{copy.filterApplyBtn}</span>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <div className="lg:col-span-2">
          <label htmlFor="filter-search" className="block text-xs font-semibold text-slate-700">
            {copy.filterSearchLabel}
          </label>
          <div className="relative mt-1.5">
            <SearchIcon className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
            <input
              id="filter-search"
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              maxLength={100}
              placeholder={copy.filterSearchPlaceholder}
              className="w-full rounded-lg border border-slate-300 bg-slate-50/70 py-2.5 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 transition-colors focus:border-[#1d4ed8] focus:bg-white"
            />
          </div>
        </div>

        <div>
          <label htmlFor="filter-category" className="block text-xs font-semibold text-slate-700">
            {copy.filterCategoryLabel}
          </label>
          <select
            id="filter-category"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="mt-1.5 w-full rounded-lg border border-slate-300 bg-slate-50/70 px-3 py-2.5 text-sm text-slate-900 transition-colors focus:border-[#1d4ed8] focus:bg-white"
          >
            <option value="">{copy.filterAllCategories}</option>
            {categories.map((cat) => (
              <option key={cat.slug} value={cat.slug}>
                {pickLocalized(cat.name, lang).text}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="filter-level" className="block text-xs font-semibold text-slate-700">
            {copy.filterLevelLabel}
          </label>
          <select
            id="filter-level"
            value={governmentLevel}
            onChange={(e) => setGovernmentLevel(e.target.value)}
            className="mt-1.5 w-full rounded-lg border border-slate-300 bg-slate-50/70 px-3 py-2.5 text-sm text-slate-900 transition-colors focus:border-[#1d4ed8] focus:bg-white"
          >
            <option value="">{copy.filterAllLevels}</option>
            <option value="CENTRAL">{copy.filterCentral}</option>
            <option value="STATE">{copy.filterState}</option>
          </select>
        </div>

        <div>
          <label htmlFor="filter-verification" className="block text-xs font-semibold text-slate-700">
            {copy.filterVerificationLabel}
          </label>
          <select
            id="filter-verification"
            value={verificationStatus}
            onChange={(e) => setVerificationStatus(e.target.value)}
            className="mt-1.5 w-full rounded-lg border border-slate-300 bg-slate-50/70 px-3 py-2.5 text-sm text-slate-900 transition-colors focus:border-[#1d4ed8] focus:bg-white"
          >
            <option value="">{copy.filterAllStatuses}</option>
            <option value="VERIFIED">Verified</option>
            <option value="PARTIALLY_VERIFIED">Partially Verified</option>
            <option value="UNVERIFIED">Unverified</option>
            <option value="OUTDATED">Outdated</option>
          </select>
        </div>
      </div>

      <div className="mt-4 flex flex-wrap items-end justify-between gap-3 border-t border-slate-100 pt-4">
        <div className="w-full sm:w-48">
          <label htmlFor="filter-state" className="block text-xs font-semibold text-slate-700">
            {copy.filterStateCodeLabel}
          </label>
          <input
            id="filter-state"
            type="text"
            value={stateCode}
            onChange={(e) => setStateCode(e.target.value)}
            maxLength={10}
            placeholder="e.g. AP"
            className="mt-1 w-full rounded-lg border border-slate-300 bg-slate-50/70 px-3 py-2 text-sm uppercase text-slate-900 placeholder:normal-case placeholder:text-slate-400 transition-colors focus:border-[#1d4ed8] focus:bg-white"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {hasActiveFilter ? (
            <button
              type="button"
              onClick={resetFilters}
              className="min-h-[42px] rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50"
            >
              {copy.filterClearBtn}
            </button>
          ) : null}
          <button
            type="submit"
            className="min-h-[42px] rounded-lg bg-[#1d4ed8] px-5 py-2 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-800"
          >
            {copy.filterApplyBtn}
          </button>
        </div>
      </div>
    </form>
  );
}
