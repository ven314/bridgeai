/**
 * 生成 Tauri 自动更新清单 latest.json
 *
 * 用法：
 *   node scripts/gen-update-manifest.js [版本号] [下载基础URL]
 *
 * 示例：
 *   node scripts/gen-update-manifest.js 1.0.1 https://bridgeai.example.com/updates
 *
 * 产物：src-tauri/target/release/bundle/nsis/latest.json
 * 把 latest.json + setup.exe + .sig 一起上传到服务器的 updates/ 目录即可。
 */
const fs = require('fs')
const path = require('path')

const version = process.argv[2] || require('../src-tauri/tauri.conf.json').version
const baseUrl = (process.argv[3] || 'https://bridgeai.example.com/updates').replace(/\/$/, '')

const nsisDir = path.join(__dirname, '..', 'src-tauri', 'target', 'release', 'bundle', 'nsis')

if (!fs.existsSync(nsisDir)) {
  console.error('[manifest] 未找到打包目录:', nsisDir)
  console.error('[manifest] 请先执行: npm run dist')
  process.exit(1)
}

// ── 定位安装包与签名 ───────────────────────────────────────
const files = fs.readdirSync(nsisDir)
// Several releases can coexist: never attach an older installer's signature.
const setup = files.find((f) => f.endsWith(`_${version}_x64-setup.exe`))
const sigFile = setup && files.includes(`${setup}.sig`) ? `${setup}.sig` : undefined

if (!setup) {
  console.error('[manifest] 未找到 setup.exe')
  process.exit(1)
}
if (!sigFile) {
  console.error('[manifest] 未找到 .sig 签名文件')
  console.error('[manifest] 请在打包时设置签名环境变量：')
  console.error('  set TAURI_SIGNING_PRIVATE_KEY=<私钥内容或路径>')
  console.error('  set TAURI_SIGNING_PRIVATE_KEY_PASSWORD=<密码>')
  process.exit(1)
}

const signature = fs.readFileSync(path.join(nsisDir, sigFile), 'utf8').trim()

// 下载文件名用 ASCII，避免 URL 编码问题
const downloadName = `BridgeAI_${version}_x64-setup.exe`

const manifest = {
  version,
  notes: `BridgeAI v${version}\n\n包含功能改进与问题修复。`,
  pub_date: new Date().toISOString(),
  platforms: {
    'windows-x86_64': {
      signature,
      url: `${baseUrl}/${downloadName}`,
    },
  },
}

const outFile = path.join(nsisDir, 'latest.json')
fs.writeFileSync(outFile, JSON.stringify(manifest, null, 2), 'utf8')

console.log('[manifest] 已生成:', outFile)
console.log('[manifest] 版本:', version)
console.log('[manifest] 签名长度:', signature.length, '字符')
console.log('')
console.log('[manifest] 上传清单：')
console.log(`  1. ${setup}`)
console.log(`     → 重命名为 ${downloadName} 后上传`)
console.log(`  2. latest.json`)
console.log(`  都放到: ${baseUrl}/`)
console.log('')
console.log('[manifest] 提示：修改下载文件名后，记得同步更新 tauri.conf.json 的')
console.log('          app.version 与 endpoints 地址。')
