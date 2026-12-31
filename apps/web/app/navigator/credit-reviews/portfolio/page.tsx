import { Portfolio } from "@/components/credit/Portfolio";
import { NavigatorHeader } from "@/components/NavigatorHeader";
import { getRoles } from "@/lib/auth";

export default async function PortfolioPage() {
  return (
    <div className="flex h-screen flex-col overflow-hidden bg-white">
      <NavigatorHeader section="Credit Review" roles={await getRoles()} />
      <Portfolio />
    </div>
  );
}
