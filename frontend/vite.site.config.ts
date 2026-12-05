import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig, type Plugin } from 'vite'

// The public website on the bare domain (homepage, privacy policy): plain HTML pages with the
// app's theme and fonts, no JavaScript. Built to dist-site/ and served by Caddy (Caddyfile).
// %VITE_APP_URL% in the pages is the address of the app itself.
process.env.VITE_APP_URL ??= 'https://app.mojenajemne.cz'

const root = path.resolve(import.meta.dirname, 'site')

// The privacy policy names the operator; a page with an unfilled [DOPLNIT: …] must not go live.
// SITE_DRAFT=1 allows it for a local preview.
const noPlaceholders: Plugin = {
  name: 'no-placeholders',
  apply: 'build',
  transformIndexHtml(html, ctx) {
    if (html.includes('[DOPLNIT') && !process.env.SITE_DRAFT)
      throw new Error(`${path.relative(root, ctx.filename)} still contains [DOPLNIT: …]`)
  },
}

export default defineConfig({
  root,
  publicDir: path.resolve(import.meta.dirname, 'public'),
  plugins: [tailwindcss(), noPlaceholders],
  cacheDir: 'node_modules/.vite-site',
  server: { port: 5175 },
  build: {
    outDir: path.resolve(import.meta.dirname, 'dist-site'),
    emptyOutDir: true,
    rollupOptions: {
      input: {
        home: path.join(root, 'index.html'),
        privacy: path.join(root, 'ochrana-osobnich-udaju/index.html'),
        notFound: path.join(root, '404.html'),
      },
    },
  },
})
