"use client";

import Link from "next/link";

import { StateBanner } from "@/components/ui/StateBanner";

export default function GlobalError({
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <div className="mx-auto max-w-3xl px-4 py-16 sm:px-6">
      <StateBanner
        tone="error"
        title="Unable to load this view"
        description="An unexpected error occurred while rendering this page. Please retry or return to the scheme directory."
        action={
          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              onClick={reset}
              className="rounded-md bg-[#0f2744] px-3.5 py-2 text-xs font-medium text-white hover:bg-[#16365d]"
            >
              Try again
            </button>
            <Link
              href="/"
              className="rounded-md border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Back to Home
            </Link>
          </div>
        }
      />
    </div>
  );
}
