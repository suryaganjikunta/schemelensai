"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { CloseIcon, MenuIcon, ShieldCheckIcon } from "@/components/ui/Icons";
import { parseLanguage, UI_COPY, withLang } from "@/lib/i18n";
import type { Language } from "@/types/api";

export function Navbar() {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const router = useRouter();
  const [mobileOpen, setMobileOpen] = useState(false);

  const lang = parseLanguage(searchParams.get("lang") ?? undefined);
  const copy = UI_COPY[lang];

  function switchLanguage(nextLang: Language) {
    const params = new URLSearchParams(searchParams.toString());
    if (nextLang === "en") {
      params.delete("lang");
    } else {
      params.set("lang", "te");
    }
    const qs = params.toString();
    router.push(qs ? `${pathname}?${qs}` : pathname);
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
      href: withLang("/assistant", lang),
      label: copy.navAssistant,
      active: pathname.startsWith("/assistant"),
    },
  ];

  return (
    <header className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3.5 sm:px-6">
        <Link
          href={withLang("/", lang)}
          className="flex items-center gap-2.5 font-semibold text-[#0f2744]"
        >
          <span className="flex h-8 w-8 items-center justify-center rounded-md bg-[#0f2744] text-white">
            <ShieldCheckIcon className="h-4 w-4" />
          </span>
          <span className="text-base tracking-tight">SchemeProof AI</span>
        </Link>

        <nav aria-label="Primary navigation" className="hidden items-center gap-6 md:flex">
          {navItems.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className={`text-sm font-medium transition-colors duration-150 ${
                item.active ? "text-[#1d4ed8]" : "text-slate-600 hover:text-[#0f2744]"
              }`}
            >
              {item.label}
            </Link>
          ))}

          <div
            role="group"
            aria-label="Language selector"
            className="flex items-center rounded-md border border-slate-200 bg-slate-50 p-0.5 text-xs"
          >
            <button
              type="button"
              onClick={() => switchLanguage("en")}
              aria-pressed={lang === "en"}
              className={`rounded px-2.5 py-1 font-medium transition-colors ${
                lang === "en" ? "bg-[#0f2744] text-white" : "text-slate-600 hover:text-slate-900"
              }`}
            >
              EN
            </button>
            <button
              type="button"
              onClick={() => switchLanguage("te")}
              aria-pressed={lang === "te"}
              className={`rounded px-2.5 py-1 font-medium transition-colors ${
                lang === "te" ? "bg-[#0f2744] text-white" : "text-slate-600 hover:text-slate-900"
              }`}
            >
              తెలుగు
            </button>
          </div>
        </nav>

        <button
          type="button"
          onClick={() => setMobileOpen((prev) => !prev)}
          aria-expanded={mobileOpen}
          aria-label="Toggle navigation menu"
          className="inline-flex items-center justify-center rounded-md border border-slate-200 p-2 text-slate-700 hover:bg-slate-50 md:hidden"
        >
          {mobileOpen ? <CloseIcon className="h-5 w-5" /> : <MenuIcon className="h-5 w-5" />}
        </button>
      </div>

      {mobileOpen ? (
        <nav
          aria-label="Mobile navigation"
          className="border-t border-slate-200 bg-white px-4 py-3 md:hidden"
        >
          <div className="flex flex-col gap-3">
            {navItems.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className={`text-sm font-medium ${
                  item.active ? "text-[#1d4ed8]" : "text-slate-700"
                }`}
              >
                {item.label}
              </Link>
            ))}
            <div className="flex items-center gap-2 pt-1">
              <span className="text-xs text-slate-500">Language:</span>
              <button
                type="button"
                onClick={() => switchLanguage("en")}
                className={`rounded border px-2.5 py-1 text-xs font-medium ${
                  lang === "en"
                    ? "border-[#0f2744] bg-[#0f2744] text-white"
                    : "border-slate-200 text-slate-700"
                }`}
              >
                EN
              </button>
              <button
                type="button"
                onClick={() => switchLanguage("te")}
                className={`rounded border px-2.5 py-1 text-xs font-medium ${
                  lang === "te"
                    ? "border-[#0f2744] bg-[#0f2744] text-white"
                    : "border-slate-200 text-slate-700"
                }`}
              >
                తెలుగు
              </button>
            </div>
          </div>
        </nav>
      ) : null}
    </header>
  );
}
