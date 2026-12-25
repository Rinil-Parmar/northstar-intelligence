import { NextResponse } from "next/server";

import { SESSION_COOKIE, SESSION_MAX_AGE, createSessionToken } from "@/lib/session";
import { findUser } from "@/lib/users";

export const dynamic = "force-dynamic";

export async function POST(req: Request) {
  const { email, password } = await req.json().catch(() => ({ email: "", password: "" }));
  const user = findUser(String(email ?? ""), String(password ?? ""));
  if (!user) {
    return NextResponse.json({ error: "Invalid email or password" }, { status: 401 });
  }
  const token = await createSessionToken({ email: user.email, name: user.name, roles: user.roles });
  const res = NextResponse.json({ ok: true, user: { email: user.email, name: user.name, roles: user.roles } });
  res.cookies.set(SESSION_COOKIE, token, {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge: SESSION_MAX_AGE,
  });
  return res;
}
