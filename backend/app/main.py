"""
桥梁智能设计 API 服务

两种运行模式：
1. 开发模式（默认）：仅提供 API，前端由 Vite dev server (端口 3000) 提供
2. 桌面模式：设置环境变量 BRIDGE_DESKTOP=1，同时托管前端静态文件，
   整个应用只需一个端口即可访问
"""
import os
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import design, analysis, optimize, report, construction, advanced, drawings, verification, substructure

# 桌面模式下由 Electron 主进程注入
DESKTOP_MODE = os.environ.get("BRIDGE_DESKTOP") == "1"

app = FastAPI(
    title="AI桥梁智能设计助手 API",
    description="桥梁工程智能设计与分析后端服务",
    version="1.0.0",
    # 桌面模式下关闭文档，避免暴露内部接口
    docs_url=None if DESKTOP_MODE else "/docs",
    redoc_url=None if DESKTOP_MODE else "/redoc",
)

# CORS：开发模式放开 localhost；桌面模式同源，无需跨域
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── API 路由（始终注册） ────────────────────────────────────
app.include_router(design.router, prefix="/api/design", tags=["design"])
app.include_router(analysis.router, prefix="/api/analysis", tags=["analysis"])
app.include_router(optimize.router, prefix="/api/optimize", tags=["optimization"])
app.include_router(report.router, prefix="/api/report", tags=["report"])
app.include_router(construction.router, prefix="/api/construction", tags=["construction"])
app.include_router(advanced.router, prefix="/api/advanced", tags=["advanced"])
app.include_router(drawings.router, prefix="/api/drawings", tags=["drawings"])
app.include_router(verification.router, prefix="/api/verification", tags=["verification"])
app.include_router(substructure.router, prefix="/api/substructure", tags=["substructure"])


@app.get("/health")
async def health_check():
    """健康检查（Electron 主进程用它判断后端是否就绪）"""
    return {"status": "healthy", "desktop": DESKTOP_MODE}


# ── 前端静态文件托管（仅桌面模式） ──────────────────────────

def _find_frontend_dist() -> Path | None:
    """定位打包后的前端产物目录"""
    candidates: list[Path] = []

    # 1. 环境变量显式指定（Electron 主进程会优先设置）
    env_dist = os.environ.get("BRIDGE_FRONTEND_DIST")
    if env_dist:
        candidates.append(Path(env_dist))

    # 2. PyInstaller 打包后：资源解压到 sys._MEIPASS
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "frontend_dist")
        candidates.append(Path(meipass) / "dist")

    # 3. 开发期：相对后端目录找 ../frontend/dist
    here = Path(__file__).resolve()
    candidates.append(here.parents[2] / "frontend" / "dist")
    # 4. 打包布局：exe 同级 frontend_dist
    candidates.append(Path(sys.executable).parent / "frontend_dist")

    for c in candidates:
        if c.is_dir() and (c / "index.html").is_file():
            return c
    return None


_dist = _find_frontend_dist()

if _dist:
    # 静态资源（js/css/图片）
    assets_dir = _dist / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/")
    async def serve_index():
        return FileResponse(_dist / "index.html")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        """
        SPA 路由回退：非 API 路径统一返回 index.html，
        让 React Router 接管前端路由（/design、/result）。
        """
        if full_path.startswith("api/"):
            return JSONResponse({"detail": "Not Found"}, status_code=404)

        # 命中真实文件则直接返回（favicon 等）
        target = (_dist / full_path).resolve()
        try:
            target.relative_to(_dist.resolve())
        except ValueError:
            # 防止路径穿越
            return JSONResponse({"detail": "Forbidden"}, status_code=403)

        if target.is_file():
            return FileResponse(target)

        return FileResponse(_dist / "index.html")

else:
    @app.get("/")
    async def root():
        return {
            "message": "AI桥梁智能设计助手 API",
            "version": "1.0.0",
            "docs": "/docs",
            "mode": "api-only（未找到前端产物，请用 npm run dev 启动前端）",
        }


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("BRIDGE_PORT", "8000"))
    uvicorn.run(
        "app.main:app",
        host=os.environ.get("BRIDGE_HOST", "127.0.0.1"),
        port=port,
        reload=not DESKTOP_MODE,
    )
