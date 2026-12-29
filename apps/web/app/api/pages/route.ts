import type { NextRequest } from "next/server";

import { toNavigator } from "@/lib/navigator";

export const dynamic = "force-dynamic";

export async function GET(req: NextRequest) {
  const given = req.nextUrl.searchParams;
  const qs = new URLSearchParams();
  for (const name of ["view", "q", "limit", "offset"]) {
    const value = given.get(name);
    if (value !== null) qs.set(name, value);
  }
  return toNavigator(`/v1/pages?${qs}`);
}

export async function POST() {
  return toNavigator("/v1/pages", "POST");
}
