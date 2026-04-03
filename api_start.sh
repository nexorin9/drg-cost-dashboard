#!/bin/bash

# DRG在途成本实时仪表盘 - API服务启动脚本 (Linux/macOS)

# 获取脚本所在目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "正在启动 DRG在途成本实时仪表盘 API服务..."
echo "服务地址: http://localhost:8000"
echo "API文档: http://localhost:8000/docs"
echo "Web看板: http://localhost:8000"
echo ""

# 自动打开浏览器（Linux/macOS）
if command -v xdg-open &> /dev/null; then
    # Linux
    xdg-open http://localhost:8000 &
elif command -v open &> /dev/null; then
    # macOS
    open http://localhost:8000 &
fi

# 启动 uvicorn 服务
exec uvicorn src.api:app --host 0.0.0.0 --port 8000 --reload