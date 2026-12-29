import { Dashboard } from "@/components/Dashboard";
import { getSession } from "@/lib/auth";

export default async function DashboardPage() {
  const session = await getSession();
  return (
    <Dashboard
      user={{ name: session?.name ?? "", email: session?.email ?? "" }}
      isCompliance={session?.roles.includes("Compliance") ?? false}
    />
  );
}
