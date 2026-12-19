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
    <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6">
      <AdminDashboard lang={lang} />
    </div>
  );
}
