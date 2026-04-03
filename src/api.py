"""FastAPI REST API模块"""
import os
import json
import time
from pathlib import Path
from typing import Optional, List, Dict
from datetime import datetime
import yaml
import pandas as pd
from fastapi import FastAPI, HTTPException, UploadFile, File, Query, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
import sys
sys.path.insert(0, str(project_root))

from src.drg_loader import DRGWeightLoader
from src.his_adapter import HISDataAdapter
from src.cost_engine import CostEngine
from src.alert_engine import AlertEngine
from src.alert_history import AlertHistory
from src.pdf_export import generate_patient_pdf, generate_dept_pdf, generate_alerts_pdf
from src.api_auth import get_auth_context, AuthContext, MultiTenantFilter


# ============ Pydantic 响应模型 ============

class PatientBasicInfo(BaseModel):
    """患者基本信息"""
    patient_id: str
    patient_name: str
    dept: str
    admission_date: str
    drg_code: Optional[str] = None


class PatientDetail(BaseModel):
    """患者费用详情"""
    patient_id: str
    patient_name: str
    dept: str
    admission_date: str
    days_in_hospital: int
    order_count: int
    total_cost: float
    drg_code: Optional[str] = None
    drg_name: Optional[str] = None
    drg_standard: float
    consumption_ratio: float
    category_costs: dict
    daily_costs: list
    alert_level: Optional[str] = None
    # DRG历史对比
    drg_statistics: Optional[dict] = None
    drg_percentile: Optional[float] = None
    vs_drg_avg: Optional[float] = None
    vs_drg_avg_pct: Optional[float] = None
    # 超支预测
    prediction: Optional[dict] = None


class DeptPatientSummary(BaseModel):
    """科室患者汇总"""
    patient_id: str
    patient_name: str
    days_in_hospital: int
    total_cost: float
    drg_standard: float
    consumption_ratio: float
    alert_level: Optional[str] = None


class DeptSummary(BaseModel):
    """科室汇总"""
    dept: str
    patient_count: int
    total_cost: float
    avg_cost: float
    avg_consumption_ratio: float
    overbudget_count: int
    alert_count: int
    patients: List[DeptPatientSummary]


class AlertInfo(BaseModel):
    """预警信息"""
    patient_id: str
    patient_name: str
    dept: str
    cost: float
    standard: float
    ratio: float
    level: str
    message: str
    timestamp: str


class AlertListResponse(BaseModel):
    """预警列表响应"""
    total: int
    page: int
    page_size: int
    alerts: List[AlertInfo]


class AlertStatsResponse(BaseModel):
    """预警统计响应"""
    total: int
    by_level: Dict[str, int]
    by_dept: Dict[str, int]
    thresholds: Dict[str, float]


class ImportResult(BaseModel):
    """导入结果"""
    success: bool
    message: str
    records_count: int = 0
    patient_count: int = 0
    errors: List[str] = []


class ImportStatus(BaseModel):
    """导入状态"""
    patients_count: int
    orders_count: int
    drg_codes_count: int
    drg_version: Optional[str] = None
    drg_region: Optional[str] = None


# ============ 自定义异常类 ============

class PatientNotFoundError(Exception):
    """患者不存在异常"""
    def __init__(self, patient_id: str):
        self.patient_id = patient_id
        self.message = f"未找到患者: {patient_id}"
        super().__init__(self.message)


class DRGCodeNotFoundError(Exception):
    """DRG编码不存在异常"""
    def __init__(self, drg_code: str):
        self.drg_code = drg_code
        self.message = f"未找到DRG编码: {drg_code}"
        super().__init__(self.message)


class DataNotLoadedError(Exception):
    """数据未加载异常"""
    def __init__(self, detail: str = "数据未加载"):
        self.detail = detail
        self.message = detail
        super().__init__(self.message)


# ============ 全局异常处理器（使用 app.add_exception_handler 注册） ============

async def patient_not_found_handler(request: Request, exc: PatientNotFoundError):
    return JSONResponse(
        status_code=404,
        content={
            "error": "PatientNotFound",
            "detail": exc.message,
            "code": "PATIENT_NOT_FOUND",
        }
    )


async def drg_code_not_found_handler(request: Request, exc: DRGCodeNotFoundError):
    return JSONResponse(
        status_code=404,
        content={
            "error": "DRGCodeNotFound",
            "detail": exc.message,
            "code": "DRG_CODE_NOT_FOUND",
        }
    )


async def data_not_loaded_handler(request: Request, exc: DataNotLoadedError):
    return JSONResponse(
        status_code=500,
        content={
            "error": "DataNotLoaded",
            "detail": exc.detail,
            "code": "DATA_NOT_LOADED",
        }
    )


