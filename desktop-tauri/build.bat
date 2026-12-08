@echo off
setlocal
chcp 65001 >nul
echo ========================================
echo   BridgeAI 桥梁智能设计 - 桌面版构建
echo ========================================
echo.

cd /d "%~dp0"

REM 确保 cargo 在 PATH 中
set "PATH=%USERPROFILE%\.cargo\bin;%PATH%"

echo [1/4] 检查工具链...
where node >nul 2>nul || (echo 错误: 未找到 Node.js & pause & exit /b 1)
where python >nul 2>nul || (echo 错误: 未找到 Python & pause & exit /b 1)
where cargo >nul 2>nul || (echo 错误: 未找到 Rust/cargo。请先安装 Rust: https://rustup.rs & pause & exit /b 1)
echo   Node.js / Python / Rust 均可用

echo.
echo [2/4] 安装 npm 依赖...
if not exist "node_modules" (
    call npm install --no-audit --no-fund
    if errorlevel 1 (echo 错误: npm install 失败 & pause & exit /b 1)
) else (
    echo   已存在 node_modules，跳过
)

echo.
echo [3/4] 构建前端与后端...
call npm run build
if errorlevel 1 (echo 错误: 构建失败 & pause & exit /b 1)

echo.
echo [4/4] 打包安装程序...
call npx tauri build
if errorlevel 1 (echo 错误: Tauri 打包失败 & pause & exit /b 1)

echo.
echo ========================================
echo   构建完成
echo ========================================
echo.
echo 安装包位置:
echo   src-tauri\target\release\bundle\nsis\
echo.
echo 绿色版位置（可直接拷贝运行）:
echo   src-tauri\target\release\
echo.
pause
