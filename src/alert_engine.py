"""预警规则引擎模块"""
from datetime import datetime
from typing import List, Optional, Dict
from collections import defaultdict
import yaml
import os

from .models import Alert, AlertRecord
from .cost_engine import CostEngine


class AlertThresholds:
    """预警阈值配置"""

    def __init__(self, warning: float = 0.7, critical: float = 0.9, overbudget: float = 1.0):
        self.warning = warning
        self.critical = critical
        self.overbudget = overbudget


class AlertEngine:
    """预警规则引擎"""

    def __init__(self, cost_engine: CostEngine, config_path: str = "config.yaml"):
        """初始化预警引擎

        Args:
            cost_engine: 成本计算引擎实例
            config_path: 配置文件路径
        """
        self._cost_engine = cost_engine
        self._config_path = config_path
        self._thresholds = AlertThresholds()
        self._alert_history: List[Alert] = []
        self.load_thresholds()

    def load_thresholds(self) -> AlertThresholds:
        """从配置文件加载预警阈值

        Returns:
            AlertThresholds对象
        """
        if os.path.exists(self._config_path):
            with open(self._config_path, "r", encoding="utf-8") as f:
                config = yaml.safe_load(f)
                alert_config = config.get("alert_thresholds", {})
                self._thresholds = AlertThresholds(
                    warning=alert_config.get("warning", 0.7),
                    critical=alert_config.get("critical", 0.9),
                    overbudget=alert_config.get("overbudget", 1.0),
                )
        return self._thresholds

    def _evaluate_ratio_level(self, ratio: float) -> str:
        """根据消耗比例判断预警级别

        Args:
            ratio: 消耗比例

        Returns:
            预警级别：warning/critical/overbudget
        """
        if ratio >= self._thresholds.overbudget:
            return "overbudget"
        elif ratio >= self._thresholds.critical:
            return "critical"
        elif ratio >= self._thresholds.warning:
            return "warning"
        return ""

    def _generate_alert_message(self, patient_name: str, cost: float, standard: float, ratio: float, level: str) -> str:
        """生成预警消息

        Args:
            patient_name: 患者姓名
            cost: 当前费用
            standard: DRG标准
            ratio: 消耗比例
            level: 预警级别

        Returns:
            预警消息文本
        """
        remaining = standard - cost
        if level == "overbudget":
            excess = cost - standard
            return f"患者 {patient_name} 已超支 {excess:.2f} 元（消耗比例 {ratio:.1%}）"
        elif level == "critical":
            return f"患者 {patient_name} 费用消耗比例达到 {ratio:.1%}，接近超支，剩余 {remaining:.2f} 元"
        elif level == "warning":
            return f"患者 {patient_name} 费用消耗比例达到 {ratio:.1%}，请关注，剩余 {remaining:.2f} 元"
        return ""

    def evaluate_patient(self, patient_id: str) -> Optional[Alert]:
        """评估单个患者是否触发预警

        Args:
            patient_id: 患者ID

        Returns:
            Alert对象，若无需预警返回None
        """
        summary = self._cost_engine.get_cost_summary(patient_id)
        if summary is None:
            return None

        ratio = summary.consumption_ratio
        if ratio is None or ratio < self._thresholds.warning:
            return None

        level = self._evaluate_ratio_level(ratio)
        if not level:
            return None

        message = self._generate_alert_message(
            summary.patient_name,
            summary.total_cost,
            summary.drg_standard,
            ratio,
            level,
        )

        alert = Alert(
            patient_id=patient_id,
            patient_name=summary.patient_name,
            dept=summary.dept,
            cost=summary.total_cost,
            standard=summary.drg_standard,
            ratio=ratio,
            level=level,
            message=message,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        return alert

    def get_all_alerts(self) -> List[Alert]:
        """获取所有触发预警的患者

        Returns:
            Alert列表
        """
        alerts: List[Alert] = []
        patient_ids = self._cost_engine._his_adapter.get_patient_ids()

        for patient_id in patient_ids:
            alert = self.evaluate_patient(patient_id)
            if alert:
                alerts.append(alert)

        self._alert_history = alerts
        return alerts

    def get_alerts_by_dept(self, dept: str) -> List[Alert]:
        """获取指定科室的预警列表

        Args:
            dept: 科室名称

        Returns:
            该科室的Alert列表
        """
        all_alerts = self.get_all_alerts()
        return [alert for alert in all_alerts if alert.dept == dept]

    def get_alert_summary(self) -> Dict:
        """获取预警统计信息

        Returns:
            包含各level数量和按科室分布的字典
        """
        all_alerts = self.get_all_alerts()

        # 按级别统计
        level_counts: Dict[str, int] = defaultdict(int)
        for alert in all_alerts:
            level_counts[alert.level] += 1

        # 按科室统计
        dept_counts: Dict[str, int] = defaultdict(int)
        dept_details: Dict[str, List[Dict]] = defaultdict(list)

        for alert in all_alerts:
            dept_counts[alert.dept] += 1
            dept_details[alert.dept].append({
                "patient_id": alert.patient_id,
                "patient_name": alert.patient_name,
                "level": alert.level,
                "ratio": alert.ratio,
            })

        return {
            "total": len(all_alerts),
            "by_level": dict(level_counts),
            "by_dept": dict(dept_counts),
            "dept_details": dict(dept_details),
            "thresholds": {
                "warning": self._thresholds.warning,
                "critical": self._thresholds.critical,
                "overbudget": self._thresholds.overbudget,
            },
        }
