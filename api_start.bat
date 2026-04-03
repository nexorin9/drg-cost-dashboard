@echo off
REM DRG在途成本实时仪表盘 - API服务启动脚本 (Windows)

echo 正在启动 DRG在途成本实时仪表盘 API服务...
echo 服务地址: http://localhost:8000
echo API文档: http://localhost:8000/docs
echo Web看板: http://localhost:8000
echo.

REM 启动 uvicorn 服务
python -m uvicorn src.api:app --host 0.0.0.0 --port 8000 --reload

pause