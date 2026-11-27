import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The Python API (uvicorn api.server:app --port 8008) serves /api; Vite proxies to it in dev.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": "http://localhost:8008" },
  },
});
