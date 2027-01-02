import { type NextRequest, NextResponse } from "next/server";

import { SESSION_COOKIE, verifySessionToken } from "@/lib/session";

const DEV = process.env.NODE_ENV !== "production";

// What the browser may load and run. Only scripts that carry this request's nonce run, so a script someone sneaks
// into a page does nothing. Next.js puts the nonce on its own scripts when it finds this header on the request.
// Styles stay open, because the editor and the progress bars set them inline.
function contentPolicy(nonce: string): string {
  return [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${DEV ? " 'unsafe-eval'" : ""}`, // dev rebuilds code with eval
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self'",
    `connect-src 'self'${DEV ? " ws:" : ""}`,
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join("; ");
}

// Route protection: nothing reaches the backend without a valid session. The /api/auth endpoints
// and static assets are exempt via the matcher below. Pages redirect to /login; BFF API routes
// return a 401 (not an HTML redirect), so an unauthenticated call to the backend is refused outright.
export async function middleware(req: NextRequest) {
  const session = await verifySessionToken(req.cookies.get(SESSION_COOKIE)?.value);
  const { pathname } = req.nextUrl;
  const isLogin = pathname === "/login";
  const isApi = pathname.startsWith("/api/");

  if (!session) {
    if (isApi) {
      return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
    }
    if (!isLogin) {
      return NextResponse.redirect(new URL("/login", req.nextUrl));
    }
  }
  if (session && isLogin) {
    return NextResponse.redirect(new URL("/", req.nextUrl));
  }
  const policy = contentPolicy(btoa(crypto.randomUUID()));
  const headers = new Headers(req.headers);
  headers.set("content-security-policy", policy);
  const res = NextResponse.next({ request: { headers } });
  res.headers.set("content-security-policy", policy);
  return res;
}

export const config = {
  matcher: ["/((?!api/auth|_next/static|_next/image|favicon.ico).*)"],
};
