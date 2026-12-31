import { ReviewList } from "@/components/credit/ReviewList";
import { NavigatorHeader } from "@/components/NavigatorHeader";
import { getRoles } from "@/lib/auth";

export default async function CreditReviewsPage() {
  const roles = await getRoles();
  return (
    <div className="flex h-screen flex-col overflow-hidden bg-white">
      <NavigatorHeader section="Credit Review" roles={roles} />
      <ReviewList roles={roles} />
    </div>
  );
}
