import type { NextConfig } from "next";

const nextConfig: NextConfig = {
    cacheComponents: true,
    serverExternalPackages: ["@strands-agents/sdk", "@composio/core"],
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
