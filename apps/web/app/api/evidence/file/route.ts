import type { NextRequest } from "next/server";

import { toLighthouse } from "@/lib/lighthouse";

export const dynamic = "force-dynamic";

// Makes the evidence file. Its fingerprint goes on the sealed log.
export async function POST(req: NextRequest) {
  const { since, until } = await req.json().catch(() => ({}));
  return toLighthouse("/v1/evidence/file", "POST", { since, until });
}
