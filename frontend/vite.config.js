import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// While developing, forward API calls to the FastAPI backend on port 8000.
const api = { target: "http://127.0.0.1:8000", changeOrigin: true };

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/resume": api,
      "/session": api,
      "/options": api,
      "/transcribe": api,
      "/health": api,
    },
  },
});
