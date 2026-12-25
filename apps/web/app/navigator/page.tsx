import { EntitlementBadge } from "@/components/EntitlementBadge";
import { NavigatorTabs } from "@/components/NavigatorTabs";
import { NavigatorWorkspace } from "@/components/NavigatorWorkspace";
import { getRoles } from "@/lib/auth";

export default async function NavigatorPage() {
  const roles = await getRoles();
  return (
    <div className="flex h-screen flex-col bg-white">
      <header className="flex flex-shrink-0 items-center gap-3 border-b border-slate-200 px-6 py-3">
        <h1 className="font-display text-base font-semibold text-slate-900">Navigator</h1>
        <div className="h-5 w-px bg-slate-200" />
        <span className="text-[13px] text-slate-500">AI Workspace</span>
        <div className="flex-1" />
        <EntitlementBadge roles={roles} />
        <button className="flex items-center gap-1.5 rounded-md bg-blue-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-blue-800">
          <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
            <path d="M7 3v8M3 7h8" />
          </svg>
          New Notebook
        </button>
      </header>
      <NavigatorTabs />
      <NavigatorWorkspace />
    </div>
  );
}
