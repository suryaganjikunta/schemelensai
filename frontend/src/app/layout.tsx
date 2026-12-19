import { Suspense } from "react";

import { LanguageProvider } from "@/components/i18n/LanguageProvider";
import { Footer } from "@/components/layout/Footer";
import { Navbar } from "@/components/layout/Navbar";
import { OnboardingModal } from "@/components/onboarding/OnboardingModal";
import "./globals.css";

export const metadata = {
  title: "SchemeProof AI",
  description: "Discover. Verify. Qualify. Empower.",
};

function NavbarSkeleton() {
  return (
    <header className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3.5 sm:px-6">
        <span className="text-base font-semibold text-[#0f2744]">SchemeProof AI</span>
      </div>
    </header>
  );
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="flex min-h-screen flex-col">
        <Suspense fallback={<NavbarSkeleton />}>
          <LanguageProvider>
            <a
              href="#main-content"
              className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-[#0f2744] focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-white"
            >
              Skip to main content / ప్రధాన విషయానికి వెళ్ళండి / मुख्य सामग्री पर जाएं
            </a>
            <Navbar />
            <main id="main-content" className="flex-1">
              {children}
            </main>
            <Footer />
            <OnboardingModal />
          </LanguageProvider>
        </Suspense>
      </body>
    </html>
  );
}
