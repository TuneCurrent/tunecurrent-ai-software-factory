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
      "^/(healthz|readyz|api/system/model-status)$": "http://127.0.0.1:" + port,
    },
  },
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
});
