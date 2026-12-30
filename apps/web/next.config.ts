import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  cacheComponents: true,
  // The landing page arrives in phase 6 (Hallmark). Until then the root opens the studio.
  async redirects() {
    return [{source: '/', destination: '/projects', permanent: false}];
  },
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