async def http_exception_handler(request: Request, exc: HTTPException):
    """全局HTTPException处理器，统一错误响应格式"""
    code_map = {
        400: "BAD_REQUEST",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        500: "INTERNAL_ERROR",
    }
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": exc.detail if isinstance(exc.detail, str) else "Error",
            "detail": str(exc.detail),
            "code": code_map.get(exc.status_code, "UNKNOWN_ERROR"),
        }
    )


async def general_exception_handler(request: Request, exc: Exception):
    """通用异常处理器，捕获所有未处理的异常"""
    return JSONResponse(
        status_code=500,
        content={
            "error": "InternalServerError",
            "detail": str(exc),
            "code": "INTERNAL_ERROR",
        }
    )


# ============ 请求日志中间件 ============

def setup_request_logging(app: FastAPI):
    """配置请求日志中间件"""
    log_dir = Path("data")
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / "api.log"

    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        start_time = time.time()
        method = request.method
        path = request.url.path

        response = await call_next(request)

        duration_ms = round((time.time() - start_time) * 1000, 2)
        status_code = response.status_code

        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "method": method,
            "path": path,
            "status_code": status_code,
            "duration_ms": duration_ms,
        }

        with open(log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(log_entry, ensure_ascii=False) + "\n")

        return response

    return log_file

_config: dict = {}
_drg_loader: Optional[DRGWeightLoader] = None
_his_adapter: Optional[HISDataAdapter] = None
_cost_engine: Optional[CostEngine] = None
_alert_engine: Optional[AlertEngine] = None
_alert_history: Optional[AlertHistory] = None


def load_config(config_path: str = "config.yaml") -> dict:
    """加载配置文件"""
    if os.path.exists(config_path):
        with open(config_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)
    return {}


def init_components(config_path: str = "config.yaml"):
    """初始化所有组件"""
    global _config, _drg_loader, _his_adapter, _cost_engine, _alert_engine, _alert_history

    _config = load_config(config_path)

    # 初始化DRG权重表加载器
    _drg_loader = DRGWeightLoader(_config)

    # 加载DRG权重表
    drg_weight_path = _config.get("drg_weight_table_path", "data/sample_drg_weights.csv")
    if os.path.exists(drg_weight_path):
        _drg_loader.load_from_csv(drg_weight_path)

    # 加载点数单价
    point_price_path = _config.get("point_price_path", "data/sample_point_price.csv")
    if os.path.exists(point_price_path):
        _drg_loader.load_point_prices(point_price_path)
    else:
        _drg_loader.set_default_point_price(100.0)

    # 初始化HIS数据适配器
    _his_adapter = HISDataAdapter()

    # 加载HIS数据
    his_data_path = _config.get("his_data_path", "data/sample_his_orders.csv")
    if os.path.exists(his_data_path):
        _his_adapter.load_orders_from_csv(his_data_path)

    # 初始化成本计算引擎
    _cost_engine = CostEngine(_drg_loader, _his_adapter)

    # 初始化预警引擎
    _alert_engine = AlertEngine(_cost_engine, config_path)

    # 初始化预警历史记录管理器
    _alert_history = AlertHistory()


# ============ FastAPI 应用 ============

app = FastAPI(
    title="DRG在途成本实时仪表盘 API",
    description="对接HIS医嘱数据和DRG权重表，按日计算患者在途成本，与DRG支付标准对比，超阈值时推送预警",
    version="1.0.0",
)

# 添加CORS中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 允许所有来源，生产环境应限制
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 添加请求日志中间件
log_file_path = setup_request_logging(app)

# 注册全局异常处理器
app.add_exception_handler(PatientNotFoundError, patient_not_found_handler)
app.add_exception_handler(DRGCodeNotFoundError, drg_code_not_found_handler)
app.add_exception_handler(DataNotLoadedError, data_not_loaded_handler)
app.add_exception_handler(HTTPException, http_exception_handler)
app.add_exception_handler(Exception, general_exception_handler)


@app.on_event("startup")
async def startup_event():
    """应用启动时初始化组件"""
    init_components()


# ============ API 端点 ============

@app.get("/patients", response_model=List[PatientBasicInfo])
async def get_patients(auth_context: AuthContext = Depends(get_auth_context)):
    """获取所有患者列表（根据API Key权限过滤）"""
    if _his_adapter is None:
        raise HTTPException(status_code=500, detail="数据未加载")

    patient_ids = _his_adapter.get_patient_ids()
    patients = []

    for patient_id in patient_ids:
        orders = _his_adapter.get_orders_by_patient(patient_id)
        if orders:
            first_order = orders[0]
            # 多租户过滤：只返回有权限访问的患者
            if not auth_context.can_access_dept(first_order.dept):
                continue
            patients.append(PatientBasicInfo(
                patient_id=patient_id,
                patient_name=first_order.patient_name,
                dept=first_order.dept,
                admission_date=first_order.admission_date,
                drg_code=first_order.drg_code,
            ))

    return patients


