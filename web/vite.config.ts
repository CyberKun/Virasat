/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The local API (server.py) processes uploads synchronously and can take
// minutes, so the proxy must not impose its own short timeout.
const api = {
  target: "http://127.0.0.1:8765",
  changeOrigin: false,
  timeout: 0,
  proxyTimeout: 0,
};

export default defineConfig({
  // Keep the Python benchmark fixture in public/ outside Vite's served assets.
  publicDir: "static",
  plugins: [react()],
  server: { host: "127.0.0.1", port: 5173, proxy: { "/api": api } },
  preview: { host: "127.0.0.1", port: 4173, proxy: { "/api": api } },
  test: {
    // Bound jsdom concurrency on development machines running local models.
    maxWorkers: 3,
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
} as import("vite").UserConfig);
