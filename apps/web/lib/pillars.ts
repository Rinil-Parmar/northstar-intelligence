import { getSession } from "@/lib/auth";
import { secret } from "@/lib/secrets";
import { b64urlEncode, sign } from "@/lib/session";

// Service base URLs, read server-side only. The browser never sees these and never
// calls a pillar directly: every call goes through a route handler under app/api.
export const PILLARS = {
  navigator: process.env.NAVIGATOR_URL ?? "http://127.0.0.1:8003",
  harbour: process.env.HARBOUR_URL ?? "http://127.0.0.1:8001",
  lighthouse: process.env.LIGHTHOUSE_URL ?? "http://127.0.0.1:8002",
};

const IDENTITY_SECONDS = 300;

// The signed-in user, signed for the pillars. The format is fixed by
// packages/contracts/src/northstar_contracts/identity.py, which checks it on every request.
async function identityToken(email: string, roles: string[]): Promise<string> {
  const claims = {
    aud: "northstar-pillars",
    sub: email,
    roles,
    exp: Math.floor(Date.now() / 1000) + IDENTITY_SECONDS,
  };
  const body = b64urlEncode(new TextEncoder().encode(JSON.stringify(claims)));
  const key = secret("NORTHSTAR_SERVICE_KEY", process.env.NORTHSTAR_SERVICE_KEY, "dev-insecure-service-key");
  return `${body}.${await sign(body, key)}`;
}

// A pillar's answer, byte for byte. A file's fingerprint no longer matches after one changed byte.
export async function sameBytes(r: Response): Promise<Response> {
  const headers = new Headers({ "cache-control": "no-store" });
  for (const name of ["content-type", "content-disposition"]) {
    const value = r.headers.get(name);
    if (value) headers.set(name, value);
  }
  return new Response(await r.arrayBuffer(), { status: r.status, headers });
}

// The only way to call a pillar: fetch, as the signed-in user. With no session nothing is signed, and the
// pillar refuses the call.
export async function callPillar(url: string, init: RequestInit = {}): Promise<Response> {
  const session = await getSession();
  const headers = new Headers(init.headers);
  if (session) headers.set("x-ns-identity", await identityToken(session.email, session.roles));
  return fetch(url, { cache: "no-store", ...init, headers });
}
