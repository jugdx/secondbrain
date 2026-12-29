import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";

// In dev, /api is forwarded to a notes server: the local demo vault by default,
// or your own server with  BRAIN_API=http://your-server:8099 pnpm dev
const api = process.env["BRAIN_API"] ?? "http://127.0.0.1:8099";

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: "autoUpdate",
      includeAssets: ["favicon.svg", "apple-touch-icon.png"],
      workbox: {
        navigateFallbackDenylist: [/^\/api\//, /^\/healthz/],
        globPatterns: ["**/*.{js,css,html,svg,png,woff2,webmanifest}"],
        maximumFileSizeToCacheInBytes: 3 * 1024 * 1024,
      },
      manifest: {
        name: "Second brain",
        short_name: "Brain",
        description: "A private second brain: your notes as a network.",
        lang: "en",
        start_url: "/",
        display: "standalone",
        theme_color: "#0b0f17",
        background_color: "#0b0f17",
        icons: [
          { src: "/pwa-192x192.png", sizes: "192x192", type: "image/png" },
          { src: "/pwa-512x512.png", sizes: "512x512", type: "image/png", purpose: "any maskable" },
        ],
      },
    }),
  ],
  server: {
    port: 3000,
    host: true,
    proxy: { "/api": { target: api, changeOrigin: true } },
  },
  build: {
    chunkSizeWarningLimit: 900,
  },
});
