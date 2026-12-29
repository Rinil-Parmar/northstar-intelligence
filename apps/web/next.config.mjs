/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Hide the Next.js dev indicator badge from the app surface.
  devIndicators: false,
  // A page here is only a frame: the signed-in name and roles, no data. The browser keeps each frame for
  // 5 minutes, so going back to a page is instant. Its data is always fetched again (lib/queries.ts).
  experimental: { staleTimes: { dynamic: 300 } },
};

export default nextConfig;
