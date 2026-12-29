import type { NextRequest } from "next/server";

import { toNavigator } from "@/lib/navigator";

export const dynamic = "force-dynamic";

type Params = { params: Promise<{ id: string }> };

const at = async (params: Params["params"]) => `/v1/credit-reviews/${encodeURIComponent((await params).id)}`;

export async function GET(_req: NextRequest, { params }: Params) {
  return toNavigator(await at(params));
}

export async function DELETE(_req: NextRequest, { params }: Params) {
  return toNavigator(await at(params), "DELETE");
}
