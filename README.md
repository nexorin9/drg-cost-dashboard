# DRG在途成本实时仪表盘

## 项目简介

DRG在途成本实时仪表盘是一款面向医院医保办、信息科、运营管理部门的实用工具。对接HIS医嘱数据和DRG权重表，按日计算患者在途成本，与DRG支付标准实时对比，超阈值时推送预警，支持科室级成本看板、CLI查询和PDF导出。

## 核心功能

- **DRG权重表管理**：支持CSV/Excel格式导入，自动计算各组支付标准
- **患者成本追踪**：按日汇总患者在途成本，可视化消耗进度
- **预警引擎**：超阈值即时预警，支持warning/critical/overbudget多级别
- **科室级看板**：科室聚合视图，发现成本异常病例
- **CLI工具**：快速查询患者费用、科室汇总、预警列表
- **REST API**：标准化接口，便于与现有系统集成
- **PDF导出**：一键导出患者费用报告、科室汇总、预警报告

## 技术架构

```
├── src/                    # 核心模块
│   ├── models.py          # 数据模型定义
│   ├── drg_loader.py      # DRG权重表加载器
│   ├── his_adapter.py     # HIS数据适配器
│   ├── cost_engine.py     # 成本计算引擎
│   ├── alert_engine.py    # 预警规则引擎
│   ├── cli.py             # CLI命令行工具
│   ├── api.py             # FastAPI REST接口
│   └── pdf_export.py      # PDF导出功能
├── web/                    # Web可视化看板
│   ├── index.html         # 看板主页
│   ├── styles.css         # 样式表
│   └── app.js             # 前端逻辑
├── data/                   # 示例数据
│   ├── sample_drg_weights.csv    # DRG权重表示例
│   ├── sample_his_orders.csv      # HIS医嘱数据示例
│   └── sample_point_price.csv     # 点数单价示例
└── templates/             # PDF模板文件
```

## 快速开始

### 环境要求

- Python 3.10+
- pip（Python 包管理器）

### 安装依赖

```bash
# 克隆项目后，进入项目目录
cd drg-cost-dashboard

# 安装所有依赖
pip install -r requirements.txt
```

> **提示**：首次安装建议使用虚拟环境，避免依赖冲突：
> ```bash
> python -m venv venv
> source venv/bin/activate  # Linux/macOS
> venv\Scripts\activate     # Windows
> pip install -r requirements.txt
> ```

### 配置说明

编辑 `config.yaml` 文件，各字段含义如下：

```yaml
# DRG权重表路径（支持 CSV 或 Excel）
drg_weight_table_path: data/sample_drg_weights.csv

# 点数单价表路径
point_price_path: data/sample_point_price.csv

# HIS医嘱数据路径
his_data_path: data/sample_his_orders.csv

# 预警阈值配置
alert_thresholds:
  warning: 0.7      # 消耗比例 > 70% 触发警告
  critical: 0.9     # 消耗比例 > 90% 触发严重预警
  overbudget: 1.0   # 消耗比例 > 100% 触发超支预警

# 输出目录
output_dir: output/

# API配置（可选）
api:
  host: 0.0.0.0
  port: 8000
  # API密钥配置（多租户支持）
  api_keys:
    dept_cardiology: sk_cardio_001
    dept_orthopedics: sk_ortho_001
```

**如何修改预警阈值**：编辑 `config.yaml` 中 `alert_thresholds` 下的数值，例如将 `warning: 0.7` 改为 `warning: 0.6` 可将警告线从 70% 降低到 60%。

### 使用CLI

```bash
# === 患者查询 ===
# 查询患者费用详情（消耗比例、DRG标准、预警状态）
python -m src patient --patient-id P001

# 显示费用分类明细
python -m src patient --patient-id P001 --detail

# 仅显示有预警的患者
python -m src patient --alert

# 导出患者费用明细为CSV
python -m src patient --patient-id P001 --export-csv

# === 科室汇总 ===
# 查看科室患者费用汇总
python -m src dept-summary --dept 心内科

# 显示费用最高的前5名患者
python -m src dept-summary --dept 心内科 --top 5

# === 预警查询 ===
# 查看所有预警
python -m src alerts

# 仅显示严重预警
python -m src alerts --level critical

# 按科室过滤预警
python -m src alerts --dept 骨科

# 导出预警列表为JSON
python -m src alerts --export-json

# 持续监控预警（每30秒刷新一次）
python -m src alerts --watch

# === 数据导入 ===
# 导入DRG权重表
python -m src import-drg --file data/sample_drg_weights.csv

# 导入HIS医嘱数据（仅验证不写入）
python -m src import-orders --file data/sample_his_orders.csv --dry-run

# === 配置管理 ===
# 显示当前所有配置项
python -m src config show

# 修改预警阈值（运行时）
python -m src config set-threshold --level warning --value 0.75

# 保存当前配置到config.yaml
python -m src config save
```

