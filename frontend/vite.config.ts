import { readFileSync } from "node:fs";
import { defineConfig } from "vite";

const version = readFileSync(
  new URL("../VERSION", import.meta.url),
  "utf8",
).trim();
export default defineConfig({
  define: { __RIVER_VERSION__: JSON.stringify(version) },
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: { "/api": { target: "http://127.0.0.1:8765", ws: true } },
  },
  build: { manifest: true, chunkSizeWarningLimit: 950 },
});
