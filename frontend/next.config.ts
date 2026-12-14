import type { NextConfig } from "next";

// The browser only talks to Next.js; /api/* is proxied to Django inside the Docker network.
const BACKEND_URL = process.env.BACKEND_URL ?? "http://backend:8000";

const nextConfig: NextConfig = {
  output: "standalone",
  cacheComponents: true,
  partialPrefetching: true,
  skipTrailingSlashRedirect: true, // Django URLs end in "/"
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    // Rewrites stream bodies straight to Django (no proxy.ts buffering), so 10 MB uploads pass;
    // Django enforces the real limit.
    return [
      { source: "/api/:path*/", destination: `${BACKEND_URL}/api/:path*/` },
      { source: "/media/:path*", destination: `${BACKEND_URL}/media/:path*` },
    ];
  },
};

export default nextConfig;