@app.get("/patients/{patient_id}", response_model=PatientDetail)
async def get_patient_detail(
    patient_id: str,
    auth_context: AuthContext = Depends(get_auth_context),
):
    """获取患者费用详情"""
    if _cost_engine is None or _alert_engine is None:
        raise HTTPException(status_code=500, detail="数据未加载")

    # 检查患者是否存在
    if _his_adapter and patient_id not in _his_adapter.get_patient_ids():
        raise HTTPException(status_code=404, detail=f"未找到患者: {patient_id}")

    # 多租户检查：验证是否有权限访问该患者
    if _his_adapter:
        orders = _his_adapter.get_orders_by_patient(patient_id)
        if orders:
            patient_dept = orders[0].dept
            if not auth_context.can_access_dept(patient_dept):
                raise HTTPException(
                    status_code=403,
                    detail=f"无权访问该患者数据（科室：{patient_dept}）"
                )

    # 获取含DRG历史对比的汇总
    summary_data = _cost_engine.get_cost_summary_with_comparison(patient_id)
    if summary_data is None:
        raise HTTPException(status_code=404, detail=f"无法计算患者 {patient_id} 的费用")

    # 获取预警级别
    alert = _alert_engine.evaluate_patient(patient_id)
    alert_level = alert.level if alert else None

    return PatientDetail(
        patient_id=summary_data["patient_id"],
        patient_name=summary_data["patient_name"],
        dept=summary_data["dept"],
        admission_date=summary_data["admission_date"],
        days_in_hospital=summary_data["days_in_hospital"],
        order_count=summary_data["order_count"],
        total_cost=summary_data["total_cost"],
        drg_code=summary_data["drg_code"],
        drg_name=summary_data["drg_name"],
        drg_standard=summary_data["drg_standard"],
        consumption_ratio=summary_data["consumption_ratio"],
        category_costs=summary_data["category_costs"],
        daily_costs=[{"date": d[0], "cost": d[1]} for d in summary_data["daily_costs"]],
        alert_level=alert_level,
        drg_statistics=summary_data.get("drg_statistics"),
        drg_percentile=summary_data.get("drg_percentile"),
        vs_drg_avg=summary_data.get("vs_drg_avg"),
        vs_drg_avg_pct=summary_data.get("vs_drg_avg_pct"),
        prediction=summary_data.get("prediction"),
    )


@app.get("/departments/{dept}/summary", response_model=DeptSummary)
async def get_dept_summary(
    dept: str,
    auth_context: AuthContext = Depends(get_auth_context),
):
    """获取科室患者费用汇总"""
    if _his_adapter is None or _cost_engine is None or _alert_engine is None:
        raise HTTPException(status_code=500, detail="数据未加载")

    # 多租户检查：验证是否有权限访问该科室
    if not auth_context.can_access_dept(dept):
        raise HTTPException(
            status_code=403,
            detail=f"无权访问科室：{dept}"
        )

    # 获取科室患者列表
    patient_ids = _his_adapter.get_patients_by_dept(dept)

    if not patient_ids:
        available_depts = _his_adapter.get_depts()
        raise HTTPException(
            status_code=404,
            detail=f"未找到科室: {dept}, 可用科室: {', '.join(available_depts)}"
        )

    total_cost = 0.0
    total_standard = 0.0
    overbudget_count = 0
    alert_count = 0
    patients = []

    for pid in patient_ids:
        summary = _cost_engine.get_cost_summary(pid)
        if summary is None:
            continue

        total_cost += summary.total_cost
        total_standard += summary.drg_standard

        alert = _alert_engine.evaluate_patient(pid)
        alert_level = alert.level if alert else None

        if alert_level:
            alert_count += 1
        if summary.consumption_ratio >= 1.0:
            overbudget_count += 1

        patients.append(DeptPatientSummary(
            patient_id=summary.patient_id,
            patient_name=summary.patient_name,
            days_in_hospital=summary.days_in_hospital,
            total_cost=round(summary.total_cost, 2),
            drg_standard=round(summary.drg_standard, 2),
            consumption_ratio=round(summary.consumption_ratio, 4),
            alert_level=alert_level,
        ))

    patient_count = len(patients)
    avg_cost = total_cost / patient_count if patient_count > 0 else 0
    avg_ratio = total_cost / total_standard if total_standard > 0 else 0

    return DeptSummary(
        dept=dept,
        patient_count=patient_count,
        total_cost=round(total_cost, 2),
        avg_cost=round(avg_cost, 2),
        avg_consumption_ratio=round(avg_ratio, 4),
        overbudget_count=overbudget_count,
        alert_count=alert_count,
        patients=patients,
    )


