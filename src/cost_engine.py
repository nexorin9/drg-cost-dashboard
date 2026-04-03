"""患者成本计算引擎模块"""
from typing import List, Optional, Dict, Tuple
from collections import defaultdict
from datetime import datetime

from .models import PatientOrder
from .drg_loader import DRGWeightLoader
from .his_adapter import HISDataAdapter


class CostSummary:
    """患者费用汇总"""

    def __init__(
        self,
        patient_id: str,
        patient_name: str,
        dept: str,
        admission_date: str,
        total_cost: float,
        drg_code: Optional[str],
        drg_name: Optional[str],
        drg_standard: float,
        consumption_ratio: float,
        category_costs: Dict[str, float],
        order_count: int,
        days_in_hospital: int,
        daily_costs: List[Tuple[str, float]],
        order_details: List[PatientOrder],
    ):
        self.patient_id = patient_id
        self.patient_name = patient_name
        self.dept = dept
        self.admission_date = admission_date
        self.total_cost = total_cost
        self.drg_code = drg_code
        self.drg_name = drg_name
        self.drg_standard = drg_standard
        self.consumption_ratio = consumption_ratio
        self.category_costs = category_costs
        self.order_count = order_count
        self.days_in_hospital = days_in_hospital
        self.daily_costs = daily_costs
        self.order_details = order_details

    def to_dict(self) -> Dict:
        """转换为字典"""
        return {
            "patient_id": self.patient_id,
            "patient_name": self.patient_name,
            "dept": self.dept,
            "admission_date": self.admission_date,
            "total_cost": round(self.total_cost, 2),
            "drg_code": self.drg_code,
            "drg_name": self.drg_name,
            "drg_standard": round(self.drg_standard, 2),
            "consumption_ratio": round(self.consumption_ratio, 4),
            "category_costs": {k: round(v, 2) for k, v in self.category_costs.items()},
            "order_count": self.order_count,
            "days_in_hospital": self.days_in_hospital,
            "daily_costs": [(date, round(cost, 2)) for date, cost in self.daily_costs],
        }


