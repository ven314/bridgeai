/**
 * 构建后端：用 PyInstaller 把 FastAPI 应用打成可执行程序
 *
 * 产物：backend/dist/bridge-backend/bridge-backend.exe
 * Tauri bundle.resources 会把整个 dist/bridge-backend/ 复制到 resources/backend/
 */
const { execSync, spawnSync } = require('child_process')
const path = require('path')
const fs = require('fs')

const backendDir = path.join(__dirname, '..', '..', 'backend')

console.log('[build:backend] 目录:', backendDir)

if (!fs.existsSync(path.join(backendDir, 'app', 'main.py'))) {
  console.error('[build:backend] 未找到 backend/app/main.py')
  process.exit(1)
}

// ── 确保 PyInstaller 可用 ──────────────────────────────────
const probe = spawnSync('python', ['-c', 'import PyInstaller;print(PyInstaller.__version__)'], {
  encoding: 'utf8',
})
if (probe.status !== 0) {
  console.log('[build:backend] 安装 PyInstaller ...')
  try {
    execSync('python -m pip install pyinstaller', { stdio: 'inherit', shell: true })
  } catch {
    console.error('[build:backend] PyInstaller 安装失败，请手动执行：python -m pip install pyinstaller')
    process.exit(1)
  }
} else {
  console.log('[build:backend] PyInstaller', probe.stdout.trim())
}

// ── 清理旧产物 ─────────────────────────────────────────────
for (const d of ['build', 'dist']) {
  const p = path.join(backendDir, d)
  if (fs.existsSync(p)) {
    console.log(`[build:backend] 清理 ${d}/`)
    fs.rmSync(p, { recursive: true, force: true })
  }
}
const oldSpec = path.join(backendDir, 'bridge-backend.spec')
if (fs.existsSync(oldSpec)) fs.rmSync(oldSpec, { force: true })

// ── 生成入口脚本 ───────────────────────────────────────────
const entryFile = path.join(backendDir, '_desktop_entry.py')
fs.writeFileSync(
  entryFile,
  `# 自动生成（构建时创建，构建后删除）：桌面版后端入口
import os
import sys

if getattr(sys, "frozen", False):
    sys.path.insert(0, sys._MEIPASS)
    os.chdir(sys._MEIPASS)

import uvicorn
from app.main import app

if __name__ == "__main__":
    port = int(os.environ.get("BRIDGE_PORT", "8118"))
    host = os.environ.get("BRIDGE_HOST", "127.0.0.1")
    uvicorn.run(app, host=host, port=port, log_level="warning")
`,
  'utf8'
)

