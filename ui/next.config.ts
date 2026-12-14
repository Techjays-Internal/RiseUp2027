import type { NextConfig } from 'next';

const config: NextConfig = {
  // Local tool: the server reads ../evals and ../runs and starts the CLI. Bind to 127.0.0.1 (see package.json scripts).
  poweredByHeader: false,
  outputFileTracingRoot: process.cwd(),
};
export default config;
