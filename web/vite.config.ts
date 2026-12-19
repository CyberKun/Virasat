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

export default defineConfig(({mode, command}) => ({
  // Serve the mark during development. The static export copies only the
  // approved files via prepare-public.py, excluding the full recording.
  publicDir: mode === "pages" && command === "build" ? false : "public",
  plugins: [react()],
  server: { host: "127.0.0.1", port: 5173, proxy: { "/api": api } },
  preview: { host: "127.0.0.1", port: 4173, proxy: { "/api": api } },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
} as import("vite").UserConfig));
