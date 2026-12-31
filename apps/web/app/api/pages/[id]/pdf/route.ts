import { type NextRequest, NextResponse } from "next/server";

import { callPillar, PILLARS, sameBytes } from "@/lib/pillars";

export const dynamic = "force-dynamic";

// An approved version as a PDF. Navigator refuses any other version, and puts each download on the sealed log.
export async function GET(req: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const query = new URLSearchParams({ version: req.nextUrl.searchParams.get("version") ?? "" });
  try {
    return await sameBytes(await callPillar(`${PILLARS.navigator}/v1/pages/${encodeURIComponent((await params).id)}/pdf?${query}`));
  } catch {
    return NextResponse.json({ detail: { reasons: ["The Navigator service did not answer. Try again."] } }, { status: 502 });
  }
}
