import type { NextRequest } from "next/server";

import { toNavigator } from "@/lib/navigator";

export const dynamic = "force-dynamic";

export async function GET(req: NextRequest) {
  const given = req.nextUrl.searchParams;
  const qs = new URLSearchParams();
  for (const name of ["q", "limit", "offset"]) {
    const value = given.get(name);
    if (value !== null) qs.set(name, value);
  }
  return toNavigator(`/v1/credit-reviews?${qs}`);
}

export async function POST(req: NextRequest) {
  return toNavigator("/v1/credit-reviews", "POST", await req.json().catch(() => ({})));
}
