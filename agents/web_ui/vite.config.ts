import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const recordServiceBaseUrl =
  process.env.RECORD_SERVICE_BASE_URL ?? "http://127.0.0.1:8090";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 8091,
    proxy: {
      "/api": {
        target: recordServiceBaseUrl,
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
});
