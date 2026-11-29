import type { NextConfig } from "next";

// No node_modules in this folder. Next/Turbopack find the repo-root package-lock.json,
// treat the repo root as the workspace root, and resolve every package from there.
const nextConfig: NextConfig = {
  reactStrictMode: true,
  // next dev would drop its own agent-rules markdown into every week folder; we keep one at the repo root
  agentRules: false,
  // test boots use .next-smoke so RUN_TESTS works while RUN_ME's dev server (.next) is open;
  // next 16 refuses two dev servers on one build folder
  distDir: process.env.DF_NEXT_DIST_DIR || ".next",
};

export default nextConfig;
