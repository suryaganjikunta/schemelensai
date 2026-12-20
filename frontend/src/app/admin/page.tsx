import { AdminDashboard } from "@/components/admin/AdminDashboard";
import { parseLanguage } from "@/lib/i18n";

export const dynamic = "force-dynamic";

export default async function AdminPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const lang = parseLanguage(params.lang);

  return (
    <div className="min-h-[calc(100vh-140px)] bg-slate-50/70">
      <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 sm:py-8">
        <AdminDashboard lang={lang} />
      </div>
    </div>
  );
}
