# DRG In-Transit Cost Real-Time Dashboard

## Project Overview

DRG In-Transit Cost Real-Time Dashboard is a practical tool for hospital medical insurance offices, IT departments, and operations management. It connects to HIS order data and DRG weight tables, calculates patient in-transit costs daily, compares them with DRG payment standards in real-time, sends alerts when thresholds are exceeded, and supports department-level cost dashboards, CLI queries, and PDF export.

## Core Features

- **DRG Weight Table Management**: Supports CSV/Excel import, automatically calculates payment standards for each group
- **Patient Cost Tracking**: Daily aggregation of patient in-transit costs with visualized consumption progress
- **Alert Engine**: Multi-level alerts (warning/critical/overbudget) with real-time notifications
- **Department-Level Dashboard**: Department aggregated view for discovering abnormal cost cases
- **CLI Tool**: Quick queries for patient expenses, department summaries, and alert lists
- **REST API**: Standardized interfaces for integration with existing systems
- **PDF Export**: One-click export of patient expense reports, department summaries, and alert reports

## Technical Architecture

```
├── src/                    # Core modules
│   ├── models.py          # Data models
│   ├── drg_loader.py      # DRG weight table loader
│   ├── his_adapter.py     # HIS data adapter
│   ├── cost_engine.py     # Cost calculation engine
│   ├── alert_engine.py    # Alert rule engine
│   ├── cli.py             # CLI command tool
│   ├── api.py             # FastAPI REST interface
│   └── pdf_export.py      # PDF export functionality
├── web/                    # Web visualization dashboard
│   ├── index.html         # Dashboard main page
│   ├── styles.css         # Stylesheet
│   └── app.js             # Frontend logic
├── data/                   # Sample data
│   ├── sample_drg_weights.csv    # DRG weight table sample
│   ├── sample_his_orders.csv      # HIS order data sample
│   └── sample_point_price.csv     # Point price sample
└── templates/             # PDF template files
```

## Quick Start

### Environment Requirements

- Python 3.10+
- pip (Python package manager)

### Install Dependencies

```bash
# After cloning the project, enter the project directory
cd drg-cost-dashboard

# Install all dependencies
pip install -r requirements.txt
```

> **Tip**: For first-time installation, it is recommended to use a virtual environment to avoid dependency conflicts:
> ```bash
> python -m venv venv
> source venv/bin/activate  # Linux/macOS
> venv\Scripts\activate     # Windows
> pip install -r requirements.txt
> ```

### Configuration

Edit the `config.yaml` file. The fields are described below:

```yaml
# DRG weight table path (supports CSV or Excel)
drg_weight_table_path: data/sample_drg_weights.csv

# Point price table path
point_price_path: data/sample_point_price.csv

# HIS order data path
his_data_path: data/sample_his_orders.csv

# Alert threshold configuration
alert_thresholds:
  warning: 0.7      # Triggers warning when consumption ratio > 70%
  critical: 0.9     # Triggers critical alert when consumption ratio > 90%
  overbudget: 1.0   # Triggers overbudget alert when consumption ratio > 100%

# Output directory
output_dir: output/

# API configuration (optional)
api:
  host: 0.0.0.0
  port: 8000
  # API key configuration (multi-tenant support)
  api_keys:
    dept_cardiology: sk_cardio_001
    dept_orthopedics: sk_ortho_001
```

**How to modify alert thresholds**: Edit the values under `alert_thresholds` in `config.yaml`. For example, changing `warning: 0.7` to `warning: 0.6` lowers the warning line from 70% to 60%.

### Using the CLI

```bash
# === Patient Query ===
# Query patient expense details (consumption ratio, DRG standard, alert status)
python -m src patient --patient-id P001

# Display expense category details
python -m src patient --patient-id P001 --detail

# Show only patients with alerts
python -m src patient --alert

# Export patient expense details to CSV
python -m src patient --patient-id P001 --export-csv

# === Department Summary ===
# View department patient expense summary
python -m src dept-summary --dept 心内科

# Show top 5 patients by expense
python -m src dept-summary --dept 心内科 --top 5

# === Alert Query ===
# View all alerts
python -m src alerts

# Show only critical alerts
python -m src alerts --level critical

# Filter alerts by department
python -m src alerts --dept 骨科

# Export alert list to JSON
python -m src alerts --export-json

# Continuously monitor alerts (refreshes every 30 seconds)
python -m src alerts --watch

# === Data Import ===
# Import DRG weight table
python -m src import-drg --file data/sample_drg_weights.csv

# Import HIS order data (validation only, no write)
python -m src import-orders --file data/sample_his_orders.csv --dry-run

# === Configuration Management ===
# Display all current configuration items
python -m src config show

# Modify alert threshold at runtime
python -m src config set-threshold --level warning --value 0.75

# Save current configuration to config.yaml
python -m src config save
```

