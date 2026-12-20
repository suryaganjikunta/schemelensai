import { CitizenAccountPanel } from "@/components/account/CitizenAccountPanel";
import { parseLanguage } from "@/lib/i18n";

export const dynamic = "force-dynamic";

export default async function AccountPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const lang = parseLanguage(params.lang);

  return (
    <div className="mx-auto max-w-4xl px-4 py-10 sm:px-6">
      <CitizenAccountPanel lang={lang} />
    </div>
  );
}
