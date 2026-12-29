import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Dev: React chạy cổng 5173, mọi request /api được proxy sang Flask (cổng 5000)
// nên frontend luôn gọi đường dẫn tương đối /api/v1, không hard-code host backend.
// Build: chia chunk theo vendor để trình duyệt cache dài hạn phần thư viện,
// trang nào dùng thư viện nào mới tải chunk đó (code-splitting theo route ở router.jsx).
// BuildId = commit đang deploy (Vercel/GitHub cấp qua env). App so với
// /version.json để báo "có bản mới" nhẹ nhàng (xem components/UpdateNotice.jsx).
const buildId = process.env.VERCEL_GIT_COMMIT_SHA || process.env.GITHUB_SHA || 'dev';

export default defineConfig({
  define: {
    __BUILD_ID__: JSON.stringify(buildId),
  },
  plugins: [
    react(),
    {
      name: 'kora-version-json',
      apply: 'build',
      generateBundle() {
        this.emitFile({
          type: 'asset',
          fileName: 'version.json',
          source: JSON.stringify({ buildId, builtAt: new Date().toISOString() }),
        });
      },
    },
  ],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://localhost:5000',
        changeOrigin: true,
      },
    },
  },
  preview: {
    port: 4173,
    proxy: {
      '/api': {
        target: 'http://localhost:5000',
        changeOrigin: true,
      },
    },
  },
  build: {
    target: 'es2020',
    sourcemap: false,
    chunkSizeWarningLimit: 600,
    rollupOptions: {
      output: {
        manualChunks: {
          'vendor-react': ['react', 'react-dom', 'react-router-dom'],
          'vendor-query': ['@tanstack/react-query'],
          'vendor-charts': ['recharts'],
          'vendor-http': ['axios'],
          // Tách shell Astryx + motion + icons ra chunk riêng: các chunk này
          // gần như không đổi giữa các lần deploy nên trình duyệt cache dài
          // hạn, lần sau chỉ tải lại chunk app nhỏ (index) thay vì cả 945KB.
          'vendor-astryx': [
            '@astryxdesign/core',
            '@astryxdesign/theme-neutral',
            '@stylexjs/stylex',
          ],
          'vendor-motion': ['motion'],
          'vendor-icons': ['lucide-react'],
        },
      },
    },
  },
});
