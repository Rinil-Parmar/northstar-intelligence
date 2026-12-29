import type { NextRequest } from "next/server";

import { toNavigator } from "@/lib/navigator";

export const dynamic = "force-dynamic";

type Params = { params: Promise<{ id: string }> };

const at = async (params: Params["params"]) => `/v1/pages/${encodeURIComponent((await params).id)}`;

export async function GET(req: NextRequest, { params }: Params) {
  const version = req.nextUrl.searchParams.get("version");
  return toNavigator(`${await at(params)}${version ? `?${new URLSearchParams({ version })}` : ""}`);
}

export async function PUT(req: NextRequest, { params }: Params) {
  return toNavigator(await at(params), "PUT", await req.json().catch(() => ({})));
}

// Deletes the draft. The page itself goes too when no version of it was ever approved.
export async function DELETE(_req: NextRequest, { params }: Params) {
  return toNavigator(`${await at(params)}/draft`, "DELETE");
}
