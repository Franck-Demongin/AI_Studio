import { fileURLToPath } from 'node:url';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// Vite root = ce dossier (ressource du paquet `ai_studio.thering.console.web`,
// embarquée dans le wheel via `source-include`). Le build va dans `dist/`,
// ignoré par Git et servi par FastAPI (chemin résolu depuis `__file__`).
const root = fileURLToPath(new URL('.', import.meta.url));

export default defineConfig({
  root,
  plugins: [react()],
  server: {
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
  build: { outDir: 'dist', emptyOutDir: true },
  test: { environment: 'jsdom' },
});
