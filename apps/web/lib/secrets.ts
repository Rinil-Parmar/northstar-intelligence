// Secrets the web tier signs with. Local dev has a known fallback; production refuses to run on it.
// Read when first used and not at import, so `next build` needs no secrets.
const PLACEHOLDER = "change-me-local-dev";

export function secret(name: string, value: string | undefined, devFallback: string): string {
  const v = value?.trim();
  if (v && v !== PLACEHOLDER && v !== devFallback) return v;
  if (process.env.NODE_ENV === "production") {
    throw new Error(`${name} must be set to a real secret in production`);
  }
  return devFallback;
}
