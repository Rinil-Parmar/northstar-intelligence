import { KnowledgeAgents } from "@/components/KnowledgeAgents";
import { NavigatorTabs } from "@/components/NavigatorTabs";
import { RoleSelect } from "@/components/RoleSelect";

export default function AgentsPage() {
  return (
    <div className="flex h-screen flex-col bg-white">
      <header className="flex flex-shrink-0 items-center gap-3 border-b border-slate-200 px-6 py-3">
        <h1 className="font-display text-base font-semibold text-slate-900">Navigator</h1>
        <div className="h-5 w-px bg-slate-200" />
        <span className="text-[13px] text-slate-500">Knowledge Agents</span>
        <div className="flex-1" />
        <RoleSelect />
      </header>
      <NavigatorTabs />
      <KnowledgeAgents />
    </div>
  );
}