// ── PyInstaller 参数 ───────────────────────────────────────
const sep = path.delimiter === ';' ? ';' : ':'
const hidden = [
  'uvicorn.logging',
  'uvicorn.loops.auto',
  'uvicorn.loops.asyncio',
  'uvicorn.protocols.http.auto',
  'uvicorn.protocols.http.h11_impl',
  'uvicorn.protocols.websockets.auto',
  'uvicorn.lifespan.on',
  'uvicorn.lifespan.off',
  'pydantic',
  'pydantic_settings',
  'app.api.design',
  'app.api.analysis',
  'app.api.optimize',
  'app.api.report',
  'app.api.advanced',
  'app.api.drawings',
  'app.services.analysis.static_analysis',
  'app.services.analysis.capacity_check',
  'app.services.analysis.wind_analysis',
  'app.services.analysis.seismic_analysis',
  'app.services.analysis.creep_shrinkage',
  'app.services.analysis.prestress',
  'app.services.analysis.staged_construction',
  'app.services.analysis.construction_stage',
  'app.services.ai.recommender',
  'app.services.optimization.optimizer',
  'app.services.optimization.reliability_optimizer',
  'app.services.optimization.pareto',
  'app.services.optimization.economic_beta',
  'app.services.report_service',
  'app.services.calculation_book',
  'app.services.reliability.bridge_reliability',
  'app.services.reliability.form_solver',
  'app.services.benchmarks',
  'app.services.benchmark_runner',
  'app.services.scheme_compare',
  'app.services.lifecycle',
  // 施工图与 PDF 导出（新增功能，必须显式声明）
  'app.services.drafting.base',
  'app.services.drafting.elevation',
  'app.services.drafting.cross_section',
  'app.services.drafting.rebar_drawing',
  'app.services.drafting.svg_pdf',
  'app.services.drafting.drawing_set',
  'app.data.standards.parameters',
  // PDF 依赖（reportlab 内部动态导入较多，需手工列出）
  'reportlab',
  'reportlab.pdfgen',
  'reportlab.pdfgen.canvas',
  'reportlab.pdfgen.textobject',
  'reportlab.lib',
  'reportlab.lib.colors',
  'reportlab.lib.units',
  'reportlab.lib.pagesizes',
  'reportlab.pdfbase',
  'reportlab.pdfbase.pdfmetrics',
  'reportlab.pdfbase.cidfonts',
  'reportlab.pdfbase._cidfontdata',
  'reportlab.pdfbase.ttfonts',
  'reportlab.graphics',
  'reportlab.rl_config',
  'pypdf',
  'PIL',
  'PIL.Image',
  'PIL.ImageDraw',
  'PIL._imaging',
]

const args = [
  '-m', 'PyInstaller',
  '--noconfirm', '--clean',
  '--name', 'bridge-backend',
  '--onedir',
  '--console',
  '--paths', `"${backendDir}"`,
  '--add-data', `"app${sep}app"`,
  '--distpath', `"${path.join(backendDir, 'dist')}"`,
  '--workpath', `"${path.join(backendDir, 'build')}"`,
  '--specpath', `"${backendDir}"`,
]
for (const h of hidden) args.push('--hidden-import', h)

// 排除未使用的大体积科学计算/图像/办公库
//
// 注意：不能排除 PIL / Pillow
// ─────────────────────────────────
// PDF 导出（reportlab）依赖 PIL。早期为减小体积曾排除 PIL，
// 导致调用 /api/drawings/pdf 时报 ModuleNotFoundError: No module named 'PIL'。
// 后端体积因此从 8.5MB 增至 12.9MB，但施工图 PDF 功能必需。
const excludes = [
  'numpy', 'scipy', 'pandas', 'matplotlib',
  'tkinter', 'PyQt5', 'PyQt6', 'PySide2', 'PySide6',
  'IPython', 'jupyter', 'notebook',
  'pytest', 'unittest', 'doctest',
  'setuptools', 'pip', 'wheel',
  'sqlite3', 'test', 'distutils',
]
for (const e of excludes) args.push('--exclude-module', e)

args.push(`"${entryFile}"`)

console.log('[build:backend] 执行 PyInstaller（首次约 1-3 分钟）...')
try {
  execSync(`python ${args.join(' ')}`, { cwd: backendDir, stdio: 'inherit', shell: true })
} catch (e) {
  console.error('[build:backend] PyInstaller 失败')
  fs.rmSync(entryFile, { force: true })
  process.exit(1)
}

// ── 校验产物 ───────────────────────────────────────────────
const exeName = process.platform === 'win32' ? 'bridge-backend.exe' : 'bridge-backend'
const exePath = path.join(backendDir, 'dist', 'bridge-backend', exeName)
if (!fs.existsSync(exePath)) {
  console.error('[build:backend] 未找到产物:', exePath)
  fs.rmSync(entryFile, { force: true })
  process.exit(1)
}

const mb = (fs.statSync(exePath).size / 1024 / 1024).toFixed(1)
console.log(`[build:backend] 产物: ${exePath} (${mb} MB)`)

fs.rmSync(entryFile, { force: true })
console.log('[build:backend] 完成')
