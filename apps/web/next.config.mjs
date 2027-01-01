// Sent with every response. The Content-Security-Policy is in middleware.ts, because it changes on every request.
const SECURITY_HEADERS = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "same-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
  // Browsers ignore this over plain http, so it does nothing on localhost.
  ...(process.env.NODE_ENV === "production"
    ? [{ key: "Strict-Transport-Security", value: "max-age=31536000; includeSubDomains" }]
    : []),
];

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Hide the Next.js dev indicator badge from the app surface.
  devIndicators: false,
  // A page here is only a frame: the signed-in name and roles, no data. The browser keeps each frame for
  // 5 minutes, so going back to a page is instant. Its data is always fetched again (lib/queries.ts).
  experimental: { staleTimes: { dynamic: 300 } },
  poweredByHeader: false,
  headers: async () => [{ source: "/:path*", headers: SECURITY_HEADERS }],
};

export default nextConfig;
