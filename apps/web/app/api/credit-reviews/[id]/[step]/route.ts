import { type NextRequest, NextResponse } from "next/server";

import { toNavigator } from "@/lib/navigator";

export const dynamic = "force-dynamic";

const STEPS = { POST: ["read", "confirm", "reopen", "questions", "memo"], PUT: ["figures", "limits"] };

type Params = { params: Promise<{ id: string; step: string }> };

async function send(method: "POST" | "PUT", req: NextRequest, params: Params["params"]) {
  const { id, step } = await params;
  if (!STEPS[method].includes(step)) return NextResponse.json({ detail: { reasons: ["Unknown step"] } }, { status: 404 });
  return toNavigator(`/v1/credit-reviews/${encodeURIComponent(id)}/${step}`, method, await req.json().catch(() => ({})));
}

export async function POST(req: NextRequest, { params }: Params) {
  return send("POST", req, params);
}

export async function PUT(req: NextRequest, { params }: Params) {
  return send("PUT", req, params);
}
