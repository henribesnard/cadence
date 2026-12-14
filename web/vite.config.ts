import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

/**
 * Branchée sur l'API (`VITE_API_URL=/api`), l'interface appelle l'API sous `/api` sur sa propre
 * origine : en développement et en aperçu, Vite relaie ces appels (flux SSE compris) vers
 * `CADENCE_API_CIBLE` (http://127.0.0.1:8000 par défaut) en retirant le préfixe ; l'API est
 * servie avec la racine `/api` (uvicorn `root_path`) pour construire ses propres adresses. Même
 * origine : le cookie de session et la protection CSRF de l'API fonctionnent sans CORS.
 */
const relaisApi = {
  "/api": {
    target: process.env.CADENCE_API_CIBLE ?? "http://127.0.0.1:8000",
    changeOrigin: false,
    rewrite: (chemin: string) => chemin.replace(/^\/api/, ""),
  },
};

// BASE permet de servir les maquettes sous un sous-chemin (aperçu statique) ; « / » par défaut.
export default defineConfig({
  server: { proxy: relaisApi },
  preview: { proxy: relaisApi },
  base: process.env.BASE ?? "/",
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { "@": path.resolve(import.meta.dirname, "src") },
  },
  build: {
    chunkSizeWarningLimit: 1500,
  },
});
