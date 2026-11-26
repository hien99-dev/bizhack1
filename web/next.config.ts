import type { NextConfig } from "next"

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  // Keep the dev indicator clear of the sidebar footer (toasts sit above it on the right).
  devIndicators: { position: "bottom-right" },
  // Extra hosts allowed to reach `next dev` (comma-separated), e.g. a remote dev box. Set in .env.local.
  allowedDevOrigins: (process.env.ALLOWED_DEV_ORIGINS ?? "").split(",").map((s) => s.trim()).filter(Boolean),
  // The postgres driver stays a plain Node require on the server (no bundling of its optional deps).
  serverExternalPackages: ["postgres"],
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  // Real HTTP redirects (a redirect() inside a streamed layout would only redirect client-side).
  async redirects() {
    return [
      { source: "/", destination: "/campaigns", permanent: false },
      { source: "/settings", destination: "/settings/providers", permanent: false },
    ]
  },
}

export default nextConfig
