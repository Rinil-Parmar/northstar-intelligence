// Service base URLs, read server-side only. The browser never sees these and never
// calls a pillar directly: every call goes through a route handler under app/api.
export const PILLARS = {
  navigator: process.env.NAVIGATOR_URL ?? "http://localhost:8003",
  harbour: process.env.HARBOUR_URL ?? "http://localhost:8001",
  lighthouse: process.env.LIGHTHOUSE_URL ?? "http://localhost:8002",
};
