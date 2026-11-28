import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// /api is proxied to the FastAPI service (docker: http://api:8000; local: http://localhost:8000).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": { target: process.env.VITE_API_PROXY ?? "http://localhost:8000", changeOrigin: true } },
  },
});
