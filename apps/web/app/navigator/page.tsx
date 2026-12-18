import { AskPanel } from "@/components/AskPanel";
import { SectionHeader } from "@/components/ui";

export default function NavigatorPage() {
  return (
    <>
      <SectionHeader
        title="Navigator"
        subtitle="Ask a grounded question and get a cited answer with a trace. Notebooks is live; Create, Pages, and Knowledge Agents come next."
      />
      <AskPanel />
    </>
  );
}
