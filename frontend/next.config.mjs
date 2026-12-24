import { fileURLToPath } from "node:url";

export default {
  outputFileTracingRoot: fileURLToPath(new URL(".", import.meta.url)),
  async rewrites() {
    return [
      {
        source: "/support-api/:path*",
        destination: "http://127.0.0.1:8100/:path*",
      },
    ];
  },
  experimental: { cpus: 2, useTypeScriptCli: false },
};
