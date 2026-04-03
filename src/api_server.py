"""API服务器启动脚本"""
import os
import sys
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import uvicorn


def main():
    """启动API服务器"""
    # 获取配置
    config_path = project_root / "config.yaml"
    api_config = {}

    if config_path.exists():
        import yaml
        with open(config_path, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f)
            api_config = config.get("api", {})

    host = api_config.get("host", "0.0.0.0")
    port = api_config.get("port", 8000)
    reload = api_config.get("reload", True)

    print(f"启动DRG在途成本仪表盘 API服务器...")
    print(f"API文档: http://localhost:{port}/docs")
    print(f"Swagger UI: http://localhost:{port}/docs")
    print(f"ReDoc: http://localhost:{port}/redoc")

    uvicorn.run(
        "src.api:app",
        host=host,
        port=port,
        reload=reload,
        log_level="info",
    )


if __name__ == "__main__":
    main()
