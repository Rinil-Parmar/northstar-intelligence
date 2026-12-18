import { ScopeRibbon } from "@/components/ScopeRibbon";
import { SearchPanel } from "@/components/SearchPanel";
import { SectionHeader } from "@/components/ui";

export default function HarbourPage() {
  return (
    <>
      <SectionHeader
        title="Harbour"
        subtitle="Search the trusted index with your role's entitlements. Dense retrieval plus lexical rank, fused and RBAC-filtered, with lineage back to the source."
      />
      <ScopeRibbon />
      <SearchPanel />
    </>
  );
}
