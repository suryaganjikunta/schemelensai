"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import { OutcomeBadge } from "@/components/ui/Badges";
import { StateBanner } from "@/components/ui/StateBanner";
import { UI_COPY, withLang } from "@/lib/i18n";
import type {
  ApiEnvelope,
  CitizenBookmarkItem,
  CitizenBookmarkList,
  CitizenEligibilityRecord,
  CitizenEligibilityRecordList,
  Language,
  SessionState,
  UserProfile,
} from "@/types/api";

export function CitizenAccountPanel({ lang }: { lang: Language }) {
  const copy = UI_COPY[lang];
  const [loading, setLoading] = useState(true);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [fullName, setFullName] = useState("");
  const [bookmarks, setBookmarks] = useState<CitizenBookmarkItem[]>([]);
  const [records, setRecords] = useState<CitizenEligibilityRecord[]>([]);
  const [notice, setNotice] = useState<{ tone: "info" | "error"; text: string } | null>(null);

  const loadAccountData = useCallback(async () => {
    setLoading(true);
    try {
      const meRes = await fetch("/api/auth/me", { cache: "no-store" });
      const meBody = (await meRes.json()) as Partial<ApiEnvelope<SessionState>>;
      if (!meRes.ok || meBody.success !== true || !meBody.data?.authenticated || !meBody.data.user) {
        setUser(null);
        setLoading(false);
        return;
      }
      setUser(meBody.data.user);
      setFullName(meBody.data.user.full_name ?? "");

      const [bmRes, recRes] = await Promise.all([
        fetch("/api/citizen/bookmarks", { cache: "no-store" }),
        fetch("/api/citizen/eligibility-history", { cache: "no-store" }),
      ]);
      const bmBody = (await bmRes.json()) as Partial<ApiEnvelope<CitizenBookmarkList>>;
      const recBody = (await recRes.json()) as Partial<ApiEnvelope<CitizenEligibilityRecordList>>;
      setBookmarks(bmRes.ok && bmBody.success === true && bmBody.data ? bmBody.data.items : []);
      setRecords(recRes.ok && recBody.success === true && recBody.data ? recBody.data.items : []);
    } catch {
      setNotice({ tone: "error", text: "Unable to load account details right now." });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void Promise.resolve().then(loadAccountData);
  }, [loadAccountData]);

  async function handleUpdateProfile(e: FormEvent) {
    e.preventDefault();
    setNotice(null);
    const res = await fetch("/api/auth/me", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      cache: "no-store",
      body: JSON.stringify({ full_name: fullName.trim() || null }),
    });
    const body = (await res.json()) as Partial<ApiEnvelope<UserProfile>>;
    if (res.ok && body.success === true && body.data) {
      setUser(body.data);
      setNotice({ tone: "info", text: "Profile display name updated cleanly." });
    } else {
      setNotice({
        tone: "error",
        text: body.success === false && body.error?.message ? body.error.message : "Update failed.",
      });
    }
  }

  async function handleRemoveBookmark(slug: string) {
    const res = await fetch(`/api/citizen/bookmarks/${encodeURIComponent(slug)}`, {
      method: "DELETE",
      cache: "no-store",
    });
    if (res.ok) {
      setBookmarks((prev) => prev.filter((item) => item.scheme_slug !== slug));
    }
  }

  async function handleDeleteRecord(id: string) {
    const res = await fetch(`/api/citizen/eligibility-history/${encodeURIComponent(id)}`, {
      method: "DELETE",
      cache: "no-store",
    });
    if (res.ok) {
      setRecords((prev) => prev.filter((item) => item.id !== id));
    }
  }

  async function handleDeleteAllData() {
    setNotice(null);
    const res = await fetch("/api/citizen/data", { method: "DELETE", cache: "no-store" });
    if (res.ok) {
      setBookmarks([]);
      setRecords([]);
      setNotice({
        tone: "info",
        text: "All saved bookmarks and eligibility history records were permanently deleted.",
      });
    } else {
      setNotice({ tone: "error", text: "Could not delete saved data." });
    }
  }

  if (loading) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
        {copy.accountLoadingText}
      </div>
    );
  }

  if (!user) {
    return (
      <StateBanner
        tone="warning"
        title={copy.accountTitle}
        description={copy.accountSignInPrompt}
        action={
          <Link
            href={withLang("/login", lang)}
            className="inline-flex min-h-[40px] items-center rounded-md bg-[#0f2744] px-4 py-2 text-xs font-semibold text-white"
          >
            {copy.navLogin}
          </Link>
        }
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-[#0f2744] sm:text-3xl">{copy.accountTitle}</h1>
          <p className="mt-1 text-sm text-slate-600">{copy.accountSubtitle}</p>
        </div>
        <button
          type="button"
          onClick={() => void handleDeleteAllData()}
          className="min-h-[38px] rounded-md border border-rose-300 bg-rose-50 px-3.5 py-1.5 text-xs font-semibold text-rose-800 hover:bg-rose-100"
        >
          {copy.accountDeleteAllBtn}
        </button>
      </div>

      {notice ? (
        <StateBanner
          tone={notice.tone === "info" ? "info" : "error"}
          title={notice.tone === "info" ? copy.accountTitle : copy.statusUnavailable}
          description={notice.text}
        />
      ) : null}

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <h2 className="text-base font-bold text-[#0f2744]">{copy.accountProfileTitle}</h2>
        <p className="mt-1 break-words text-xs text-slate-500">
          {copy.usernameLabel}: <strong>{user.username}</strong> · Role: <strong>{user.role}</strong> ·{" "}
          {copy.emailLabel}: <strong>{user.email}</strong>
        </p>
        <form onSubmit={handleUpdateProfile} className="mt-4 flex flex-wrap items-end gap-3">
          <label className="block min-w-[200px] flex-1 text-xs font-semibold text-slate-700">
            {copy.fullNameLabel}
            <input
              type="text"
              maxLength={120}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="mt-1 block min-h-[40px] w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900"
            />
          </label>
          <button
            type="submit"
            className="min-h-[40px] rounded-md bg-[#1d4ed8] px-4 py-2 text-xs font-semibold text-white hover:bg-blue-800"
          >
            {copy.accountSaveProfileBtn}
          </button>
        </form>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <h2 className="text-base font-bold text-[#0f2744]">
          {copy.accountBookmarksTitle} ({bookmarks.length})
        </h2>
        {bookmarks.length === 0 ? (
          <p className="mt-2 text-xs text-slate-600">
            {copy.accountEmptyBookmarks}{" "}
            <Link href={withLang("/schemes", lang)} className="font-semibold text-[#1d4ed8] underline">
              {copy.navSchemes}
            </Link>
          </p>
        ) : (
          <ul className="mt-3 divide-y divide-slate-100 text-xs">
            {bookmarks.map((bm) => (
              <li key={bm.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                <Link
                  href={withLang(`/schemes/${bm.scheme_slug}`, lang)}
                  className="font-semibold text-[#0f2744] hover:text-[#1d4ed8] hover:underline"
                >
                  {bm.scheme_slug}
                </Link>
                <button
                  type="button"
                  onClick={() => void handleRemoveBookmark(bm.scheme_slug)}
                  className="min-h-[36px] rounded border border-slate-300 px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50"
                >
                  {copy.accountRemoveBtn}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <h2 className="text-base font-bold text-[#0f2744]">
          {copy.accountHistoryTitle} ({records.length})
        </h2>
        <p className="mt-1 text-xs text-slate-500">{copy.accountHistoryNote}</p>
        {records.length === 0 ? (
          <p className="mt-2 text-xs text-slate-600">{copy.accountEmptyHistory}</p>
        ) : (
          <ul className="mt-3 space-y-3 text-xs">
            {records.map((rec) => (
              <li key={rec.id} className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <Link
                      href={withLang(`/schemes/${rec.scheme_slug}`, lang)}
                      className="font-bold text-[#0f2744] hover:underline"
                    >
                      {rec.scheme_slug}
                    </Link>
                    <OutcomeBadge outcome={rec.outcome} lang={lang} />
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-slate-500">{rec.created_at.slice(0, 10)}</span>
                    <button
                      type="button"
                      onClick={() => void handleDeleteRecord(rec.id)}
                      className="min-h-[36px] rounded border border-rose-200 bg-white px-2.5 py-1 font-medium text-rose-700 hover:bg-rose-50"
                    >
                      {copy.accountDeleteBtn}
                    </button>
                  </div>
                </div>
                <p className="mt-1.5 break-words text-slate-700">{rec.summary}</p>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
