import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// During development, proxy API calls to the FastAPI backend so the SPA and API
// share an origin (no CORS friction). In production the built assets are served
// behind the same gateway / VITE_API_URL points at the API directly.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": "http://localhost:8000",
      "/health": "http://localhost:8000",
      "/ready": "http://localhost:8000",
    },
  },
});
