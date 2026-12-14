import Link from "next/link";

import { StateBanner } from "@/components/ui/StateBanner";

export default function SchemeNotFound() {
  return (
    <div className="mx-auto max-w-3xl px-4 py-16 sm:px-6">
      <StateBanner
        tone="info"
        title="Scheme not found"
        description="The requested government scheme could not be found in the verified registry."
        action={
          <Link
            href="/schemes"
            className="inline-block rounded-md bg-[#1d4ed8] px-4 py-2 text-xs font-semibold text-white hover:bg-blue-800"
          >
            Browse Registered Schemes
          </Link>
        }
      />
    </div>
  );
}
