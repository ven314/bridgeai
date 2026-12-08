import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'path'

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    port: 3000,
    strictPort: true,
    watch: {
      // Atomic file edits create short-lived locked directories on Windows.
      ignored: ['**/*.tmpdir/**', '**/*.tmp'],
    },
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
  build: {
    // 代码分割：把重型依赖拆成独立 chunk，按需加载
    rollupOptions: {
      output: {
        manualChunks: {
          // 三维渲染（React Three Fiber + Three.js）
          'vendor-three': ['three', '@react-three/fiber', '@react-three/drei'],
          // 图表（ECharts）
          'vendor-echarts': ['echarts', 'echarts-for-react'],
          // UI 组件库
          'vendor-antd': ['antd', '@ant-design/icons'],
          // React 核心
          'vendor-react': ['react', 'react-dom', 'react-router-dom'],
        },
      },
    },
    chunkSizeWarningLimit: 800,
  },
})
