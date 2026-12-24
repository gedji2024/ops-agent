import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const api = "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/demo": api, "/actions": api } },
  build: { assetsInlineLimit: 0 }, // the page policy (CSP) forbids inlined fonts
  test: { environment: "jsdom", globals: true },
});