@app.get("/departments", response_model=List[str])
async def get_departments(auth_context: AuthContext = Depends(get_auth_context)):
    """获取所有科室列表（根据API Key权限过滤）"""
    if _his_adapter is None:
        raise HTTPException(status_code=500, detail="数据未加载")

    all_depts = _his_adapter.get_depts()

    # 多租户过滤：非管理员只能看到自己有权限的科室
    if auth_context.is_admin or auth_context.dept is None:
        return all_depts

    if auth_context.dept in all_depts:
        return [auth_context.dept]
    return []


@app.get("/departments/{dept}/trend")
async def get_dept_trend(
    dept: str,
    auth_context: AuthContext = Depends(get_auth_context),
):
    """获取科室每日总费用趋势

    返回该科室所有患者每日费用汇总，用于绘制趋势图
    """
    if _his_adapter is None:
        raise HTTPException(status_code=500, detail="数据未加载")

    # 多租户检查：验证是否有权限访问该科室
    if not auth_context.can_access_dept(dept):
        raise HTTPException(
            status_code=403,
            detail=f"无权访问科室：{dept}"
        )

    # 获取科室患者列表
    patient_ids = _his_adapter.get_patients_by_dept(dept)

    if not patient_ids:
        available_depts = _his_adapter.get_depts()
        raise HTTPException(
            status_code=404,
            detail=f"未找到科室: {dept}, 可用科室: {', '.join(available_depts)}"
        )

    # 收集所有日期和费用
    from collections import defaultdict
    daily_costs: Dict[str, float] = defaultdict(float)
    all_dates = set()

    for pid in patient_ids:
        orders = _his_adapter.get_orders_by_patient(pid)
        for order in orders:
            daily_costs[order.order_date] += order.total_price
            all_dates.add(order.order_date)

    # 按日期排序
    sorted_dates = sorted(all_dates)

    # 构建趋势数据
    trend = []
    cumulative_cost = 0.0
    for date in sorted_dates:
        daily_cost = daily_costs.get(date, 0.0)
        cumulative_cost += daily_cost
        trend.append({
            "date": date,
            "daily_cost": round(daily_cost, 2),
            "cumulative_cost": round(cumulative_cost, 2),
        })

    return {
        "dept": dept,
        "patient_count": len(patient_ids),
        "trend": trend,
        "total_cost": round(cumulative_cost, 2),
    }


@app.get("/alerts", response_model=AlertListResponse)
async def get_alerts(
    level: Optional[str] = Query(None, description="预警级别过滤: warning/critical/overbudget"),
    dept: Optional[str] = Query(None, description="科室过滤"),
    min_ratio: Optional[float] = Query(None, description="最低消耗比例过滤，如 0.7 表示只返回比例 >= 0.7 的预警"),
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=100, description="每页数量"),
    auth_context: AuthContext = Depends(get_auth_context),
):
    """获取预警列表，支持多维度过滤和分页"""
    if _alert_engine is None:
        raise HTTPException(status_code=500, detail="预警引擎未初始化")

    # 获取所有预警
    all_alerts = _alert_engine.get_all_alerts()

    # 多租户过滤：非管理员只能看到自己有权限的科室
    if not (auth_context.is_admin or auth_context.dept is None):
        all_alerts = [a for a in all_alerts if a.dept == auth_context.dept]

    # 按科室过滤（管理员可指定科室）
    if dept:
        # 权限检查：非管理员不能查询其他科室
        if not (auth_context.is_admin or auth_context.dept is None):
            raise HTTPException(status_code=403, detail="无权查询其他科室的预警")
        all_alerts = [a for a in all_alerts if a.dept == dept]

    # 按级别过滤
    if level:
        all_alerts = [a for a in all_alerts if a.level == level]

    # 按最低消耗比例过滤
    if min_ratio is not None:
        all_alerts = [a for a in all_alerts if a.ratio >= min_ratio]

    # 计算分页
    total = len(all_alerts)
    start_idx = (page - 1) * page_size
    end_idx = start_idx + page_size
    paginated_alerts = all_alerts[start_idx:end_idx]

    alerts = [
        AlertInfo(
            patient_id=a.patient_id,
            patient_name=a.patient_name,
            dept=a.dept,
            cost=round(a.cost, 2),
            standard=round(a.standard, 2),
            ratio=round(a.ratio, 4),
            level=a.level,
            message=a.message,
            timestamp=a.timestamp,
        )
        for a in paginated_alerts
    ]

    return AlertListResponse(total=total, page=page, page_size=page_size, alerts=alerts)


