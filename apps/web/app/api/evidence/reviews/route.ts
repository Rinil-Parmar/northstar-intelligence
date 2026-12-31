import type { NextRequest } from "next/server";

import { toLighthouse } from "@/lib/lighthouse";

export const dynamic = "force-dynamic";

// Sends a review of a model or an agent to a second person, who approves it like any other control change.
export async function POST(req: NextRequest) {
  const { target, result, findings, next_review } = await req.json().catch(() => ({}));
  return toLighthouse("/v1/reviews", "POST", { target, result, findings, next_review });
}
