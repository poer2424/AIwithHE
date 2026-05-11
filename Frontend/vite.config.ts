import { defineConfig } from 'vite';

export default defineConfig({
  // node-seal은 Emscripten WASM 모듈이므로 Vite의 사전 번들링에서 제외하여
  // WASM 파일 로딩 경로가 깨지지 않도록 설정
  optimizeDeps: {
    exclude: ['node-seal'],
  },
  // 빌드 시 WASM 파일을 assets에 포함
  assetsInclude: ['**/*.wasm'],
  server: {
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
});