@app.get("/alerts/stats", response_model=AlertStatsResponse)
async def get_alerts_stats(
    dept: Optional[str] = Query(None, description="科室过滤"),
    auth_context: AuthContext = Depends(get_auth_context),
):
    """获取全院预警统计（各level数量、按科室分布）"""
    if _alert_engine is None:
        raise HTTPException(status_code=500, detail="预警引擎未初始化")

    # 多租户处理：非管理员只能看本科室数据
    if auth_context.is_admin or auth_context.dept is None:
        # 管理员/无限制用户可以看全院或指定科室
        pass
    else:
        # 非管理员只能看本科室
        dept = auth_context.dept

    # 获取预警统计
    stats = _alert_engine.get_alert_summary()

    # 按科室过滤（如果指定了科室）
    if dept:
        # 重新计算指定科室的统计
        all_alerts = _alert_engine.get_all_alerts()
        filtered_alerts = [a for a in all_alerts if a.dept == dept]

        from collections import defaultdict
        level_counts = defaultdict(int)
        for alert in filtered_alerts:
            level_counts[alert.level] += 1

        return AlertStatsResponse(
            total=len(filtered_alerts),
            by_level=dict(level_counts),
            by_dept={dept: len(filtered_alerts)},
            thresholds={
                "warning": _alert_engine._thresholds.warning,
                "critical": _alert_engine._thresholds.critical,
                "overbudget": _alert_engine._thresholds.overbudget,
            },
        )

    # 非管理员用户只能看到自己科室的统计
    filtered_stats = {
        "total": 0,
        "by_level": {},
        "by_dept": {},
        "thresholds": stats["thresholds"],
    }

    if auth_context.dept:
        # 过滤出本科室的预警
        all_alerts = _alert_engine.get_all_alerts()
        dept_alerts = [a for a in all_alerts if a.dept == auth_context.dept]

        from collections import defaultdict
        level_counts = defaultdict(int)
        for alert in dept_alerts:
            level_counts[alert.level] += 1

        filtered_stats["total"] = len(dept_alerts)
        filtered_stats["by_level"] = dict(level_counts)
        filtered_stats["by_dept"] = {auth_context.dept: len(dept_alerts)}

        return AlertStatsResponse(
            total=filtered_stats["total"],
            by_level=filtered_stats["by_level"],
            by_dept=filtered_stats["by_dept"],
            thresholds=filtered_stats["thresholds"],
        )

    return AlertStatsResponse(
        total=stats["total"],
        by_level=stats["by_level"],
        by_dept=stats["by_dept"],
        thresholds=stats["thresholds"],
    )


class AlertHistoryRecord(BaseModel):
    """预警历史记录"""
    patient_id: str
    patient_name: str
    dept: str
    cost: float
    standard: float
    ratio: float
    level: str
    message: str
    timestamp: str
    triggered_at: str
    acknowledged_at: Optional[str] = None
    resolved_at: Optional[str] = None
    status: str


@app.get("/alerts/history/{patient_id}", response_model=List[AlertHistoryRecord])
async def get_alert_history(
    patient_id: str,
    auth_context: AuthContext = Depends(get_auth_context),
):
    """获取指定患者的历史预警记录

    返回该患者所有历史预警记录，包括触发、确认、解决状态变更时间
    """
    if _alert_history is None:
        raise HTTPException(status_code=500, detail="预警历史记录未初始化")

    # 多租户检查：验证是否有权限访问该患者
    if _his_adapter and patient_id in _his_adapter.get_patient_ids():
        orders = _his_adapter.get_orders_by_patient(patient_id)
        if orders:
            patient_dept = orders[0].dept
            if not auth_context.can_access_dept(patient_dept):
                raise HTTPException(
                    status_code=403,
                    detail=f"无权访问该患者数据（科室：{patient_dept}）"
                )

    records = _alert_history.get_history(patient_id)

    return [
        AlertHistoryRecord(
            patient_id=r.alert.patient_id,
            patient_name=r.alert.patient_name,
            dept=r.alert.dept,
            cost=round(r.alert.cost, 2),
            standard=round(r.alert.standard, 2),
            ratio=round(r.alert.ratio, 4),
            level=r.alert.level,
            message=r.alert.message,
            timestamp=r.alert.timestamp,
            triggered_at=r.triggered_at,
            acknowledged_at=r.acknowledged_at,
            resolved_at=r.resolved_at,
            status=r.status,
        )
        for r in records
    ]


