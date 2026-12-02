import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";

// Local development only: `npm run dev` forwards /api to the gateway (GATEWAY_URL, default
// http://localhost:8000), the same path an Ingress routes in the cluster.
export default defineConfig(({ mode }) => {
  const gateway = loadEnv(mode, ".", "").GATEWAY_URL || "http://localhost:8000";
  return {
    plugins: [react()],
    server: {
      proxy: {
        "/api": {
          target: gateway,
          changeOrigin: true,
          rewrite: (path: string) => path.replace(/^\/api/, ""),
        },
      },
    },
    test: { environment: "jsdom", globals: true },
  };
});
