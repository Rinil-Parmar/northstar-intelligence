import { NavigatorHeader } from "@/components/NavigatorHeader";
import { NavigatorWorkspace } from "@/components/NavigatorWorkspace";
import { getRoles } from "@/lib/auth";

export default async function NavigatorPage() {
  const roles = await getRoles();
  return (
    <div className="flex h-screen flex-col overflow-hidden bg-white">
      <NavigatorHeader section="AI Workspace" roles={roles} />
      <NavigatorWorkspace />
    </div>
  );
}
