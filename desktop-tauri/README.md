# BridgeAI 桌面版（Tauri）

把 BridgeAI 打包成 Windows 桌面应用：双击即用，无需安装 Python 或 Node.js，无需手动启服务。

## 成品

- **最新安装包**：[BridgeAI 1.0.1](<src-tauri/target/release/bundle/nsis/BridgeAI 桥梁智能设计_1.0.1_x64-setup.exe>)，本轮更新三维展示，未修改工程计算算法。

### 1.0.1 三维方案展示

- 建筑模型式河岸底座与摄影棚环境；暖白混凝土、灰色铺装和柔和金属高光。
- 箱梁带孔截面、T/I 多梁、钢桁架斜杆、精确连接的拉索、塔顶分段连续主缆、双拱肋。
- 实材/白模、车辆尺度、参考网格、自动环绕、全屏及四种视角。
- 根据实际模型包络（含桥塔）和窗口宽高比自动构图，空闲按需渲染。
- **边界**：这是概念示意。缺省塔位、塔高、索径、路缘和地形假设在界面列明；不代表结构验算或工程可行性。
- 验证：前端目录运行 `node tests/verify-bridge-geometry.cjs`；`python visual_check_3d.py` 为带 API mock 的浏览器交互测试（需本机 Playwright 和 3000 端口前端）。
- **绿色版**：`src-tauri/target/release/` 整个目录（主程序 + `backend/` + `frontend_dist/`）

装机后从开始菜单或桌面快捷方式启动，卸载走系统「应用和功能」。

## 架构

```
BridgeAI.exe (Tauri / Rust, ~4 MB)
  ├─ 启动时 spawn → backend/bridge-backend.exe (Python, PyInstaller 打包)
  │                   FastAPI 监听 127.0.0.1:8118
  │                   同时托管 frontend_dist/ 静态文件（单端口）
  ├─ 等待 /health 就绪 → WebView2 加载 http://127.0.0.1:8118/
  └─ 退出时 taskkill 后端进程树，无残留
```

**为什么用单端口**：前端由后端托管，避免桌面版还要跑两个服务、处理跨域。

**为什么用 WebView2**：Windows 10/11 内置，安装包不用捆绑 Chromium，体积从 Electron 的 ~150 MB 降到 19.84 MB。

## 前置条件（仅构建时需要，用户装机不需要）

| 依赖 | 用途 | 检查命令 |
|------|------|---------|
| Rust (MSVC) | 编译 Tauri | `rustc --version` |
| VS C++ 生成工具 | Rust 链接器 | 装 Visual Studio 时勾选「C++ 桌面开发」 |
| Windows SDK | 同上 | 随 VS 安装 |
| Node.js 18+ | 前端构建 + Tauri CLI | `node --version` |
| Python 3.9+ | 后端构建 | `python --version` |
| PyInstaller | 打包后端 | `python -c "import PyInstaller"` |

WebView2 运行时 Win10/11 已内置；老系统可从微软官网装 Evergreen Runtime。

## 构建

```bash
cd desktop-tauri

# 首次
npm install

# 一键构建（前端 → 后端 → 安装包）
npm run dist
```

分步执行：

```bash
npm run build:frontend   # vite build → frontend/dist
npm run build:backend    # PyInstaller → backend/dist/bridge-backend/
npm run dist             # tauri build → NSIS 安装包
```

开发调试（热重载）：

```bash
npm run dev
```

## 目录结构

```
desktop-tauri/
├── package.json                # 构建脚本与 Tauri CLI
├── scripts/
│   ├── build-frontend.js       # 构建前端
│   └── build-backend.js        # PyInstaller 打包后端
└── src-tauri/
    ├── Cargo.toml
    ├── tauri.conf.json         # 窗口、图标、bundle 资源
    ├── build.rs
    ├── icons/                  # 多尺寸图标（含 icon.ico）
    ├── dist-stub/              # 构建占位（真实页面由后端托管）
    └── src/main.rs             # 主进程：拉起/等待/清理 Python 后端
```

## 关键实现说明

### 端口选择

固定 `8118`，避开开发用的 `8000`（后端）和 `3000`（Vite），避免和开发环境互相抢端口。

### 后端定位逻辑（`resolve_backend`）

1. 打包模式：`<exe 同级>/backend/bridge-backend.exe`
2. 开发模式：回退到 `python -m uvicorn app.main:app`
3. 都找不到 → 报错退出，不静默白屏

### 进程清理

退出时先用 `taskkill /pid <pid> /f /t` 杀进程树（uvicorn 可能派生子进程），再 `kill + wait` 兜底。实测关闭窗口后主进程与后端均退出、8118 端口释放。

### 体积优化

