import { defineConfig } from 'vitest/config';

export default defineConfig({
  build: {
    // The Content-Security-Policy allows files only from the service itself, so no data: addresses.
    assetsInlineLimit: 0,
    chunkSizeWarningLimit: 1000, // most of it is Milkdown, and it is loaded once
  },
  server: {
    host: '127.0.0.1',
    port: 5177,
    strictPort: true,
    proxy: { '/api': 'http://127.0.0.1:8220' },
  },
  test: {
    include: ['tests/**/*.test.ts'],
  },
});
