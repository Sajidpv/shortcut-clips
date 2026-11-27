import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  distDir: process.env.NEXT_DIST_DIR || ".next",
  devIndicators: { position: "bottom-right" },
  // /api/* is proxied to the worker; AI tests and some calls can exceed the 30 s default and surface as a 500.
  experimental: { proxyTimeout: 10 * 60 * 1000 },
  async rewrites() {
    // WORKER_URL is read at build/start time (run.sh --port-worker sets it); default matches ./run.sh.
    const worker = (process.env.WORKER_URL || "http://127.0.0.1:8787").replace(/\/$/, "");
    return [{ source: "/api/:path*", destination: `${worker}/:path*` }];
  },
  turbopack: {
    rules: {
      "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" },
    },
  },
};

export default nextConfig;
