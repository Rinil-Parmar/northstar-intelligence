import { LighthouseControl } from "@/components/LighthouseControl";
import { getRoles } from "@/lib/auth";

// Who may change a guardrail: the Compliance control function (second line of defence). Finance may ask for more
// budget. Decided on the server from the signed-in session; Lighthouse enforces the same rules, so this only
// drives the UI.
export default async function LighthousePage() {
  const roles = await getRoles();
  const canManage = roles.includes("Compliance");
  return <LighthouseControl canManage={canManage} canAskBudget={roles.includes("Finance")} />;
}
