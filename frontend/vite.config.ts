import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
import stylex from '@stylexjs/unplugin';

// The MindTrace FastAPI runs on 127.0.0.1:8010 (port 8000 is taken by other apps on this PC).
export default defineConfig({
  plugins: [stylex.vite(), react()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    proxy: {'/api': {target: 'http://127.0.0.1:8010', rewrite: p => p.replace(/^\/api/, '')}},
  },
});
