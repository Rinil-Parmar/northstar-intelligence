import type { NextRequest } from "next/server";

import { toLighthouse } from "@/lib/lighthouse";

export const dynamic = "force-dynamic";

// The OSFI E-23 evidence for a period. Compliance only; Lighthouse enforces that.
export async function GET(req: NextRequest) {
  const qs = new URLSearchParams();
  for (const name of ["since", "until"]) qs.set(name, req.nextUrl.searchParams.get(name) ?? "");
  return toLighthouse(`/v1/evidence?${qs}`);
}
