import type { NextRequest } from "next/server";

import { toNavigator } from "@/lib/navigator";

export const dynamic = "force-dynamic";

// Say whether a suggested question was useful. Navigator checks that the person made the review.
export async function PUT(req: NextRequest, { params }: { params: Promise<{ id: string; question: string }> }) {
  const { id, question } = await params;
  const { useful = null } = await req.json().catch(() => ({}));
  const path = `/v1/credit-reviews/${encodeURIComponent(id)}/questions/${encodeURIComponent(question)}`;
  return toNavigator(path, "PUT", { useful });
}
