import { type NextRequest, NextResponse } from "next/server";

import { toNavigator } from "@/lib/navigator";

export const dynamic = "force-dynamic";

const STEPS = ["submit", "withdraw", "decide", "new-version"];

export async function POST(req: NextRequest, { params }: { params: Promise<{ id: string; step: string }> }) {
  const { id, step } = await params;
  if (!STEPS.includes(step)) return NextResponse.json({ detail: { reasons: ["Unknown step"] } }, { status: 404 });
  return toNavigator(`/v1/pages/${encodeURIComponent(id)}/${step}`, "POST", await req.json().catch(() => ({})));
}
