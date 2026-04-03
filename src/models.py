"""数据模型定义模块"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional


@dataclass
class DRGWeightRecord:
    """单条DRG权重记录"""
    code: str          # DRG编码，如 "AB19"
    name: str          # DRG名称，如 "急性心肌梗死"
    weight: float      # 权重，如 1.5
    base_fee: float    # 基础费用，如 5000.0


@dataclass
class DRGWeightTable:
    """DRG权重表"""
    version: str       # 版本号，如 "2024版"
    region: str        # 地区，如 "北京市"
    records: List[DRGWeightRecord] = field(default_factory=list)
    published_date: str = ""  # 发布日期，如 "2024-01-01"


@dataclass
class PointPrice:
    """点数单价配置"""
    province: str      # 省份，如 "北京市"
    city: str          # 城市，如 "北京市"
    price_per_point: float  # 单点价格，如 100.0 元/点


@dataclass
class PatientOrder:
    """患者医嘱记录"""
    patient_id: str       # 患者ID
    patient_name: str     # 患者姓名
    dept: str              # 科室，如 "心内科"
    admission_date: str   # 入院日期，如 "2024-01-15"
    order_date: str       # 医嘱日期，如 "2024-01-16"
    item_code: str        # 项目编码
    item_name: str        # 项目名称
    category: str          # 费用类别：药品、检验、手术、耗材、护理
    unit_price: float     # 单价
    quantity: float       # 数量
    total_price: float    # 总价
    drg_code: Optional[str] = None  # DRG编码（可选）


@dataclass
class Alert:
    """预警记录"""
    patient_id: str
    patient_name: str
    dept: str
    cost: float           # 当前在途成本
    standard: float        # DRG支付标准
    ratio: float           # 消耗比例
    level: str             # 预警级别：warning/critical/overbudget
    message: str           # 预警信息
    timestamp: str = ""   # 触发时间


@dataclass
class AlertRecord:
    """预警历史记录"""
    alert: Alert
    triggered_at: str = ""     # 触发时间
    acknowledged_at: Optional[str] = None  # 确认时间
    resolved_at: Optional[str] = None    # 解决时间
    status: str = "active"     # 状态：active/acknowledged/resolved
