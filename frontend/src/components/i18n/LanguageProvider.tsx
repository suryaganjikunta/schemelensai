"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState } from "react";

import { parseLanguage, withLang } from "@/lib/i18n";
import {
  readOnboardingCompleted,
  resetOnboardingCompleted,
  writeOnboardingCompleted,
} from "@/lib/onboarding";
import type { Language } from "@/types/api";

const LANG_STORAGE_KEY = "schemeproof_lang";

type LanguageContextValue = {
  lang: Language;
  setLanguage: (nextLang: Language) => void;
  onboardingOpen: boolean;
  openOnboarding: () => void;
  closeOnboarding: (markCompleted?: boolean) => void;
};

const LanguageContext = createContext<LanguageContextValue | null>(null);

export function LanguageProvider({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const router = useRouter();

  const urlLangRaw = searchParams.get("lang") ?? undefined;
  const hasExplicitUrlLang = urlLangRaw === "en" || urlLangRaw === "te" || urlLangRaw === "hi";
  const urlLang = parseLanguage(urlLangRaw);

  // Initialize deterministically from URL searchParams so SSR and first client render
  // always match without React hydration mismatches (#418).
  const [storedLang, setStoredLang] = useState<Language>(urlLang);
  const [onboardingOpen, setOnboardingOpen] = useState<boolean>(false);

  const effectiveLang: Language = hasExplicitUrlLang ? urlLang : storedLang;

  useEffect(() => {
    document.documentElement.lang = effectiveLang;
  }, [effectiveLang]);

  useEffect(() => {
    if (hasExplicitUrlLang) return;
    try {
      const savedRaw = window.localStorage.getItem(LANG_STORAGE_KEY) ?? undefined;
      if (savedRaw === "te" || savedRaw === "hi") {
        const timer = window.setTimeout(() => {
          setStoredLang(savedRaw);
          const qs = new URLSearchParams(searchParams.toString());
          const base = qs.toString() ? `${pathname}?${qs.toString()}` : pathname;
          router.replace(withLang(base, savedRaw), { scroll: false });
        }, 0);
        return () => window.clearTimeout(timer);
      }
    } catch {
      // Ignore storage restriction errors.
    }
  }, [hasExplicitUrlLang, pathname, router, searchParams]);

  useEffect(() => {
    // Open onboarding once on initial client mount if not yet completed locally.
    const timer = window.setTimeout(() => {
      if (!readOnboardingCompleted()) {
        setOnboardingOpen(true);
      }
    }, 0);
    return () => window.clearTimeout(timer);
  }, []);

  const setLanguage = useCallback(
    (nextLang: Language) => {
      setStoredLang(nextLang);
      try {
        window.localStorage.setItem(LANG_STORAGE_KEY, nextLang);
      } catch {
        // Ignore storage restriction errors.
      }
      document.documentElement.lang = nextLang;

      const qs = new URLSearchParams(searchParams.toString());
      const base = qs.toString() ? `${pathname}?${qs.toString()}` : pathname;
      router.replace(withLang(base, nextLang), { scroll: false });
    },
    [pathname, router, searchParams],
  );

  const openOnboarding = useCallback(() => {
    resetOnboardingCompleted();
    setOnboardingOpen(true);
  }, []);

  const closeOnboarding = useCallback((markCompleted = true) => {
    if (markCompleted) {
      writeOnboardingCompleted();
    }
    setOnboardingOpen(false);
  }, []);

  return (
    <LanguageContext.Provider
      value={{
        lang: effectiveLang,
        setLanguage,
        onboardingOpen,
        openOnboarding,
        closeOnboarding,
      }}
    >
      {children}
    </LanguageContext.Provider>
  );
}

export function useLanguage(): LanguageContextValue {
  const ctx = useContext(LanguageContext);
  if (!ctx) {
    throw new Error("useLanguage must be used within LanguageProvider");
  }
  return ctx;
}