### Start API Service

```bash
# Linux/macOS
bash api_start.sh

# Windows
api_start.bat
```

Or start manually:
```bash
cd drg-cost-dashboard
python -m uvicorn src.api:app --host 0.0.0.0 --port 8000 --reload
```

**After service starts, access**:
- API Documentation (Swagger UI): http://localhost:8000/docs
- Web Dashboard: http://localhost:8000
- Open Web Dashboard directly: You can also open `web/index.html` directly in your browser (suitable for quick preview without starting the API service)

### API Usage Details

**Authentication**: API Key authentication (optional, configured in `config.yaml` under `api.api_keys`)
```bash
curl -H "X-API-Key: sk_cardio_001" http://localhost:8000/patients
```

**Main Endpoints**:

| Method | Path | Description |
|------|------|------|
| GET | `/patients` | Get all patient list |
| GET | `/patients/{patient_id}` | Get patient expense details (with DRG comparison and forecast) |
| GET | `/departments` | Get all department list |
| GET | `/departments/{dept}/summary` | Get department expense summary |
| GET | `/departments/{dept}/trend` | Get department daily expense trend |
| GET | `/alerts` | Get alert list (supports level/dept/min_ratio filtering) |
| GET | `/alerts/stats` | Get hospital-wide alert statistics |
| POST | `/import/orders` | Upload and import HIS order data |
| POST | `/import/drg-weights` | Upload and import DRG weight table |
| GET | `/export/patient/{patient_id}/pdf` | Export patient expense report PDF |
| GET | `/export/dept/{dept}/pdf` | Export department summary PDF |
| GET | `/export/alerts/pdf` | Export alert report PDF |
| GET | `/health` | Health check |

**Data Import Examples**:
```bash
# Import DRG weight table
curl -X POST "http://localhost:8000/import/drg-weights" \
  -F "file=@data/sample_drg_weights.csv"

# Import HIS order data
curl -X POST "http://localhost:8000/import/orders" \
  -F "file=@data/sample_his_orders.csv"
```

### PDF Export

Three types of PDF export are supported, triggered via CLI or API:

```bash
# CLI export patient expense report
python -m src patient --patient-id P001 --export-pdf

# API export (returns PDF file stream)
curl -O http://localhost:8000/export/patient/P001/pdf
```

PDF reports include: patient basic information, expense summary table, expense category pie chart, daily trend, and DRG payment standard comparison.

## Usage Guide

### Data Import

Import data via CLI:
```bash
python -m src import-drg --file data/sample_drg_weights.csv
python -m src import-orders --file data/sample_his_orders.csv
```

Or upload via API:
```bash
curl -X POST "http://localhost:8000/import/drg-weights" -F "file=@data/sample_drg_weights.csv"
```

### Alert Thresholds

Configure alert thresholds in `config.yaml`:
- `warning`: Triggers warning when consumption ratio > 0.7
- `critical`: Triggers critical alert when consumption ratio > 0.9
- `overbudget`: Triggers overbudget alert when consumption ratio > 1.0

## Use Cases

- Medical Insurance Office: Real-time monitoring of DRG payment over-budget risks
- IT Department: System integration and data connection
- Medical Affairs Department: Department cost control and performance assessment
- Hospital Accreditation: Cost control capability demonstration

## Troubleshooting

**Q: Getting `ModuleNotFoundError: No module named 'src'` when starting API**
```bash
# Make sure you are in the project root directory (drg-cost-dashboard/)
cd drg-cost-dashboard
python -m uvicorn src.api:app --host 0.0.0.0 --port 8000
```

**Q: CLI command error `Patient not found`**
- Verify that the patient-id parameter matches the `patient_id` column in `sample_his_orders.csv` (case-sensitive)
- You can use `python -m src patient --alert` to view all patient IDs with alerts

**Q: Alert ratio displays abnormally (all 0 or N/A)**
- Check if DRG weight table has been imported: `python -m src import-drg --file data/sample_drg_weights.csv`
- Check if point price table is configured correctly: `point_price_path` in `config.yaml` should be correct

**Q: Web dashboard cannot load data**
- Verify the API service is running (http://localhost:8000 should be accessible)
- Open browser developer tools → Network, check if API requests return 401 (API Key needs to be configured)

**Q: PDF export fails or content is empty**
- Ensure reportlab is installed: `pip install reportlab`
- Check if `data/` directory has write permissions

**Q: CSV file parsing error during import**
- Ensure CSV file encoding is UTF-8
- Check if column names exactly match the sample file
- You can use `--dry-run` parameter to validate data format first

## License

MIT License

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
