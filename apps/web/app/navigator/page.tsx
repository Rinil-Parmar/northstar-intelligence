import { EntitlementBadge } from "@/components/EntitlementBadge";
import { NavigatorTabs } from "@/components/NavigatorTabs";
import { NavigatorWorkspace } from "@/components/NavigatorWorkspace";
import { getRoles } from "@/lib/auth";

export default async function NavigatorPage() {
  const roles = await getRoles();
  return (
    <div className="flex h-screen flex-col overflow-hidden bg-white">
      <header className="flex flex-shrink-0 items-center gap-3 border-b border-slate-200 px-6 py-3">
        <h1 className="font-display text-base font-semibold text-slate-900">Navigator</h1>
        <div className="h-5 w-px bg-slate-200" />
        <span className="text-[13px] text-slate-500">AI Workspace</span>
        <div className="flex-1" />
        <EntitlementBadge roles={roles} />
      </header>
      <NavigatorTabs />
      <NavigatorWorkspace />
    </div>
  );
}
