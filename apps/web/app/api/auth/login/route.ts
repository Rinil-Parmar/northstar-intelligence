import { NextResponse } from "next/server";

import { loginFailed, loginSucceeded, loginWait } from "@/lib/login-limit";
import { SESSION_COOKIE, SESSION_MAX_AGE, createSessionToken } from "@/lib/session";
import { findUser } from "@/lib/users";

export const dynamic = "force-dynamic";

export async function POST(req: Request) {
  const { email, password } = await req.json().catch(() => ({ email: "", password: "" }));
  const account = String(email ?? "");
  // Only as honest as the proxy in front, so the limit per account does not depend on it.
  const address = req.headers.get("x-forwarded-for")?.split(",")[0].trim() || "unknown";
  const wait = loginWait(account, address);
  if (wait > 0) {
    console.warn(JSON.stringify({ event: "login_limited", account, address, wait }));
    return NextResponse.json(
      { error: `Too many wrong passwords. Try again in ${Math.ceil(wait / 60)} minutes.` },
      { status: 429, headers: { "retry-after": String(wait) } },
    );
  }
  const user = findUser(account, String(password ?? ""));
  if (!user) {
    loginFailed(account, address);
    console.warn(JSON.stringify({ event: "login_failed", account, address }));
    return NextResponse.json({ error: "Invalid email or password" }, { status: 401 });
  }
  loginSucceeded(account);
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
