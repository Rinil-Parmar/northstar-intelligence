import { AskPanel } from "@/components/AskPanel";
import { ScopeRibbon } from "@/components/ScopeRibbon";
import { SectionHeader } from "@/components/ui";

export default function NavigatorPage() {
  return (
    <>
      <SectionHeader
        title="Navigator"
        subtitle="Ask a grounded question. Navigator retrieves entitled sources from Harbour and answers through Lighthouse, with citations and a trace."
      />
      <ScopeRibbon />
      <AskPanel />
    </>
  );
}
