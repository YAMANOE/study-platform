import path from "node:path"
import tailwindcss from "@tailwindcss/vite"
import { tanstackRouter } from "@tanstack/router-plugin/vite"
import react from "@vitejs/plugin-react-swc"
import { defineConfig, loadEnv } from "vite"

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, import.meta.dirname, "")
  // The browser talks to one origin; /api goes to the backend, as in production.
  const proxy = { "/api": env.API_PROXY_TARGET || "http://localhost:8000" }

  const at = (file: string) => path.resolve(import.meta.dirname, file)
  // The book page's tests see exactly what MathLab is given.
  const double: Record<string, string> = mode.startsWith("double")
    ? { "@/components/mathlab": at("./tests/sheet-double.tsx") }
    : {}

  return {
    build: { outDir: "dist", emptyOutDir: true },
    resolve: { alias: { ...double, "@": at("./src") } },
    server: { proxy },
    preview: { proxy },
    plugins: [
      tanstackRouter({ target: "react", autoCodeSplitting: true }),
      react(),
      tailwindcss(),
    ],
  }
})
