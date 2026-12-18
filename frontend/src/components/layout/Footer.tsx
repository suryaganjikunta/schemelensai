import Link from "next/link";

export function Footer() {
  return (
    <footer className="border-t border-slate-200 bg-white">
      <div className="mx-auto flex max-w-6xl flex-col gap-4 px-4 py-8 text-sm text-slate-600 sm:flex-row sm:items-center sm:justify-between sm:px-6">
        <div>
          <p className="font-semibold text-[#0f2744]">SchemeProof AI</p>
          <p className="mt-0.5 text-xs text-slate-500">Discover. Verify. Qualify. Empower.</p>
        </div>
        <p className="max-w-xl text-xs text-slate-500">
          Informational deterministic verification only. Eligibility results are backed by cited
          official sources and do not guarantee government approval or benefit disbursement.
        </p>
        <div className="flex items-center gap-4 text-xs font-medium text-slate-600">
          <Link href="/" className="hover:text-[#0f2744]">
            Home
          </Link>
          <Link href="/schemes" className="hover:text-[#0f2744]">
            Schemes
          </Link>
          <Link href="/assistant" className="hover:text-[#0f2744]">
            AI Assistant
          </Link>
        </div>
      </div>
    </footer>
  );
}
