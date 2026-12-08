@echo off
echo ========================================
echo   AI桥梁智能设计助手 - 前端启动
echo ========================================
echo.

cd frontend

echo [1/2] 安装依赖...
where npm >nul 2>nul
if %ERRORLEVEL% NEQ 0 (
    echo 错误: 未找到 npm，请先安装 Node.js (https://nodejs.org)
    pause
    exit /b 1
)

npm install
if %ERRORLEVEL% NEQ 0 (
    echo 错误: npm install 失败
    pause
    exit /b 1
)

echo [2/2] 启动开发服务器 (http://localhost:3000)...
echo.
npm run dev
pause
