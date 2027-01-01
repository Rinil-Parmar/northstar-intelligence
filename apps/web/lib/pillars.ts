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

function randomHex(bytes: number): string {
  return Array.from(crypto.getRandomValues(new Uint8Array(bytes)), (b) => b.toString(16).padStart(2, "0")).join("");
}

// One JSON line, like the pillars write. Only the path is logged: a query or a body can hold what someone typed.
function logFailure(url: string, init: RequestInit, traceId: string, why: Record<string, unknown>): void {
  const { origin, pathname } = new URL(url);
  const line = { ts: new Date().toISOString(), level: "ERROR", service: "web", message: "pillar call failed" };
  console.error(JSON.stringify({ ...line, method: init.method ?? "GET", pillar: origin, path: pathname, ...why, trace_id: traceId }));
}

// The only way to call a pillar: fetch, as the signed-in user. With no session nothing is signed, and the
// pillar refuses the call. The trace starts here (W3C traceparent), so one trace_id finds the call in this log and
// in every pillar's. Routes turn a failure into a short message for the user, so the reason is logged here.
export async function callPillar(url: string, init: RequestInit = {}): Promise<Response> {
  const traceId = randomHex(16);
  try {
    const session = await getSession();
    const headers = new Headers(init.headers);
    headers.set("traceparent", `00-${traceId}-${randomHex(8)}-01`);
    if (session) headers.set("x-ns-identity", await identityToken(session.email, session.roles));
    const r = await fetch(url, { cache: "no-store", ...init, headers });
    // A 401 for someone who is signed in means that this key and the pillar's are not the same.
    if (r.status >= 500 || (session && r.status === 401)) logFailure(url, init, traceId, { status: r.status });
    return r;
  } catch (error) {
    // Someone who leaves the page or stops an answer is not a failure.
    if (!init.signal?.aborted) {
      const cause = error instanceof Error ? (error.cause as { code?: string } | undefined) : undefined;
      logFailure(url, init, traceId, { error: error instanceof Error ? error.message : String(error), code: cause?.code });
    }
    throw error;
  }
}
