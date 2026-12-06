@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo   绘锦官网 · 本地接口启动中
echo   页面：http://127.0.0.1:5000/
echo   自检：http://127.0.0.1:5000/api/health
echo   关闭本窗口即停止服务
echo ============================================
python api_server.py
pause