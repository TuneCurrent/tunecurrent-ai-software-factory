import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwind from "@tailwindcss/vite";
import { fileURLToPath } from "node:url";
const port = Number(process.env.FACTORY_API_PORT ?? 8000);
if (!Number.isInteger(port) || port < 1 || port > 65535)
  throw new Error("Invalid API port");
export default defineConfig({
  plugins: [react(), tailwind()],
  server: {
    proxy: {
      "^/api/ledger/(performance|evaluations|tasks|alerts|traces|approvals|deployments|observability|metrics|artifacts(/[a-f0-9-]{36})?|github|events|candidates)([?].*)?$":
        "http://127.0.0.1:" + port,
      "^/api/workflows(/report|/[a-fA-F0-9-]{36}(/operations|/timeline)?)?([?].*)?$":
        "http://127.0.0.1:" + port,
      "^/api/(reviews(/[a-fA-F0-9-]{36})?|patches/[a-fA-F0-9-]{36}/(review-summary|diff|test-evidence))([?].*)?$":
        "http://127.0.0.1:" + port,
      "^/(healthz|readyz|api/system/model-status)$": "http://127.0.0.1:" + port,
    },
  },
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
});