@app.post("/alerts/history/{patient_id}/acknowledge")
async def acknowledge_alert(
    patient_id: str,
    auth_context: AuthContext = Depends(get_auth_context),
):
    """确认指定患者的预警

    将该患者的活跃预警标记为已确认状态
    """
    if _alert_history is None:
        raise HTTPException(status_code=500, detail="预警历史记录未初始化")

    # 多租户检查
    if _his_adapter and patient_id in _his_adapter.get_patient_ids():
        orders = _his_adapter.get_orders_by_patient(patient_id)
        if orders:
            patient_dept = orders[0].dept
            if not auth_context.can_access_dept(patient_dept):
                raise HTTPException(
                    status_code=403,
                    detail=f"无权操作该患者数据（科室：{patient_dept}）"
                )

    success = _alert_history.acknowledge_alert(patient_id)
    if not success:
        raise HTTPException(status_code=404, detail=f"未找到患者 {patient_id} 的活跃预警")

    return {"success": True, "message": f"患者 {patient_id} 的预警已确认"}


@app.post("/alerts/history/{patient_id}/resolve")
async def resolve_alert(
    patient_id: str,
    auth_context: AuthContext = Depends(get_auth_context),
):
    """解决指定患者的预警

    将该患者的活跃预警标记为已解决状态
    """
    if _alert_history is None:
        raise HTTPException(status_code=500, detail="预警历史记录未初始化")

    # 多租户检查
    if _his_adapter and patient_id in _his_adapter.get_patient_ids():
        orders = _his_adapter.get_orders_by_patient(patient_id)
        if orders:
            patient_dept = orders[0].dept
            if not auth_context.can_access_dept(patient_dept):
                raise HTTPException(
                    status_code=403,
                    detail=f"无权操作该患者数据（科室：{patient_dept}）"
                )

    success = _alert_history.resolve_alert(patient_id)
    if not success:
        raise HTTPException(status_code=404, detail=f"未找到患者 {patient_id} 的活跃预警")

    return {"success": True, "message": f"患者 {patient_id} 的预警已解决"}


@app.get("/alerts/active", response_model=List[AlertHistoryRecord])
async def get_active_alerts(auth_context: AuthContext = Depends(get_auth_context)):
    """获取所有当前活跃的预警

    返回所有状态为active的预警记录
    """
    if _alert_history is None:
        raise HTTPException(status_code=500, detail="预警历史记录未初始化")

    records = _alert_history.get_active_alerts()

    # 多租户过滤
    if not (auth_context.is_admin or auth_context.dept is None):
        records = [r for r in records if r.alert.dept == auth_context.dept]

    return [
        AlertHistoryRecord(
            patient_id=r.alert.patient_id,
            patient_name=r.alert.patient_name,
            dept=r.alert.dept,
            cost=round(r.alert.cost, 2),
            standard=round(r.alert.standard, 2),
            ratio=round(r.alert.ratio, 4),
            level=r.alert.level,
            message=r.alert.message,
            timestamp=r.alert.timestamp,
            triggered_at=r.triggered_at,
            acknowledged_at=r.acknowledged_at,
            resolved_at=r.resolved_at,
            status=r.status,
        )
        for r in records
    ]


@app.post("/import/orders")
async def import_orders(file: UploadFile = File(...)):
    """导入HIS医嘱数据"""
    if _his_adapter is None:
        raise HTTPException(status_code=500, detail="数据适配器未初始化")

    try:
        # 读取上传的文件内容
        contents = await file.read()

        # 根据文件扩展名决定加载方式
        filename = file.filename or ""
        if filename.endswith(".csv"):
            import io
            df = pd.read_csv(io.BytesIO(contents))
        elif filename.endswith((".xlsx", ".xls")):
            import io
            df = pd.read_excel(io.BytesIO(contents))
        else:
            raise HTTPException(status_code=400, detail="不支持的文件格式，请上传 CSV 或 Excel 文件")

        # 解析数据为 PatientOrder 列表
        parsed_orders = _his_adapter._parse_dataframe(df)

        # 先用解析出的数据替换适配器中的订单（验证基于新数据）
        original_orders = _his_adapter.orders
        _his_adapter.orders = parsed_orders

        # 验证新导入的数据
        valid_orders, errors = _his_adapter.validate_orders()

        # 如果验证失败，恢复原有数据
        if len(errors) > 0:
            _his_adapter.orders = original_orders
            return ImportResult(
                success=False,
                message=f"数据验证失败，发现 {len(errors)} 个错误",
                records_count=len(parsed_orders),
                patient_count=len(set(o.patient_id for o in parsed_orders)),
                errors=errors[:20],
            )

        # 验证通过，数据已保存在 _his_adapter.orders 中
        return ImportResult(
            success=True,
            message="HIS医嘱数据导入成功",
            records_count=len(valid_orders),
            patient_count=len(set(o.patient_id for o in valid_orders)),
            errors=[],
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"导入失败: {str(e)}")


