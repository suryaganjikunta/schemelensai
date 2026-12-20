"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { ConfirmDialog } from "@/components/admin/ui/ConfirmDialog";
import { AdminTableSkeleton, PaginationBar } from "@/components/admin/ui/PaginationBar";
import type { ToastNotice } from "@/components/admin/ui/ToastBanner";
import { StateBanner } from "@/components/ui/StateBanner";
import type {
  AdminSchemeList,
  AdminSchemeListItem,
  ApiEnvelope,
  GovernmentLevel,
  SchemeDetail,
  VerificationStatus,
} from "@/types/api";

const CATEGORIES = [
  "agriculture",
  "education-scholarships",
  "financial-inclusion",
  "social-security-pensions",
  "health-nutrition",
  "women-child-welfare",
  "employment-livelihood",
  "housing-energy-sanitation",
];

const LIMIT = 10;

export function SchemeManagementSection({
  onNotify,
  onMutated,
}: {
  onNotify: (toast: ToastNotice) => void;
  onMutated: () => void;
}) {
  const [schemes, setSchemes] = useState<AdminSchemeListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [stateFilter, setStateFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [activeFilter, setActiveFilter] = useState("");

  const [detailScheme, setDetailScheme] = useState<SchemeDetail | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [editing, setEditing] = useState<AdminSchemeListItem | null>(null);
  const [confirmToggle, setConfirmToggle] = useState<AdminSchemeListItem | null>(null);
  const [busy, setBusy] = useState(false);

  // Create form state
  const [cSlug, setCSlug] = useState("");
  const [cName, setCName] = useState("");
  const [cDept, setCDept] = useState("");
  const [cCat, setCCat] = useState("agriculture");
  const [cLevel, setCLevel] = useState<GovernmentLevel>("CENTRAL");
  const [cState, setCState] = useState("");
  const [cDesc, setCDesc] = useState("");
  const [cBenefit, setCBenefit] = useState("");
  const [cProcess, setCProcess] = useState("");
  const [cOfficialUrl, setCOfficialUrl] = useState("");
  const [cApplyUrl, setCApplyUrl] = useState("");
  const [cStatus, setCStatus] = useState<VerificationStatus>("UNVERIFIED");

  // Edit form state
  const [eName, setEName] = useState("");
  const [eDept, setEDept] = useState("");
  const [eCat, setECat] = useState("agriculture");
  const [eLevel, setELevel] = useState<GovernmentLevel>("CENTRAL");
  const [eState, setEState] = useState("");
  const [eDesc, setEDesc] = useState("");
  const [eBenefit, setEBenefit] = useState("");
  const [eProcess, setEProcess] = useState("");
  const [eOfficialUrl, setEOfficialUrl] = useState("");
  const [eApplyUrl, setEApplyUrl] = useState("");
  const [eStatus, setEStatus] = useState<VerificationStatus>("PARTIALLY_VERIFIED");
  const [eNote, setENote] = useState("");
  const [eNewSourceTitle, setENewSourceTitle] = useState("");
  const [eNewSourceUrl, setENewSourceUrl] = useState("");

  const loadSchemes = useCallback(async () => {
    setLoading(true);
    setError(null);
    const qs = new URLSearchParams({ limit: String(LIMIT), offset: String(offset) });
    if (search.trim()) qs.set("search", search.trim());
    if (category) qs.set("category", category);
    if (stateFilter.trim()) qs.set("state_code", stateFilter.trim().toUpperCase());
    if (statusFilter) qs.set("verification_status", statusFilter);
    if (activeFilter !== "") qs.set("is_active", activeFilter);

    try {
      const res = await fetch(`/api/admin/schemes?${qs.toString()}`, { cache: "no-store" });
      const body = (await res.json()) as Partial<ApiEnvelope<AdminSchemeList>>;
      if (res.ok && body.success === true && body.data) {
        setSchemes(body.data.items);
        setTotal(body.data.total);
      } else {
        setError(body.success === false && body.error ? body.error.message : `HTTP ${res.status}`);
      }
    } catch {
      setError("Unable to reach scheme management API.");
    } finally {
      setLoading(false);
    }
  }, [offset, search, category, stateFilter, statusFilter, activeFilter]);

  useEffect(() => {
    void Promise.resolve().then(loadSchemes);
  }, [loadSchemes]);

  async function openDetail(slug: string) {
    try {
      const res = await fetch(`/api/admin/schemes/${encodeURIComponent(slug)}`, { cache: "no-store" });
      const body = (await res.json()) as Partial<ApiEnvelope<SchemeDetail>>;
      if (res.ok && body.success === true && body.data) {
        setDetailScheme(body.data);
      } else {
        onNotify({ tone: "error", text: "Failed to load scheme details." });
      }
    } catch {
      onNotify({ tone: "error", text: "Network error loading scheme details." });
    }
  }

  function startEdit(s: AdminSchemeListItem) {
    setEditing(s);
    setEName(s.name.en);
    setEDept(s.department.en);
    setECat(s.category_slug || "agriculture");
    setELevel(s.government_level);
    setEState(s.state_code ?? "");
    setEDesc(s.short_description.en);
    setEBenefit(s.benefit_summary?.en ?? "");
    setEProcess(s.application_process?.en ?? "");
    setEOfficialUrl(s.official_url ?? "");
    setEApplyUrl(s.application_url ?? "");
    setEStatus(s.verification_status);
    setENote("");
    setENewSourceTitle("");
    setENewSourceUrl("");
  }

  async function handleCreateSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const slug = cSlug.trim().toLowerCase();
      const res = await fetch("/api/admin/schemes", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        body: JSON.stringify({
          slug,
          category_slug: cCat,
          government_level: cLevel,
          state_code: cLevel === "STATE" ? cState.trim().toUpperCase() : null,
          department: { en: cDept.trim() },
          name: { en: cName.trim() },
          short_description: { en: cDesc.trim() },
          benefit_summary: cBenefit.trim() ? { en: cBenefit.trim() } : null,
          application_process: cProcess.trim() ? { en: cProcess.trim() } : null,
          official_url: cOfficialUrl.trim(),
          application_url: cApplyUrl.trim() || null,
          verification_status: cStatus,
          sources: [
            {
              source_key: `${slug}-official`,
              title: `${cName.trim()} Official Source`,
              url: cOfficialUrl.trim(),
              authority: cDept.trim(),
              document_type: "PORTAL",
              accessed_at: new Date().toISOString().slice(0, 10),
            },
          ],
        }),
      });
      const body = (await res.json()) as Partial<ApiEnvelope<{ slug: string }>>;
      if (res.ok && body.success === true) {
        onNotify({ tone: "success", text: `Created scheme '${slug}' and recorded audit event.` });
        setShowCreate(false);
        setCSlug("");
        setCName("");
        setCDept("");
        setCDesc("");
        setCBenefit("");
        setCProcess("");
        setCOfficialUrl("");
        setCApplyUrl("");
        await loadSchemes();
        onMutated();
      } else {
        onNotify({
          tone: "error",
          text: body.success === false && body.error ? body.error.message : `Create failed (HTTP ${res.status})`,
        });
      }
    } catch {
      onNotify({ tone: "error", text: "Network error while creating scheme." });
    } finally {
      setBusy(false);
    }
  }

  async function handleEditSubmit(e: FormEvent) {
    e.preventDefault();
    if (!editing) return;
    setBusy(true);
    try {
      const payload: Record<string, unknown> = {
        category_slug: eCat,
        government_level: eLevel,
        state_code: eLevel === "STATE" ? eState.trim().toUpperCase() : null,
        name: { en: eName.trim(), te: editing.name.te },
        department: { en: eDept.trim(), te: editing.department.te },
        short_description: { en: eDesc.trim(), te: editing.short_description.te },
        benefit_summary: eBenefit.trim() ? { en: eBenefit.trim(), te: editing.benefit_summary?.te ?? null } : null,
        application_process: eProcess.trim()
          ? { en: eProcess.trim(), te: editing.application_process?.te ?? null }
          : null,
        official_url: eOfficialUrl.trim() || null,
        application_url: eApplyUrl.trim() || null,
        verification_status: eStatus,
        review_note: eNote.trim() || null,
      };
      if (eNewSourceTitle.trim() && eNewSourceUrl.trim()) {
        payload.add_source = {
          source_key: `admin-src-${Date.now()}`,
          title: eNewSourceTitle.trim(),
          url: eNewSourceUrl.trim(),
          authority: eDept.trim(),
          document_type: "PORTAL",
          accessed_at: new Date().toISOString().slice(0, 10),
        };
      }
      const res = await fetch(`/api/admin/schemes/${encodeURIComponent(editing.slug)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        body: JSON.stringify(payload),
      });
      const body = (await res.json()) as Partial<ApiEnvelope<{ slug: string }>>;
      if (res.ok && body.success === true) {
        onNotify({ tone: "success", text: `Updated scheme '${editing.slug}' and logged audit event.` });
        setEditing(null);
        await loadSchemes();
        onMutated();
      } else {
        onNotify({
          tone: "error",
          text: body.success === false && body.error ? body.error.message : `Update failed (HTTP ${res.status})`,
        });
      }
    } catch {
      onNotify({ tone: "error", text: "Network error while updating scheme." });
    } finally {
      setBusy(false);
    }
  }

  async function executeToggleActive() {
    if (!confirmToggle) return;
    setBusy(true);
    try {
      const res = confirmToggle.is_active
        ? await fetch(`/api/admin/schemes/${encodeURIComponent(confirmToggle.slug)}`, {
            method: "DELETE",
            cache: "no-store",
          })
        : await fetch(`/api/admin/schemes/${encodeURIComponent(confirmToggle.slug)}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            cache: "no-store",
            body: JSON.stringify({ is_active: true, review_note: "Reactivated by admin" }),
          });
      if (res.ok) {
        onNotify({
          tone: "success",
          text: `Scheme '${confirmToggle.slug}' is now ${confirmToggle.is_active ? "archived/inactive" : "active"}.`,
        });
        setConfirmToggle(null);
        await loadSchemes();
        onMutated();
      } else {
        onNotify({ tone: "error", text: `Status update failed (HTTP ${res.status}).` });
      }
    } catch {
      onNotify({ tone: "error", text: "Network error updating scheme status." });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-5">
      {/* Toolbar */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm font-bold text-[#0f2744]">Scheme Catalog Management ({total})</p>
          <button
            type="button"
            onClick={() => setShowCreate(true)}
            className="min-h-[38px] rounded-lg bg-[#0f2744] px-4 text-xs font-semibold text-white hover:bg-[#1d4ed8]"
          >
            + Add New Scheme
          </button>
        </div>

        <div className="mt-3 grid gap-2.5 sm:grid-cols-2 lg:grid-cols-5">
          <input
            type="search"
            value={search}
            onChange={(e) => {
              setOffset(0);
              setSearch(e.target.value);
            }}
            placeholder="Search name, slug, dept..."
            className="rounded-lg border border-slate-300 px-3 py-2 text-xs text-slate-900"
          />
          <select
            value={category}
            onChange={(e) => {
              setOffset(0);
              setCategory(e.target.value);
            }}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-900"
          >
            <option value="">All Categories</option>
            {CATEGORIES.map((cat) => (
              <option key={cat} value={cat}>{cat}</option>
            ))}
          </select>
          <input
            type="text"
            value={stateFilter}
            onChange={(e) => {
              setOffset(0);
              setStateFilter(e.target.value);
            }}
            placeholder="State (e.g. AP)"
            className="rounded-lg border border-slate-300 px-3 py-2 text-xs text-slate-900"
          />
          <select
            value={statusFilter}
            onChange={(e) => {
              setOffset(0);
              setStatusFilter(e.target.value);
            }}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-900"
          >
            <option value="">All Verification</option>
            <option value="VERIFIED">VERIFIED</option>
            <option value="PARTIALLY_VERIFIED">PARTIALLY_VERIFIED</option>
            <option value="UNVERIFIED">UNVERIFIED</option>
            <option value="OUTDATED">OUTDATED</option>
          </select>
          <select
            value={activeFilter}
            onChange={(e) => {
              setOffset(0);
              setActiveFilter(e.target.value);
            }}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-900"
          >
            <option value="">Active + Archived</option>
            <option value="true">Active Only</option>
            <option value="false">Archived Only</option>
          </select>
        </div>
      </div>

      {error ? <StateBanner tone="error" title="Load Error" description={error} /> : null}

      <div className="rounded-xl border border-slate-200 bg-white shadow-xs">
        {loading ? (
          <AdminTableSkeleton rows={6} />
        ) : schemes.length === 0 ? (
          <p className="p-8 text-center text-xs text-slate-500">No schemes match the current filters.</p>
        ) : (
          <div className="p-4">
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                <thead className="bg-slate-50 text-slate-600">
                  <tr>
                    <th className="px-3 py-2 font-semibold">Scheme</th>
                    <th className="px-2 py-2 font-semibold">Level</th>
                    <th className="px-2 py-2 font-semibold">Verification</th>
                    <th className="px-2 py-2 font-semibold">Rules / Docs</th>
                    <th className="px-2 py-2 font-semibold">Status</th>
                    <th className="px-3 py-2 font-semibold">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {schemes.map((s) => (
                    <tr key={s.slug}>
                      <td className="px-3 py-2.5">
                        <p className="font-semibold text-[#0f2744]">{s.name.en}</p>
                        <p className="font-mono text-[10px] text-slate-500">{s.slug}</p>
                      </td>
                      <td className="px-2 py-2.5 whitespace-nowrap text-slate-600">
                        {s.government_level}{s.state_code ? ` (${s.state_code})` : ""}
                      </td>
                      <td className="px-2 py-2.5 whitespace-nowrap font-semibold text-slate-800">
                        {s.verification_status}
                      </td>
                      <td className="px-2 py-2.5 whitespace-nowrap text-slate-600">
                        {s.verified_rules_count}V / {s.unverified_rules_count}R · {s.documents_count}D · {s.sources_count}S
                      </td>
                      <td className="px-2 py-2.5 whitespace-nowrap">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                            s.is_active ? "bg-emerald-50 text-emerald-800" : "bg-slate-100 text-slate-600"
                          }`}
                        >
                          {s.is_active ? "Active" : "Archived"}
                        </span>
                      </td>
                      <td className="px-3 py-2.5 whitespace-nowrap">
                        <div className="flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => void openDetail(s.slug)}
                            className="rounded border border-slate-300 bg-white px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                          >
                            View
                          </button>
                          <button
                            type="button"
                            onClick={() => startEdit(s)}
                            className="rounded border border-blue-200 bg-blue-50 px-2 py-1 text-[11px] font-semibold text-[#1d4ed8] hover:bg-blue-100"
                          >
                            Edit
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmToggle(s)}
                            className={`rounded border px-2 py-1 text-[11px] font-semibold ${
                              s.is_active
                                ? "border-rose-200 bg-rose-50 text-rose-800 hover:bg-rose-100"
                                : "border-emerald-200 bg-emerald-50 text-emerald-800 hover:bg-emerald-100"
                            }`}
                          >
                            {s.is_active ? "Archive" : "Activate"}
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="mt-3">
              <PaginationBar total={total} limit={LIMIT} offset={offset} onPageChange={setOffset} />
            </div>
          </div>
        )}
      </div>

      {/* Create Scheme Modal */}
      {showCreate ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
          <div className="fixed inset-0 bg-slate-900/50" onClick={() => setShowCreate(false)} aria-hidden="true" />
          <form
            onSubmit={handleCreateSubmit}
            className="relative z-10 max-h-[90vh] w-full max-w-2xl space-y-3 overflow-y-auto rounded-2xl border border-slate-200 bg-white p-6 shadow-xl text-xs"
          >
            <h3 className="text-base font-bold text-[#0f2744]">Add New Government Scheme</h3>
            <p className="text-slate-500">Official source URL is required. Never invent eligibility conditions or benefit amounts.</p>
            <div className="grid gap-3 sm:grid-cols-2">
              <input required placeholder="Slug (lowercase-hyphens)" value={cSlug} onChange={(e) => setCSlug(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2" />
              <input required placeholder="Scheme Name (English)" value={cName} onChange={(e) => setCName(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2" />
              <input required placeholder="Administering Department" value={cDept} onChange={(e) => setCDept(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2" />
              <select value={cCat} onChange={(e) => setCCat(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-3 py-2">
                {CATEGORIES.map((cat) => <option key={cat} value={cat}>{cat}</option>)}
              </select>
              <select value={cLevel} onChange={(e) => setCLevel(e.target.value as GovernmentLevel)} className="rounded-lg border border-slate-300 bg-white px-3 py-2">
                <option value="CENTRAL">CENTRAL</option>
                <option value="STATE">STATE</option>
              </select>
              <input required={cLevel === "STATE"} disabled={cLevel === "CENTRAL"} placeholder="State Code (e.g. AP)" value={cState} onChange={(e) => setCState(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 disabled:bg-slate-100" />
              <input required type="url" placeholder="Official Source URL (https://...)" value={cOfficialUrl} onChange={(e) => setCOfficialUrl(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2" />
              <input type="url" placeholder="Official Application URL (optional)" value={cApplyUrl} onChange={(e) => setCApplyUrl(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2" />
              <select value={cStatus} onChange={(e) => setCStatus(e.target.value as VerificationStatus)} className="rounded-lg border border-slate-300 bg-white px-3 py-2 sm:col-span-2">
                <option value="UNVERIFIED">UNVERIFIED (default until official review)</option>
                <option value="PARTIALLY_VERIFIED">PARTIALLY_VERIFIED</option>
                <option value="VERIFIED">VERIFIED</option>
              </select>
            </div>
            <textarea required rows={2} placeholder="Short Description" value={cDesc} onChange={(e) => setCDesc(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2" />
            <textarea rows={2} placeholder="Benefit Summary (optional)" value={cBenefit} onChange={(e) => setCBenefit(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2" />
            <textarea rows={2} placeholder="Official Application Process (optional)" value={cProcess} onChange={(e) => setCProcess(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2" />
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setShowCreate(false)} className="min-h-[38px] rounded-lg border border-slate-300 px-4 font-semibold text-slate-700">Cancel</button>
              <button type="submit" disabled={busy} className="min-h-[38px] rounded-lg bg-[#0f2744] px-4 font-semibold text-white hover:bg-[#1d4ed8] disabled:opacity-60">
                {busy ? "Saving..." : "Create Scheme"}
              </button>
            </div>
          </form>
        </div>
      ) : null}

      {/* Edit Scheme Modal */}
      {editing ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
          <div className="fixed inset-0 bg-slate-900/50" onClick={() => setEditing(null)} aria-hidden="true" />
          <form
            onSubmit={handleEditSubmit}
            className="relative z-10 max-h-[90vh] w-full max-w-2xl space-y-3 overflow-y-auto rounded-2xl border border-slate-200 bg-white p-6 shadow-xl text-xs"
          >
            <h3 className="text-base font-bold text-[#0f2744]">Edit Scheme: {editing.slug}</h3>
            <div className="grid gap-3 sm:grid-cols-2">
              <input required value={eName} onChange={(e) => setEName(e.target.value)} placeholder="Name (EN)" className="rounded-lg border border-slate-300 px-3 py-2" />
              <input required value={eDept} onChange={(e) => setEDept(e.target.value)} placeholder="Department" className="rounded-lg border border-slate-300 px-3 py-2" />
              <select value={eCat} onChange={(e) => setECat(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-3 py-2">
                {CATEGORIES.map((cat) => <option key={cat} value={cat}>{cat}</option>)}
              </select>
              <select value={eStatus} onChange={(e) => setEStatus(e.target.value as VerificationStatus)} className="rounded-lg border border-slate-300 bg-white px-3 py-2">
                <option value="VERIFIED">VERIFIED</option>
                <option value="PARTIALLY_VERIFIED">PARTIALLY_VERIFIED</option>
                <option value="UNVERIFIED">UNVERIFIED</option>
                <option value="OUTDATED">OUTDATED</option>
              </select>
              <select value={eLevel} onChange={(e) => setELevel(e.target.value as GovernmentLevel)} className="rounded-lg border border-slate-300 bg-white px-3 py-2">
                <option value="CENTRAL">CENTRAL</option>
                <option value="STATE">STATE</option>
              </select>
              <input required={eLevel === "STATE"} disabled={eLevel === "CENTRAL"} value={eState} onChange={(e) => setEState(e.target.value)} placeholder="State Code (AP)" className="rounded-lg border border-slate-300 px-3 py-2 disabled:bg-slate-100" />
              <input type="url" value={eOfficialUrl} onChange={(e) => setEOfficialUrl(e.target.value)} placeholder="Official Portal URL" className="rounded-lg border border-slate-300 px-3 py-2" />
              <input type="url" value={eApplyUrl} onChange={(e) => setEApplyUrl(e.target.value)} placeholder="Official Application URL" className="rounded-lg border border-slate-300 px-3 py-2" />
            </div>
            <textarea required rows={2} value={eDesc} onChange={(e) => setEDesc(e.target.value)} placeholder="Short description" className="w-full rounded-lg border border-slate-300 px-3 py-2" />
            <textarea rows={2} value={eBenefit} onChange={(e) => setEBenefit(e.target.value)} placeholder="Benefit summary" className="w-full rounded-lg border border-slate-300 px-3 py-2" />
            <textarea rows={2} value={eProcess} onChange={(e) => setEProcess(e.target.value)} placeholder="Application process" className="w-full rounded-lg border border-slate-300 px-3 py-2" />
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <p className="font-semibold text-[#0f2744]">Attach Additional Official Source (optional)</p>
              <div className="mt-2 grid gap-2 sm:grid-cols-2">
                <input value={eNewSourceTitle} onChange={(e) => setENewSourceTitle(e.target.value)} placeholder="Source title (e.g. G.O. Ms. No.)" className="rounded-lg border border-slate-300 bg-white px-3 py-1.5" />
                <input type="url" value={eNewSourceUrl} onChange={(e) => setENewSourceUrl(e.target.value)} placeholder="Source URL (https://...)" className="rounded-lg border border-slate-300 bg-white px-3 py-1.5" />
              </div>
            </div>
            <input value={eNote} onChange={(e) => setENote(e.target.value)} placeholder="Audit review note (optional)" className="w-full rounded-lg border border-slate-300 px-3 py-2" />
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setEditing(null)} className="min-h-[38px] rounded-lg border border-slate-300 px-4 font-semibold text-slate-700">Cancel</button>
              <button type="submit" disabled={busy} className="min-h-[38px] rounded-lg bg-[#1d4ed8] px-4 font-semibold text-white hover:bg-blue-800 disabled:opacity-60">
                {busy ? "Updating..." : "Save Changes"}
              </button>
            </div>
          </form>
        </div>
      ) : null}

      {/* View Detail Modal */}
      {detailScheme ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
          <div className="fixed inset-0 bg-slate-900/50" onClick={() => setDetailScheme(null)} aria-hidden="true" />
          <div className="relative z-10 max-h-[90vh] w-full max-w-2xl space-y-3 overflow-y-auto rounded-2xl border border-slate-200 bg-white p-6 shadow-xl text-xs">
            <h3 className="text-base font-bold text-[#0f2744]">{detailScheme.name.en}</h3>
            <p className="text-slate-600">{detailScheme.short_description.en}</p>
            <p><strong>Department:</strong> {detailScheme.department.en}</p>
            {detailScheme.benefit_summary?.en ? <p><strong>Benefits:</strong> {detailScheme.benefit_summary.en}</p> : null}
            <p><strong>Rules:</strong> {detailScheme.eligibility_rules.length} · <strong>Documents:</strong> {detailScheme.required_documents.length} · <strong>Sources:</strong> {detailScheme.sources.length}</p>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <p className="font-semibold text-[#0f2744]">Official Sources</p>
              <ul className="mt-1.5 list-disc space-y-1 pl-4">
                {detailScheme.sources.map((src) => (
                  <li key={src.source_key}>
                    <a href={src.url} target="_blank" rel="noopener noreferrer" className="font-medium text-[#1d4ed8] hover:underline">
                      {src.title}
                    </a>{" "}
                    <span className="text-slate-500">({src.authority}, {src.accessed_at})</span>
                  </li>
                ))}
              </ul>
            </div>
            <div className="flex justify-end">
              <button type="button" onClick={() => setDetailScheme(null)} className="min-h-[36px] rounded-lg border border-slate-300 px-4 font-semibold text-slate-700">Close</button>
            </div>
          </div>
        </div>
      ) : null}

      <ConfirmDialog
        open={confirmToggle !== null}
        title={confirmToggle?.is_active ? "Archive / Deactivate Scheme" : "Activate Scheme"}
        description={
          confirmToggle?.is_active
            ? `Deactivate '${confirmToggle.name.en}'? It will be hidden from public discovery while preserving all historical rules, sources, and audit records.`
            : `Reactivate '${confirmToggle?.name.en ?? ""}' for public discovery?`
        }
        confirmLabel={confirmToggle?.is_active ? "Deactivate" : "Activate"}
        destructive={Boolean(confirmToggle?.is_active)}
        busy={busy}
        onConfirm={() => void executeToggleActive()}
        onCancel={() => setConfirmToggle(null)}
      />
    </div>
  );
}
