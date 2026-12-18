import { ControlPanel } from "@/components/ControlPanel";
import { SectionHeader } from "@/components/ui";

export default function LighthousePage() {
  return (
    <>
      <SectionHeader
        title="Lighthouse"
        subtitle="The control plane. The OSFI E-23 registry and the agent kill switch are live; the token router and Agent Studio come next."
      />
      <ControlPanel />
    </>
  );
}