@app.get("/export/patient/{patient_id}/pdf")
async def export_patient_pdf(
    patient_id: str,
    auth_context: AuthContext = Depends(get_auth_context),
):
    """导出患者费用报告PDF"""
    if _cost_engine is None or _alert_engine is None:
        raise HTTPException(status_code=500, detail="数据未加载")

    # 检查患者是否存在
    if _his_adapter and patient_id not in _his_adapter.get_patient_ids():
        raise HTTPException(status_code=404, detail=f"未找到患者: {patient_id}")

    # 多租户检查
    if _his_adapter:
        orders = _his_adapter.get_orders_by_patient(patient_id)
        if orders:
            patient_dept = orders[0].dept
            if not auth_context.can_access_dept(patient_dept):
                raise HTTPException(
                    status_code=403,
                    detail=f"无权导出该患者数据（科室：{patient_dept}）"
                )

    # 获取患者详情
    patient_detail = _cost_engine.get_cost_summary_with_comparison(patient_id)
    if patient_detail is None:
        raise HTTPException(status_code=404, detail=f"无法获取患者 {patient_id} 的费用")

    # 生成PDF
    pdf_content = generate_patient_pdf(patient_detail)

    from fastapi.responses import StreamingResponse
    from io import BytesIO
    buffer = BytesIO(pdf_content)
    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=patient_{patient_id}_report.pdf"
        }
    )


@app.get("/export/dept/{dept}/pdf")
async def export_dept_pdf(
    dept: str,
    auth_context: AuthContext = Depends(get_auth_context),
):
    """导出门诊科室汇总PDF"""
    if _his_adapter is None or _cost_engine is None or _alert_engine is None:
        raise HTTPException(status_code=500, detail="数据未加载")

    # 多租户检查
    if not auth_context.can_access_dept(dept):
        raise HTTPException(
            status_code=403,
            detail=f"无权导出科室：{dept}的数据"
        )

    # 获取科室患者列表
    patient_ids = _his_adapter.get_patients_by_dept(dept)

    if not patient_ids:
        available_depts = _his_adapter.get_depts()
        raise HTTPException(
            status_code=404,
            detail=f"未找到科室: {dept}, 可用科室: {', '.join(available_depts)}"
        )

    # 构建科室汇总数据
    total_cost = 0.0
    total_standard = 0.0
    overbudget_count = 0
    alert_count = 0
    patients = []

    for pid in patient_ids:
        summary = _cost_engine.get_cost_summary(pid)
        if summary is None:
            continue

        total_cost += summary.total_cost
        total_standard += summary.drg_standard

        alert = _alert_engine.evaluate_patient(pid)
        alert_level = alert.level if alert else None

        if alert_level:
            alert_count += 1
        if summary.consumption_ratio >= 1.0:
            overbudget_count += 1

        patients.append({
            "patient_id": summary.patient_id,
            "patient_name": summary.patient_name,
            "days_in_hospital": summary.days_in_hospital,
            "total_cost": round(summary.total_cost, 2),
            "drg_standard": round(summary.drg_standard, 2),
            "consumption_ratio": round(summary.consumption_ratio, 4),
            "alert_level": alert_level,
        })

    patient_count = len(patients)
    avg_cost = total_cost / patient_count if patient_count > 0 else 0
    avg_ratio = total_cost / total_standard if total_standard > 0 else 0

    dept_summary = {
        "dept": dept,
        "patient_count": patient_count,
        "total_cost": round(total_cost, 2),
        "avg_cost": round(avg_cost, 2),
        "avg_consumption_ratio": round(avg_ratio, 4),
        "overbudget_count": overbudget_count,
        "alert_count": alert_count,
        "patients": patients,
    }

    # 获取科室预警
    alerts = _alert_engine.get_alerts_by_dept(dept)

    # 生成PDF
    pdf_content = generate_dept_pdf(dept, dept_summary, alerts)

    from fastapi.responses import StreamingResponse
    from io import BytesIO
    buffer = BytesIO(pdf_content)
    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=dept_{dept}_report.pdf"
        }
    )


