import { NavigatorHeader } from "@/components/NavigatorHeader";
import { PageList } from "@/components/pages/PageList";
import { getRoles } from "@/lib/auth";

export default async function PagesPage() {
  const roles = await getRoles();
  return (
    <div className="flex h-screen flex-col overflow-hidden bg-white">
      <NavigatorHeader section="Pages" roles={roles} />
      <PageList />
    </div>
  );
}
