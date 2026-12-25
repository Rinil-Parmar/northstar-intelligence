// Seeded demo users for the Credentials login. Synthetic, local-only: a stand-in for a real OIDC
// directory, which we swap in at the deployment stage. Each user's roles are entitlements from the
// shared vocabulary, enforced on the server on every data and inference call.
import { ENTITLEMENTS } from "@/lib/entitlements";

export interface DemoUser {
  email: string;
  password: string;
  name: string;
  title: string;
  roles: string[];
}

const USERS: DemoUser[] = [
  { email: "risk@northstar.test", password: "Risk!demo1", name: "Riya Shah", title: "Risk Officer", roles: ["Risk"] },
  { email: "compliance@northstar.test", password: "Comply!demo1", name: "Carl Mehta", title: "Compliance / AML", roles: ["Compliance", "Fraud & AML"] },
  { email: "wealth@northstar.test", password: "Wealth!demo1", name: "Will Nakamura", title: "Wealth Advisor", roles: ["Wealth", "Retail Banking"] },
  { email: "lead@northstar.test", password: "Lead!demo1", name: "Avni Rao", title: "Platform Lead (all access)", roles: [...ENTITLEMENTS] },
];

export function findUser(email: string, password: string): DemoUser | null {
  const u = USERS.find((x) => x.email.toLowerCase() === email.toLowerCase().trim());
  return u && u.password === password ? u : null;
}

// For the login screen's quick-fill hints. Local demo only.
export const DEMO_LOGINS = USERS.map((u) => ({ email: u.email, password: u.password, title: u.title, roles: u.roles }));
