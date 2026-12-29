import { ReviewScreen } from "@/components/credit/ReviewScreen";
import { NavigatorHeader } from "@/components/NavigatorHeader";
import { getRoles } from "@/lib/auth";

export default async function OneCreditReview({ params }: { params: Promise<{ id: string }> }) {
  const [{ id }, roles] = await Promise.all([params, getRoles()]);
  return (
    <div className="flex h-screen flex-col overflow-hidden bg-slate-50">
      <NavigatorHeader section="Credit Review" roles={roles} />
      <ReviewScreen id={id} />
    </div>
  );
}