@app.get("/export/alerts/pdf")
async def export_alerts_pdf(
    level: Optional[str] = Query(None, description="预警级别过滤: warning/critical/overbudget"),
    dept: Optional[str] = Query(None, description="科室过滤"),
    auth_context: AuthContext = Depends(get_auth_context),
):
    """导出全院预警报告PDF"""
    if _alert_engine is None:
        raise HTTPException(status_code=500, detail="预警引擎未初始化")

    # 多租户处理：非管理员只能导本科室数据
    if not (auth_context.is_admin or auth_context.dept is None):
        dept = auth_context.dept

    # 权限检查：非管理员不能导出其他科室
    if dept and not (auth_context.is_admin or auth_context.dept is None):
        if dept != auth_context.dept:
            raise HTTPException(status_code=403, detail="无权导出其他科室的预警报告")

    # 获取所有预警
    all_alerts = _alert_engine.get_all_alerts()

    # 多租户过滤
    if not (auth_context.is_admin or auth_context.dept is None):
        all_alerts = [a for a in all_alerts if a.dept == auth_context.dept]

    # 按科室过滤
    if dept:
        all_alerts = [a for a in all_alerts if a.dept == dept]

    # 按级别过滤
    if level:
        all_alerts = [a for a in all_alerts if a.level == level]

    # 构建过滤条件
    filters = {}
    if level:
        filters['level'] = level
    if dept:
        filters['dept'] = dept

    # 生成PDF
    pdf_content = generate_alerts_pdf(all_alerts, filters if filters else None)

    from fastapi.responses import StreamingResponse
    from io import BytesIO
    buffer = BytesIO(pdf_content)
    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={
            "Content-Disposition": "attachment; filename=alerts_report.pdf"
        }
    )


@app.post("/import/drg-weights")
async def import_drg_weights(file: UploadFile = File(...)):
    """导入DRG权重表"""
    if _drg_loader is None:
        raise HTTPException(status_code=500, detail="DRG加载器未初始化")

    try:
        # 读取上传的文件内容
        contents = await file.read()

        # 根据文件扩展名决定加载方式
        filename = file.filename or ""
        if filename.endswith(".csv"):
            import tempfile
            with tempfile.NamedTemporaryFile(mode='wb', suffix='.csv', delete=False) as tmp:
                tmp.write(contents)
                tmp_path = tmp.name
            _drg_loader.load_from_csv(tmp_path)
            os.unlink(tmp_path)
        elif filename.endswith((".xlsx", ".xls")):
            import tempfile
            with tempfile.NamedTemporaryFile(mode='wb', suffix='.xlsx', delete=False) as tmp:
                tmp.write(contents)
                tmp_path = tmp.name
            _drg_loader.load_from_excel(tmp_path)
            os.unlink(tmp_path)
        else:
            raise HTTPException(status_code=400, detail="不支持的文件格式，请上传 CSV 或 Excel 文件")

        return ImportResult(
            success=True,
            message="DRG权重表导入成功",
            records_count=len(_drg_loader.get_all_drg_codes()),
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"导入失败: {str(e)}")


@app.get("/import/status", response_model=ImportStatus)
async def get_import_status():
    """获取当前已加载数据的状态"""
    if _his_adapter is None or _drg_loader is None:
        raise HTTPException(status_code=500, detail="数据加载器未初始化")

    weight_table = _drg_loader.weight_table

    return ImportStatus(
        patients_count=_his_adapter.get_patient_count(),
        orders_count=_his_adapter.get_order_count(),
        drg_codes_count=len(_drg_loader.get_all_drg_codes()),
        drg_version=weight_table.version if weight_table else None,
        drg_region=weight_table.region if weight_table else None,
    )


@app.get("/health")
async def health_check():
    """健康检查端点"""
    return {
        "status": "ok",
        "version": "1.0.0",
        "loaded_patients": _his_adapter.get_patient_count() if _his_adapter else 0,
        "loaded_drg_codes": len(_drg_loader.get_all_drg_codes()) if _drg_loader else 0,
    }


@app.get("/info")
async def get_info():
    """获取项目信息"""
    return {
        "name": "DRG在途成本实时仪表盘",
        "version": "1.0.0",
        "description": "对接HIS医嘱数据和DRG权重表，按日计算患者在途成本，与DRG支付标准对比，超阈值时推送预警",
        "endpoints": {
            "patients": "GET /patients - 获取患者列表",
            "patient_detail": "GET /patients/{patient_id} - 获取患者费用详情",
            "departments": "GET /departments - 获取科室列表",
            "dept_summary": "GET /departments/{dept}/summary - 获取科室汇总",
            "alerts": "GET /alerts - 获取预警列表",
            "import_orders": "POST /import/orders - 导入HIS医嘱数据",
            "import_drg": "POST /import/drg-weights - 导入DRG权重表",
            "import_status": "GET /import/status - 获取导入状态",
            "health": "GET /health - 健康检查",
            "docs": "访问 /docs 查看完整API文档",
        },
    }
