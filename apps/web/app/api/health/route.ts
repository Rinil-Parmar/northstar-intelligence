import { NextResponse } from "next/server";

import { PILLARS } from "@/lib/pillars";

export const dynamic = "force-dynamic";

async function up(base: string): Promise<boolean> {
  try {
    return (await fetch(`${base}/health`, { cache: "no-store" })).ok;
  } catch {
    return false;
  }
}

// A real health ping per service, so a status on screen reflects what is actually running.
export async function GET() {
  const [harbour, lighthouse, navigator] = await Promise.all([
    up(PILLARS.harbour),
    up(PILLARS.lighthouse),
    up(PILLARS.navigator),
  ]);
  return NextResponse.json({ harbour, lighthouse, navigator });
}
