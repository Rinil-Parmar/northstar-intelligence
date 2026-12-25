import { HarbourCatalog } from "@/components/HarbourCatalog";
import { getRoles } from "@/lib/auth";

export default async function HarbourPage() {
  const roles = await getRoles();
  return <HarbourCatalog userRoles={roles} />;
}
