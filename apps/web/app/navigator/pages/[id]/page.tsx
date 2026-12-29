import { NavigatorHeader } from "@/components/NavigatorHeader";
import { PageScreen } from "@/components/pages/PageScreen";
import { getRoles } from "@/lib/auth";

export default async function OnePage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ version?: string }>;
}) {
  const [{ id }, { version }, roles] = await Promise.all([params, searchParams, getRoles()]);
  const number = Number(version);
  return (
    <div className="flex h-screen flex-col overflow-hidden bg-slate-50">
      <NavigatorHeader section="Pages" roles={roles} />
      <PageScreen id={id} version={Number.isInteger(number) && number > 0 ? number : null} roles={roles} />
    </div>
  );
}
