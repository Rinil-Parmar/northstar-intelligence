import { EntitlementBadge } from "@/components/EntitlementBadge";
import { NavigatorTabs } from "@/components/NavigatorTabs";

// The top of every Navigator screen, so the tabs stay in the same place.
export function NavigatorHeader({ section, roles }: { section: string; roles: string[] }) {
  return (
    <>
      <header className="flex flex-shrink-0 items-center gap-3 border-b border-slate-200 bg-white px-6 py-3">
        <h1 className="font-display text-base font-semibold text-slate-900">Navigator</h1>
        <div className="h-5 w-px bg-slate-200" />
        <span className="text-[13px] text-slate-500">{section}</span>
        <div className="flex-1" />
        <EntitlementBadge roles={roles} />
      </header>
      <NavigatorTabs />
    </>
  );
}
