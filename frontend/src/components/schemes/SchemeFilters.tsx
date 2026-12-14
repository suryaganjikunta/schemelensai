"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { SearchIcon } from "@/components/ui/Icons";
import { pickLocalized } from "@/lib/i18n";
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
    if (lang === "te") qs.set("lang", "te");
    const query = qs.toString();
    router.push(query ? `/schemes?${query}` : "/schemes");
  }

  function resetFilters() {
    setSearch("");
    setCategory("");
    setGovernmentLevel("");
    setStateCode("");
    setVerificationStatus("");
    router.push(lang === "te" ? "/schemes?lang=te" : "/schemes");
  }

  const hasActiveFilter = Boolean(
    search.trim() || category || governmentLevel || stateCode.trim() || verificationStatus,
  );

  return (
    <form
      onSubmit={applyFilters}
      aria-label="Filter government schemes"
      className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs sm:p-5"
    >
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <div className="lg:col-span-2">
          <label htmlFor="filter-search" className="block text-xs font-medium text-slate-700">
            Search schemes
          </label>
          <div className="relative mt-1.5">
            <SearchIcon className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              id="filter-search"
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              maxLength={100}
              placeholder="e.g. PM-KISAN, scholarship, కిసాన్"
              className="w-full rounded-md border border-slate-300 bg-white py-2 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400"
            />
          </div>
        </div>

        <div>
          <label htmlFor="filter-category" className="block text-xs font-medium text-slate-700">
            Category
          </label>
          <select
            id="filter-category"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="mt-1.5 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
          >
            <option value="">All categories</option>
            {categories.map((cat) => (
              <option key={cat.slug} value={cat.slug}>
                {pickLocalized(cat.name, lang).text}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="filter-level" className="block text-xs font-medium text-slate-700">
            Government level
          </label>
          <select
            id="filter-level"
            value={governmentLevel}
            onChange={(e) => setGovernmentLevel(e.target.value)}
            className="mt-1.5 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
          >
            <option value="">Central & State</option>
            <option value="CENTRAL">Central</option>
            <option value="STATE">State</option>
          </select>
        </div>

        <div>
          <label htmlFor="filter-verification" className="block text-xs font-medium text-slate-700">
            Verification status
          </label>
          <select
            id="filter-verification"
            value={verificationStatus}
            onChange={(e) => setVerificationStatus(e.target.value)}
            className="mt-1.5 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
          >
            <option value="">All statuses</option>
            <option value="VERIFIED">Verified</option>
            <option value="PARTIALLY_VERIFIED">Partially Verified</option>
            <option value="UNVERIFIED">Unverified</option>
            <option value="OUTDATED">Outdated</option>
          </select>
        </div>
      </div>

      <div className="mt-4 flex flex-wrap items-end justify-between gap-3 border-t border-slate-100 pt-4">
        <div className="w-full sm:w-44">
          <label htmlFor="filter-state" className="block text-xs font-medium text-slate-700">
            State code (optional)
          </label>
          <input
            id="filter-state"
            type="text"
            value={stateCode}
            onChange={(e) => setStateCode(e.target.value)}
            maxLength={10}
            placeholder="e.g. AP"
            className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm uppercase text-slate-900 placeholder:normal-case placeholder:text-slate-400"
          />
        </div>

        <div className="flex items-center gap-2.5">
          {hasActiveFilter ? (
            <button
              type="button"
              onClick={resetFilters}
              className="rounded-md border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50"
            >
              Clear filters
            </button>
          ) : null}
          <button
            type="submit"
            className="rounded-md bg-[#1d4ed8] px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-blue-800"
          >
            Apply filters
          </button>
        </div>
      </div>
    </form>
  );
}