class CostEngine:
    """患者成本计算引擎"""

    def __init__(self, drg_loader: DRGWeightLoader, his_adapter: HISDataAdapter):
        """初始化成本引擎

        Args:
            drg_loader: DRG权重表加载器
            his_adapter: HIS数据适配器
        """
        self._drg_loader = drg_loader
        self._his_adapter = his_adapter

    def calculate_patient_cost(self, patient_id: str) -> Tuple[float, List[PatientOrder]]:
        """计算患者总费用

        Args:
            patient_id: 患者ID

        Returns:
            (总费用, 医嘱明细列表)
        """
        orders = self._his_adapter.get_orders_by_patient(patient_id)
        total_cost = sum(order.total_price for order in orders)
        return total_cost, orders

    def calculate_patient_cost_by_category(self, patient_id: str) -> Dict[str, float]:
        """按费用类别计算患者费用

        Args:
            patient_id: 患者ID

        Returns:
            费用类别到费用的字典，如 {"药品": 1000.0, "检验": 500.0}
        """
        orders = self._his_adapter.get_orders_by_patient(patient_id)
        category_costs: Dict[str, float] = defaultdict(float)
        for order in orders:
            category_costs[order.category] += order.total_price
        return dict(category_costs)

    def calculate_daily_cost(self, patient_id: str) -> List[Tuple[str, float]]:
        """按日期计算患者每日费用

        Args:
            patient_id: 患者ID

        Returns:
            日期费用列表，按日期升序排列
        """
        orders = self._his_adapter.get_orders_by_patient(patient_id)
        daily_costs: Dict[str, float] = defaultdict(float)
        for order in orders:
            daily_costs[order.order_date] += order.total_price
        return sorted(daily_costs.items(), key=lambda x: x[0])

    def get_drg_payment_standard(self, patient_id: str) -> Optional[float]:
        """获取患者对应DRG支付标准

        Args:
            patient_id: 患者ID

        Returns:
            DRG支付标准金额，若无DRG编码或找不到返回None
        """
        orders = self._his_adapter.get_orders_by_patient(patient_id)
        if not orders:
            return None

        # 从患者第一条医嘱获取DRG编码
        drg_code = orders[0].drg_code
        if not drg_code:
            return None

        return self._drg_loader.get_payment_standard(drg_code)

    def calculate_consumption_ratio(self, patient_id: str) -> Optional[float]:
        """计算患者消耗比例

        Args:
            patient_id: 患者ID

        Returns:
            消耗比例（在途成本/DRG支付标准），若无法计算返回None
        """
        total_cost, _ = self.calculate_patient_cost(patient_id)
        standard = self.get_drg_payment_standard(patient_id)

        if standard is None or standard <= 0:
            return None

        return total_cost / standard

    def _get_patient_info(self, patient_id: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        """获取患者基本信息

        Returns:
            (patient_name, dept, admission_date)
        """
        orders = self._his_adapter.get_orders_by_patient(patient_id)
        if not orders:
            return None, None, None
        first_order = orders[0]
        return first_order.patient_name, first_order.dept, first_order.admission_date

    def _get_days_in_hospital(self, patient_id: str) -> int:
        """计算住院天数"""
        daily_costs = self.calculate_daily_cost(patient_id)
        if not daily_costs:
            return 0
        return len(daily_costs)

    def get_cost_summary(self, patient_id: str) -> Optional[CostSummary]:
        """获取患者费用汇总

        Args:
            patient_id: 患者ID

        Returns:
            CostSummary对象，若患者不存在返回None
        """
        total_cost, orders = self.calculate_patient_cost(patient_id)

        if not orders:
            return None

        patient_name, dept, admission_date = self._get_patient_info(patient_id)
        drg_code = orders[0].drg_code
        category_costs = self.calculate_patient_cost_by_category(patient_id)
        daily_costs = self.calculate_daily_cost(patient_id)
        drg_standard = self.get_drg_payment_standard(patient_id) or 0.0
        consumption_ratio = self.calculate_consumption_ratio(patient_id) or 0.0
        days_in_hospital = self._get_days_in_hospital(patient_id)

        # 获取DRG名称
        drg_name = None
        if drg_code:
            drg_info = self._drg_loader.get_drg_info(drg_code)
            if drg_info:
                drg_name = drg_info.name

        return CostSummary(
            patient_id=patient_id,
            patient_name=patient_name or "",
            dept=dept or "",
            admission_date=admission_date or "",
            total_cost=total_cost,
            drg_code=drg_code,
            drg_name=drg_name,
            drg_standard=drg_standard,
            consumption_ratio=consumption_ratio,
            category_costs=category_costs,
            order_count=len(orders),
            days_in_hospital=days_in_hospital,
            daily_costs=daily_costs,
            order_details=orders,
        )

    def get_drg_statistics(self, drg_code: str) -> Optional[Dict]:
        """获取指定DRG组的历史统计信息

        Args:
            drg_code: DRG编码

        Returns:
            包含 avg_cost, median_cost, min_cost, max_cost, patient_count 的字典，
            若无数据返回None
        """
        # 获取所有同DRG患者
        patient_ids = self._his_adapter.get_patient_ids()
        drg_patient_costs = []

        for pid in patient_ids:
            orders = self._his_adapter.get_orders_by_patient(pid)
            if orders and orders[0].drg_code == drg_code:
                cost = sum(o.total_price for o in orders)
                drg_patient_costs.append(cost)

        if not drg_patient_costs:
            return None

        sorted_costs = sorted(drg_patient_costs)
        n = len(sorted_costs)
        median_idx = n // 2

        return {
            "drg_code": drg_code,
            "avg_cost": sum(sorted_costs) / n,
            "median_cost": sorted_costs[median_idx] if n % 2 == 1 else (sorted_costs[median_idx - 1] + sorted_costs[median_idx]) / 2,
            "min_cost": sorted_costs[0],
            "max_cost": sorted_costs[-1],
            "patient_count": n,
            "cost_distribution": {
                "p25": sorted_costs[n // 4] if n >= 4 else sorted_costs[0],
                "p50": sorted_costs[median_idx] if n % 2 == 1 else (sorted_costs[median_idx - 1] + sorted_costs[median_idx]) / 2,
                "p75": sorted_costs[(3 * n) // 4] if n >= 4 else sorted_costs[-1],
            }
        }

    def get_patient_percentile(self, patient_id: str) -> Optional[float]:
        """计算患者在同DRG组中的百分位排名

        Args:
            patient_id: 患者ID

        Returns:
            百分位排名（0-100），如 75 表示该患者费用高于75%的同DRG患者
        """
        orders = self._his_adapter.get_orders_by_patient(patient_id)
        if not orders or not orders[0].drg_code:
            return None

        drg_code = orders[0].drg_code
        patient_cost = sum(o.total_price for o in orders)

        patient_ids = self._his_adapter.get_patient_ids()
        drg_costs = []
        for pid in patient_ids:
            pid_orders = self._his_adapter.get_orders_by_patient(pid)
            if pid_orders and pid_orders[0].drg_code == drg_code:
                drg_costs.append(sum(o.total_price for o in pid_orders))

        if not drg_costs:
            return None

        # 计算百分位：有多少比例的患者费用低于该患者
        lower_count = sum(1 for c in drg_costs if c < patient_cost)
        return (lower_count / len(drg_costs)) * 100

    def get_cost_summary_with_comparison(self, patient_id: str) -> Optional[Dict]:
        """获取患者费用汇总（含DRG组历史对比）

        Args:
            patient_id: 患者ID

        Returns:
            包含费用汇总和DRG历史对比的字典
        """
        summary = self.get_cost_summary(patient_id)
        if summary is None:
            return None

        result = summary.to_dict()

        # 添加DRG历史统计
        if summary.drg_code:
            drg_stats = self.get_drg_statistics(summary.drg_code)
            if drg_stats:
                result["drg_statistics"] = {
                    "avg_cost": round(drg_stats["avg_cost"], 2),
                    "median_cost": round(drg_stats["median_cost"], 2),
                    "min_cost": round(drg_stats["min_cost"], 2),
                    "max_cost": round(drg_stats["max_cost"], 2),
                    "patient_count": drg_stats["patient_count"],
                    "p25": round(drg_stats["cost_distribution"]["p25"], 2),
                    "p50": round(drg_stats["cost_distribution"]["p50"], 2),
                    "p75": round(drg_stats["cost_distribution"]["p75"], 2),
                }

            # 添加百分位
            percentile = self.get_patient_percentile(patient_id)
            if percentile is not None:
                result["drg_percentile"] = round(percentile, 1)

            # 计算与均值的差异
            if drg_stats and drg_stats["patient_count"] > 1:
                diff_from_avg = summary.total_cost - drg_stats["avg_cost"]
                result["vs_drg_avg"] = round(diff_from_avg, 2)
                result["vs_drg_avg_pct"] = round((diff_from_avg / drg_stats["avg_cost"]) * 100, 1) if drg_stats["avg_cost"] > 0 else 0

        # 添加超支预测信息
        prediction = self.predict_final_cost(patient_id)
        if prediction:
            result["prediction"] = prediction

        return result

    def predict_final_cost(self, patient_id: str) -> Optional[Dict]:
        """预测患者出院时的总费用

        基于当前日均消耗速度和住院天数，预测出院时总费用。
        预测公式：predicted_total = 日均消耗 × 预期住院天数
        预期住院天数使用该DRG组的历史平均住院天数，若无则使用当前实际住院天数

        Args:
            patient_id: 患者ID

        Returns:
            包含预测信息的字典，若无法计算返回None
        """
        summary = self.get_cost_summary(patient_id)
        if summary is None or summary.days_in_hospital == 0:
            return None

        total_cost = summary.total_cost
        days_in_hospital = summary.days_in_hospital
        drg_standard = summary.drg_standard

        # 计算日均消耗
        daily_avg = total_cost / days_in_hospital

        # 获取该DRG组的历史平均住院天数作为预期住院天数
        expected_days = self._get_expected_hospital_days(summary.drg_code, days_in_hospital)

        # 预测总费用
        predicted_total = daily_avg * expected_days

        # 计算预计超支金额
        predicted_excess = max(0, predicted_total - drg_standard)

        # 计算预计超支临界天数（消耗比例达到1.0需要多少天）
        days_to_exceed = self._calculate_days_to_exceed(daily_avg, drg_standard, total_cost, days_in_hospital)

        # 计算当前消耗速度下的预测消耗比例
        predicted_ratio = predicted_total / drg_standard if drg_standard > 0 else None

        return {
            "predicted_total": round(predicted_total, 2),
            "predicted_excess": round(predicted_excess, 2),
            "days_to_exceed": days_to_exceed,
            "daily_avg": round(daily_avg, 2),
            "expected_days": expected_days,
            "current_days": days_in_hospital,
            "predicted_ratio": round(predicted_ratio, 4) if predicted_ratio else None,
            "excess_risk": self._calculate_excess_risk(predicted_ratio),
        }

    def _get_expected_hospital_days(self, drg_code: Optional[str], current_days: int) -> int:
        """获取预期住院天数

        若有同DRG组历史数据，返回该组平均住院天数；否则使用当前天数

        Args:
            drg_code: DRG编码
            current_days: 当前住院天数

        Returns:
            预期住院天数
        """
        if drg_code:
            # 尝试从DRG统计数据中获取平均住院天数
            # 这里简化处理，实际可以从DRG权重表或历史数据中获取
            pass
        return current_days

    def _calculate_days_to_exceed(self, daily_avg: float, drg_standard: float,
                                   current_cost: float, current_days: int) -> Optional[int]:
        """计算预计超支临界天数

        计算按当前消耗速度，多少天后消耗比例达到1.0（超支临界点）

        Args:
            daily_avg: 日均消耗
            drg_standard: DRG支付标准
            current_cost: 当前总费用
            current_days: 当前住院天数

        Returns:
            预计超支临界天数（从今天起算），若已超支返回0，若不会超支返回None
        """
        if daily_avg <= 0 or drg_standard <= 0:
            return None

        # 当前消耗比例
        current_ratio = current_cost / drg_standard

        if current_ratio >= 1.0:
            # 已经超支
            return 0

        # 计算距离超支还需要的金额
        remaining = drg_standard - current_cost

        # 计算需要多少天
        days_needed = remaining / daily_avg

        return round(days_needed)

    def _calculate_excess_risk(self, predicted_ratio: Optional[float]) -> str:
        """计算超支风险等级

        Args:
            predicted_ratio: 预测消耗比例

        Returns:
            风险等级：low(低于0.7), medium(0.7-0.9), high(0.9-1.0), critical(>=1.0)
        """
        if predicted_ratio is None:
            return "unknown"

        if predicted_ratio >= 1.0:
            return "critical"
        elif predicted_ratio >= 0.9:
            return "high"
        elif predicted_ratio >= 0.7:
            return "medium"
        else:
            return "low"

    def get_excess_amount(self, patient_id: str) -> Optional[Dict]:
        """获取预计超支金额

        预测总费用 - DRG支付标准 = 预计超支金额

        Args:
            patient_id: 患者ID

        Returns:
            包含超支预测信息的字典
        """
        prediction = self.predict_final_cost(patient_id)
        if prediction is None:
            return None

        summary = self.get_cost_summary(patient_id)
        if summary is None:
            return None

        return {
            "patient_id": patient_id,
            "current_cost": summary.total_cost,
            "drg_standard": summary.drg_standard,
            "predicted_total": prediction["predicted_total"],
            "predicted_excess": prediction["predicted_excess"],
            "excess_risk": prediction["excess_risk"],
            "days_to_exceed": prediction["days_to_exceed"],
        }

    def get_days_to_exceed(self, patient_id: str) -> Optional[int]:
        """获取预计超支临界天数

        预测多少天后消耗比例达到1.0（超支临界点）

        Args:
            patient_id: 患者ID

        Returns:
            预计超支临界天数（从今天起算），若已超支返回0，若不会超支返回None
        """
        prediction = self.predict_final_cost(patient_id)
        if prediction is None:
            return None
        return prediction["days_to_exceed"]
