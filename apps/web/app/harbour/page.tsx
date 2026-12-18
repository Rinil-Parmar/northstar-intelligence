import { SearchPanel } from "@/components/SearchPanel";
import { SectionHeader } from "@/components/ui";

export default function HarbourPage() {
  return (
    <>
      <SectionHeader
        title="Harbour"
        subtitle="Search the trusted index with your role's entitlements. Hybrid Index and Lineage is live; Ingestion, Quality Gates, and the PII Vault UI come next."
      />
      <SearchPanel />
    </>
  );
}
