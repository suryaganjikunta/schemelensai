"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { useLanguage } from "@/components/i18n/LanguageProvider";
import { CloseIcon, MenuIcon, ShieldCheckIcon } from "@/components/ui/Icons";
import { LANGUAGE_LABELS, SUPPORTED_LANGUAGES, UI_COPY, withLang } from "@/lib/i18n";
import type { ApiEnvelope, Language, SessionState, UserProfile } from "@/types/api";

export function Navbar() {
  const pathname = usePathname();
  const router = useRouter();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [currentUser, setCurrentUser] = useState<UserProfile | null>(null);

  const { lang, setLanguage, openOnboarding } = useLanguage();
  const copy = UI_COPY[lang];

  const loadSession = useCallback(async () => {
    try {
      const res = await fetch("/api/auth/me", { cache: "no-store" });
      if (!res.ok) return;
      const body = (await res.json()) as Partial<ApiEnvelope<SessionState>>;
      if (body.success === true && body.data) {
        setCurrentUser(body.data.authenticated ? body.data.user : null);
      }
    } catch {
      // Keep public navigation intact if backend/session lookup fails.
    }
  }, []);

  useEffect(() => {
    let active = true;
    const refresh = async () => {
      try {
        const res = await fetch("/api/auth/me", { cache: "no-store" });
        if (!res.ok || !active) return;
        const body = (await res.json()) as Partial<ApiEnvelope<SessionState>>;
        if (active && body.success === true && body.data) {
          setCurrentUser(body.data.authenticated ? body.data.user : null);
        }
      } catch {
        // Silent failure: public nav continues operating.
      }
    };
    void refresh();
    const onAuthChanged = () => {
      void loadSession();
    };
    window.addEventListener("schemeproof-auth-changed", onAuthChanged);
    return () => {
      active = false;
      window.removeEventListener("schemeproof-auth-changed", onAuthChanged);
    };
  }, [pathname, loadSession]);

  async function handleLogout() {
    try {
      await fetch("/api/auth/logout", { method: "POST", cache: "no-store" });
    } finally {
      setCurrentUser(null);
      setMobileOpen(false);
      window.dispatchEvent(new CustomEvent("schemeproof-auth-changed"));
      router.refresh();
    }
  }

  function switchLanguage(nextLang: Language) {
    setLanguage(nextLang);
    setMobileOpen(false);
  }

  const navItems = [
    { href: withLang("/", lang), label: copy.navHome, active: pathname === "/" },
    {
      href: withLang("/schemes", lang),
      label: copy.navSchemes,
      active: pathname.startsWith("/schemes"),
    },
    {
      href: withLang("/verify", lang),
      label: copy.navVerify,
      active: pathname.startsWith("/verify"),
    },
    {
      href: withLang("/alerts", lang),
      label: copy.navAlerts,
      active: pathname.startsWith("/alerts"),
    },
    {
      href: withLang("/assistant", lang),
      label: copy.navAssistant,
      active: pathname.startsWith("/assistant"),
    },
  ];

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200/80 bg-white/90 backdrop-blur-md shadow-[0_1px_3px_rgba(15,39,68,0.05)]">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
        <Link
          href={withLang("/", lang)}
          className="group flex items-center gap-2.5 font-semibold text-[#0f2744]"
        >
          <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-[#0f2744] to-[#1d4ed8] text-white shadow-xs transition-transform duration-150 group-hover:scale-105">
            <ShieldCheckIcon className="h-4.5 w-4.5" />
          </span>
          <span className="text-base font-bold tracking-tight">SchemeProof AI</span>
        </Link>

        <nav aria-label={copy.navHome} className="hidden flex-wrap items-center gap-1.5 lg:gap-2 md:flex">
          {navItems.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              aria-current={item.active ? "page" : undefined}
              className={`inline-flex min-h-[38px] items-center rounded-lg px-3 text-sm font-medium transition-colors duration-150 ${
                item.active
                  ? "bg-blue-50 text-[#1d4ed8] font-semibold"
                  : "text-slate-600 hover:bg-slate-100/80 hover:text-[#0f2744]"
              }`}
            >
              {item.label}
            </Link>
          ))}

          <button
            type="button"
            onClick={openOnboarding}
            className="inline-flex min-h-[38px] items-center rounded-lg px-2.5 text-xs font-medium text-slate-600 transition-colors hover:bg-slate-100/80 hover:text-[#0f2744]"
          >
            {copy.navGuide}
          </button>

          <div
            role="group"
            aria-label={copy.languageLabel}
            className="ml-1 flex items-center rounded-lg border border-slate-200 bg-slate-100/70 p-0.5 text-xs"
          >
            {SUPPORTED_LANGUAGES.map((code) => (
              <button
                key={code}
                type="button"
                onClick={() => switchLanguage(code)}
                aria-pressed={lang === code}
                aria-label={`${copy.languageLabel}: ${LANGUAGE_LABELS[code].native}`}
                className={`min-h-[34px] rounded-md px-2.5 py-1 font-medium transition-all ${
                  lang === code
                    ? "bg-[#0f2744] text-white shadow-xs"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                {LANGUAGE_LABELS[code].short}
              </button>
            ))}
          </div>

          {currentUser ? (
            <div className="ml-2 flex items-center gap-2.5 border-l border-slate-200 pl-3 text-xs">
              <span className="font-semibold text-[#0f2744]">
                {currentUser.username}{" "}
                <span className="rounded-md bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-700">
                  {currentUser.role}
                </span>
              </span>
              <Link
                href={withLang("/account", lang)}
                className={`inline-flex min-h-[38px] items-center rounded-lg px-2.5 font-semibold transition-colors ${
                  pathname.startsWith("/account")
                    ? "bg-blue-50 text-[#1d4ed8]"
                    : "text-slate-700 hover:bg-slate-100 hover:text-[#0f2744]"
                }`}
              >
                {copy.navAccount}
              </Link>
              {currentUser.role === "ADMIN" ? (
                <Link
                  href={withLang("/admin", lang)}
                  className={`inline-flex min-h-[38px] items-center rounded-lg px-2.5 font-semibold transition-colors ${
                    pathname.startsWith("/admin")
                      ? "bg-blue-50 text-[#1d4ed8]"
                      : "text-slate-700 hover:bg-slate-100 hover:text-[#0f2744]"
                  }`}
                >
                  {copy.navAdmin}
                </Link>
              ) : null}
              <button
                type="button"
                onClick={() => void handleLogout()}
                className="inline-flex min-h-[38px] items-center rounded-lg border border-slate-300 bg-white px-3 py-1 font-medium text-slate-700 transition-colors hover:bg-slate-50"
              >
                {copy.navLogout}
              </button>
            </div>
          ) : (
            <div className="ml-2 flex items-center gap-2 border-l border-slate-200 pl-3 text-xs">
              <Link
                href={withLang("/login", lang)}
                className="inline-flex min-h-[38px] items-center rounded-lg px-3 py-1.5 font-semibold text-slate-700 transition-colors hover:bg-slate-100"
              >
                {copy.navLogin}
              </Link>
              <Link
                href={withLang("/register", lang)}
                className="inline-flex min-h-[38px] items-center rounded-lg bg-[#0f2744] px-3.5 py-1.5 font-semibold text-white shadow-xs transition-colors hover:bg-[#1a3a5f]"
              >
                {copy.navRegister}
              </Link>
            </div>
          )}
        </nav>

        <button
          type="button"
          onClick={() => setMobileOpen((prev) => !prev)}
          aria-expanded={mobileOpen}
          aria-controls="mobile-primary-nav"
          aria-label="Toggle navigation menu"
          className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-md border border-slate-200 p-2 text-slate-700 hover:bg-slate-50 md:hidden"
        >
          {mobileOpen ? <CloseIcon className="h-5 w-5" /> : <MenuIcon className="h-5 w-5" />}
        </button>
      </div>

      {mobileOpen ? (
        <nav
          id="mobile-primary-nav"
          aria-label="Mobile navigation"
          className="border-t border-slate-200 bg-white px-4 py-3 md:hidden"
        >
          <div className="flex flex-col gap-2">
            {navItems.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                aria-current={item.active ? "page" : undefined}
                onClick={() => setMobileOpen(false)}
                className={`inline-flex min-h-[44px] items-center rounded-md px-2 text-sm font-medium ${
                  item.active ? "bg-blue-50 text-[#1d4ed8]" : "text-slate-700 hover:bg-slate-50"
                }`}
              >
                {item.label}
              </Link>
            ))}
            <button
              type="button"
              onClick={() => {
                setMobileOpen(false);
                openOnboarding();
              }}
              className="inline-flex min-h-[44px] items-center rounded-md px-2 text-left text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              {copy.navGuide}
            </button>
            <div className="flex flex-wrap items-center gap-2 pt-1" role="group" aria-label={copy.languageLabel}>
              <span className="text-xs text-slate-500">{copy.languageLabel}:</span>
              {SUPPORTED_LANGUAGES.map((code) => (
                <button
                  key={code}
                  type="button"
                  onClick={() => switchLanguage(code)}
                  aria-pressed={lang === code}
                  className={`min-h-[40px] rounded border px-3 py-1.5 text-xs font-medium ${
                    lang === code
                      ? "border-[#0f2744] bg-[#0f2744] text-white"
                      : "border-slate-200 text-slate-700"
                  }`}
                >
                  {LANGUAGE_LABELS[code].short}
                </button>
              ))}
            </div>
            <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 pt-2 text-xs">
              {currentUser ? (
                <>
                  <span className="font-semibold text-[#0f2744]">
                    {currentUser.username} ({currentUser.role})
                  </span>
                  <Link
                    href={withLang("/account", lang)}
                    onClick={() => setMobileOpen(false)}
                    className="inline-flex min-h-[40px] items-center rounded bg-slate-100 px-3 py-1.5 font-semibold text-[#0f2744]"
                  >
                    {copy.navAccount}
                  </Link>
              {currentUser.role === "ADMIN" ? (
                    <Link
                      href={withLang("/admin", lang)}
                      onClick={() => setMobileOpen(false)}
                      className="inline-flex min-h-[40px] items-center rounded bg-slate-100 px-3 py-1.5 font-semibold text-[#0f2744]"
                    >
                      {copy.navAdmin}
                    </Link>
                  ) : null}
                  <button
                    type="button"
                    onClick={() => void handleLogout()}
                    className="inline-flex min-h-[40px] items-center rounded border border-slate-300 px-3 py-1.5 font-medium text-slate-700"
                  >
                    {copy.navLogout}
                  </button>
                </>
              ) : (
                <>
                  <Link
                    href={withLang("/login", lang)}
                    onClick={() => setMobileOpen(false)}
                    className="inline-flex min-h-[40px] items-center rounded border border-slate-300 px-3 py-1.5 font-semibold text-slate-700"
                  >
                    {copy.navLogin}
                  </Link>
                  <Link
                    href={withLang("/register", lang)}
                    onClick={() => setMobileOpen(false)}
                    className="inline-flex min-h-[40px] items-center rounded bg-[#0f2744] px-3 py-1.5 font-semibold text-white"
                  >
                    {copy.navRegister}
                  </Link>
                </>
              )}
            </div>
          </div>
        </nav>
      ) : null}
    </header>
  );
}
