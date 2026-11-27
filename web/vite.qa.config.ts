// The QA dashboard (specs/016-qa-dashboard): its own bundle in dist-qa, built from web/qa with the web view's
// components and lockfile, deployed as a separate app (infra/qa).
import path from "node:path"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

export default defineConfig({
  root: path.resolve(import.meta.dirname, "qa"),
  publicDir: path.resolve(import.meta.dirname, "public"),
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": path.resolve(import.meta.dirname, "src") } },
  build: { outDir: path.resolve(import.meta.dirname, "dist-qa"), emptyOutDir: true },
})
