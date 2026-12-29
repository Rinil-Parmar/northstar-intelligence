import { KnowledgeAgents } from "@/components/KnowledgeAgents";
import { NavigatorHeader } from "@/components/NavigatorHeader";
import { getRoles } from "@/lib/auth";

export default async function AgentsPage() {
  const roles = await getRoles();
  return (
    <div className="flex h-screen flex-col overflow-hidden bg-white">
      <NavigatorHeader section="Knowledge Agents" roles={roles} />
      <KnowledgeAgents />
    </div>
  );
}
