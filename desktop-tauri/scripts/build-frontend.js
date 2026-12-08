/**
 * 构建前端：在 frontend 目录执行 vite build
 * 产物由 Tauri bundle.resources 复制到 resources/frontend_dist
 */
const { execSync } = require('child_process')
const path = require('path')
const fs = require('fs')

const frontendDir = path.join(__dirname, '..', '..', 'frontend')

console.log('[build:frontend] 目录:', frontendDir)

if (!fs.existsSync(path.join(frontendDir, 'package.json'))) {
  console.error('[build:frontend] 未找到 frontend/package.json')
  process.exit(1)
}

if (!fs.existsSync(path.join(frontendDir, 'node_modules'))) {
  console.log('[build:frontend] 安装依赖（首次可能较久）...')
  execSync('npm install', { cwd: frontendDir, stdio: 'inherit', shell: true })
}

console.log('[build:frontend] 执行 vite build ...')
execSync('npm run build', { cwd: frontendDir, stdio: 'inherit', shell: true })

const distIndex = path.join(frontendDir, 'dist', 'index.html')
if (!fs.existsSync(distIndex)) {
  console.error('[build:frontend] 构建失败：未找到 dist/index.html')
  process.exit(1)
}

let size = 0
const walk = (d) => {
  for (const f of fs.readdirSync(d, { withFileTypes: true })) {
    const p = path.join(d, f.name)
    if (f.isDirectory()) walk(p)
    else size += fs.statSync(p).size
  }
}
walk(path.join(frontendDir, 'dist'))

console.log(`[build:frontend] 完成，dist 共 ${(size / 1024 / 1024).toFixed(2)} MB`)
