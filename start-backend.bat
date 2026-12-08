@echo off
echo ========================================
echo   AI桥梁智能设计助手 - 后端服务启动
echo ========================================
echo.

cd backend

echo [1/2] 检查Python依赖...
python -m pip install -q -r requirements.txt
if %ERRORLEVEL% NEQ 0 (
    echo 错误: 依赖安装失败
    pause
    exit /b 1
)

echo [2/2] 启动FastAPI服务器 (http://localhost:8000)...
echo.
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
pause
