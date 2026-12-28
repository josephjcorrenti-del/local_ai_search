import { defineConfig } from "vite";

export default defineConfig({
  base: "/search/",
  // `npm run dev` with `local-ai-search serve` running on its default port.
  server: {
    proxy: { "/api": "http://127.0.0.1:8765" }
  },
  build: {
    outDir: "dist",
    emptyOutDir: true
  }
});
