import tailwind from "@tailwindcss/vite";
import { defineConfig } from "vite";

const port = process.env.OCN_API_PORT ?? "8000";
if (!/^[1-9]\d{0,4}$/.test(port) || Number(port) > 65535) {
  throw new Error("Port OCN_API_PORT invalide");
}

export default defineConfig({
  plugins: [tailwind()],
  server: { proxy: { "/api": `http://127.0.0.1:${port}` } },
});