### 启动API服务

```bash
# Linux/macOS
bash api_start.sh

# Windows
api_start.bat
```

或手动启动：
```bash
cd drg-cost-dashboard
python -m uvicorn src.api:app --host 0.0.0.0 --port 8000 --reload
```

**服务启动后访问**：
- API文档（Swagger UI）：http://localhost:8000/docs
- Web看板：http://localhost:8000
- 直接打开 Web 看板：也可直接用浏览器打开 `web/index.html` 文件（适合不启动 API 服务时快速预览）

### API使用详解

**认证方式**：API Key 认证（可选，配置于 `config.yaml` 的 `api.api_keys`）
```bash
curl -H "X-API-Key: sk_cardio_001" http://localhost:8000/patients
```

**主要接口**：

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/patients` | 获取所有患者列表 |
| GET | `/patients/{patient_id}` | 获取患者费用详情（含DRG对比、预测） |
| GET | `/departments` | 获取所有科室列表 |
| GET | `/departments/{dept}/summary` | 获取科室费用汇总 |
| GET | `/departments/{dept}/trend` | 获取科室每日费用趋势 |
| GET | `/alerts` | 获取预警列表（支持level/dept/min_ratio过滤） |
| GET | `/alerts/stats` | 获取全院预警统计 |
| POST | `/import/orders` | 上传导入HIS医嘱数据 |
| POST | `/import/drg-weights` | 上传导入DRG权重表 |
| GET | `/export/patient/{patient_id}/pdf` | 导出患者费用报告PDF |
| GET | `/export/dept/{dept}/pdf` | 导出科室汇总PDF |
| GET | `/export/alerts/pdf` | 导出预警报告PDF |
| GET | `/health` | 健康检查 |

**数据导入示例**：
```bash
# 导入DRG权重表
curl -X POST "http://localhost:8000/import/drg-weights" \
  -F "file=@data/sample_drg_weights.csv"

# 导入HIS医嘱数据
curl -X POST "http://localhost:8000/import/orders" \
  -F "file=@data/sample_his_orders.csv"
```

### PDF导出

支持三种PDF导出，可通过CLI或API触发：

```bash
# CLI导出患者费用报告
python -m src patient --patient-id P001 --export-pdf

# API导出（返回PDF文件流）
curl -O http://localhost:8000/export/patient/P001/pdf
```

PDF报告包含：患者基本信息、费用汇总表、费用分类饼图、每日趋势、DRG支付标准对比。

## 使用说明

### 数据导入

通过CLI导入数据：
```bash
python -m src import-drg --file data/sample_drg_weights.csv
python -m src import-orders --file data/sample_his_orders.csv
```

或通过API上传：
```bash
curl -X POST "http://localhost:8000/import/drg-weights" -F "file=@data/sample_drg_weights.csv"
```

### 预警阈值

在 `config.yaml` 中配置预警阈值：
- `warning`: 消耗比例 > 0.7 触发警告
- `critical`: 消耗比例 > 0.9 触发严重预警
- `overbudget`: 消耗比例 > 1.0 触发超支预警

## 适用场景

- 医保办：实时监控DRG付费超支风险
- 信息科：系统集成与数据对接
- 医务科：科室成本管控与绩效考核
- 等级评审：成本管控能力展示

## 故障排查

**Q: 启动API时报 `ModuleNotFoundError: No module named 'src'`**
```bash
# 确保在项目根目录（drg-cost-dashboard/）下执行
cd drg-cost-dashboard
python -m uvicorn src.api:app --host 0.0.0.0 --port 8000
```

**Q: CLI命令报错 `Patient not found`**
- 确认 patient-id 参数与 `sample_his_orders.csv` 中的 `patient_id` 列一致（区分大小写）
- 可用 `python -m src patient --alert` 查看所有有预警的患者ID

**Q: 预警比例显示异常（全部为0或N/A）**
- 检查 DRG权重表 是否已导入：`python -m src import-drg --file data/sample_drg_weights.csv`
- 检查点数单价表是否已配置：`config.yaml` 中 `point_price_path` 是否正确

**Q: Web看板无法加载数据**
- 确认 API 服务已启动（http://localhost:8000 是否可访问）
- 打开浏览器开发者工具 → Network，检查 API 请求是否返回 401（需要配置 API Key）

**Q: PDF导出失败或内容为空**
- 确保已安装 reportlab：`pip install reportlab`
- 检查 `data/` 目录是否有写入权限

**Q: 导入CSV文件时报解析错误**
- 确保 CSV 文件编码为 UTF-8
- 检查列名是否与示例文件完全一致
- 可先使用 `--dry-run` 参数验证数据格式

## License

MIT License

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