初次打包后端目录 **100.6 MB**，经排查 `libopenblas`（36.4 MB）占大头，原因是 `static_analysis.py` 里有一行未使用的 `import numpy as np`，连带把整个 numpy/scipy 拖了进来。删除该 import 并在 PyInstaller 加 `--exclude-module` 后降到 **43.8 MB**，安装包 **19.84 MB**。

## 打包体积参考

| 项目 | 体积 |
|------|------|
| 主程序（Tauri/Rust） | 4.24 MB |
| 后端（Python + 依赖） | 43.8 MB（压缩后计入安装包） |
| 前端静态资源 | 3.1 MB |
| **NSIS 安装包** | **19.84 MB** |

## 自动更新

### 机制

应用启动 4 秒后异步检查更新（不阻塞界面）：

```
启动 → 创建窗口 → 等待 4s → GET {endpoints}/latest.json
                                    ↓
                         有新版本？ → 原生对话框「立即更新 / 稍后」
                                    ↓ 立即更新
                         下载 → 验签 → 安装 → 自动重启
```

无更新或网络不通时**静默跳过**，不打扰离线用户。

### 签名密钥

更新包用 minisign 签名，防止被篡改。密钥已生成在 `~/.tauri/`：

- 私钥：`bridgeai-updater.key`（**切勿泄露或丢失，否则无法发布更新**）
- 公钥：已写入 `tauri.conf.json` 的 `plugins.updater.pubkey`

打包时通过环境变量传入私钥：

```bash
set TAURI_SIGNING_PRIVATE_KEY=%USERPROFILE%\.tauri\bridgeai-updater.key
set TAURI_SIGNING_PRIVATE_KEY_PASSWORD=
npm run dist
```

产物会多出 `*.exe.sig` 签名文件。

### 发布流程

```bash
# 1. 改版本号（两处需一致）
#    package.json / tauri.conf.json 的 version

# 2. 打包
npm run dist

# 3. 生成更新清单
node scripts/gen-update-manifest.js 1.0.1 https://你的域名/updates

# 4. 上传三样东西到服务器 updates/ 目录
#    - latest.json
#    - BridgeAI_1.0.1_x64-setup.exe（从带中文名的安装包改名）
#    - 签名已内嵌在 latest.json 里，.sig 不用单独传
```

### 配置更新服务器地址

改 `tauri.conf.json`：

```json
"plugins": {
  "updater": {
    "endpoints": ["https://你的域名/updates/latest.json"]
  }
}
```

**本地测试更新**：把 `endpoints` 指向本地 HTTP 服务（如 `http://127.0.0.1:9000/latest.json`），把 `latest.json` 和安装包放该目录，用 `python -m http.server 9000` 起服务即可。

## 代码签名（需自购证书）

目前安装包**未做代码签名**，这意味着：

1. Windows SmartScreen 会提示「未知发布者」
2. 用户需点「更多信息 → 仍要运行」

**要彻底消除提示，必须购买代码签名证书**（约 ¥2000-4000/年，DigiCert / Sectigo / 沃通等 CA 签发 OV 或 EV 证书）。这是纯商业行为，无法通过技术手段绕过。

买到证书后，在 `tauri.conf.json` 配置：

```json
"bundle": {
  "windows": {
    "certificateThumbprint": "证书指纹",
    "digestAlgorithm": "sha256",
    "timestampUrl": "http://timestamp.digicert.com"
  }
}
```

或使用云签名服务（如 Azure Trusted Signing）。签名后 SmartScreen 提示会消失，且用户能在「属性 → 数字签名」里看到发布者信息。

## 常见问题

**Q：安装包下载 NSIS 失败？**
构建时需要联网下载 NSIS 工具链（`tauri-apps/binary-releases`）。网络受限时可设镜像：

```bash
set TAURI_BUNDLER_NSIS_MIRROR=https://npmmirror.com/mirrors/nsis/
```

**Q：cargo 依赖下载慢？**
已在 `~/.cargo/config.toml` 配置 rsproxy 镜像。若换机器，重新配置：

```toml
[source.crates-io]
replace-with = 'rsproxy-sparse'
[source.rsproxy-sparse]
registry = "sparse+https://rsproxy.cn/index/"
```

**Q：启动报「计算服务启动超时」？**
1. 检查 8118 端口是否被占用：`netstat -ano | findstr 8118`
2. 手动运行 `backend/bridge-backend.exe` 看报错输出

**Q：想改端口？**
改 `src/main.rs` 的 `BACKEND_PORT` 常量，重新构建。

**Q：能不能做成不装直接用的绿色版？**
可以，`src-tauri/target/release/` 整个目录拷走即可（主程序 + backend + frontend_dist 三者同级）。
