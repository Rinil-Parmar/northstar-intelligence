// Slows down password guessing: after a few wrong passwords, sign-in for that account (or from that
// address) waits. Kept in this server's memory, so it resets on restart and each server counts alone.
// Company login (OIDC) brings its own limits in T-019.

const WINDOW_MS = 15 * 60 * 1000;
const MAX_PER_ACCOUNT = 5;
// Higher, because an office can share one address. It catches one password tried on many accounts.
const MAX_PER_ADDRESS = 30;
const MAX_TRACKED = 10_000;

type Failures = { count: number; until: number };

// On globalThis so that a dev reload does not forget the count.
const store = globalThis as unknown as { nsLoginFailures?: Map<string, Failures> };
const failures = (store.nsLoginFailures ??= new Map());

const keys = (email: string, address: string): [string, number][] => [
  [`account:${email.trim().toLowerCase().slice(0, 254)}`, MAX_PER_ACCOUNT],
  [`address:${address}`, MAX_PER_ADDRESS],
];

/** Seconds until this sign-in may be tried, or 0 if it may go ahead now. */
export function loginWait(email: string, address: string): number {
  const now = Date.now();
  const waits = keys(email, address).map(([key, max]) => {
    const f = failures.get(key);
    return f && f.until > now && f.count >= max ? Math.ceil((f.until - now) / 1000) : 0;
  });
  return Math.max(...waits);
}

export function loginFailed(email: string, address: string): void {
  const now = Date.now();
  for (const [key] of keys(email, address)) {
    const f = failures.get(key);
    const count = f && f.until > now ? f.count + 1 : 1;
    failures.delete(key); // re-added at the end, so the oldest entries come first
    failures.set(key, { count, until: now + WINDOW_MS });
  }
  // Made-up emails must not be able to fill the memory.
  for (const key of failures.keys()) {
    if (failures.size <= MAX_TRACKED) break;
    failures.delete(key);
  }
}

/** A correct password clears the account, but not the address: one good login must not reset a sweep. */
export function loginSucceeded(email: string): void {
  failures.delete(keys(email, "")[0][0]);
}
