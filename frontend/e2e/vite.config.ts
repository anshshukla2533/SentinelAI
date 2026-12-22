import { fileURLToPath } from 'node:url';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

/** Builds the real app with Clerk replaced, into e2e/dist so that it never mixes with a real build. */
export default defineConfig({
  root: fileURLToPath(new URL('..', import.meta.url)),
  plugins: [react()],
  resolve: { alias: { '@clerk/clerk-react': fileURLToPath(new URL('./clerk.tsx', import.meta.url)) } },
  define: {
    'import.meta.env.VITE_CLERK_PUBLISHABLE_KEY': '"e2e"',
    'import.meta.env.VITE_API_BASE_URL': '"http://127.0.0.1:8100"',
  },
  build: { outDir: 'e2e/dist', emptyOutDir: true },
  preview: { port: 3100, strictPort: true },
});
