import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

// Keep the browser's Host header. The API refuses a cookie write whose Origin does not match it,
// and Vite's string shorthand would replace it with the target's.
const api = { target: "http://127.0.0.1:8000", changeOrigin: false };

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: { "/api": api, "/health": api, "/mcp": api },
  },
  build: {
    rollupOptions: {
      output: {
        // Libraries change far less often than the pages, so browsers can keep them cached.
        manualChunks: { vue: ["vue", "vue-router"], antd: ["ant-design-vue"] },
      },
    },
    chunkSizeWarningLimit: 1000,
  },
});
