// Server-side session accessor for route handlers and server components. Node runtime only
// (uses next/headers). Middleware reads the cookie directly from the request instead.
import { cookies } from "next/headers";

import { SESSION_COOKIE, type SessionData, verifySessionToken } from "@/lib/session";

export async function getSession(): Promise<SessionData | null> {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  return verifySessionToken(token);
}

export async function getRoles(): Promise<string[]> {
  return (await getSession())?.roles ?? [];
}
