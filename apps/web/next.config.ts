import type { NextConfig } from "next";

// The browser talks only to this Next.js origin. API calls under /api/v1 are
// rewritten to the local API, so the API needs no CORS at all. The target must
// be a loopback http origin: the API binds to 127.0.0.1 only (Security.md §13).
// Use 127.0.0.1 rather than "localhost", which Node may resolve to ::1.
// Rewrites are resolved at build time: rebuild after changing the origin.
const DEFAULT_API_ORIGIN = "http://127.0.0.1:8765";

function apiOrigin(): string {
  const raw = process.env.NEURAL_OBSERVATORY_API_ORIGIN ?? DEFAULT_API_ORIGIN;
  const url = new URL(raw);
  if (url.protocol !== "http:" || !["127.0.0.1", "localhost"].includes(url.hostname)) {
    throw new Error(`NEURAL_OBSERVATORY_API_ORIGIN must be a loopback http origin, got ${raw}`);
  }
  return url.origin;
}

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // The e2e run builds into its own directory so it never overwrites a dev build.
  distDir: process.env.NEURAL_OBSERVATORY_WEB_DIST_DIR ?? ".next",
  poweredByHeader: false,
  transpilePackages: ["@neural-observatory/frontend-types"],
  async rewrites() {
    return [{ source: "/api/v1/:path*", destination: `${apiOrigin()}/api/v1/:path*` }];
  },
};

export default nextConfig;
