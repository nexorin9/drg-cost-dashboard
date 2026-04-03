"""HIS医嘱数据适配器模块"""
import csv
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple, Dict

import pandas as pd

from .models import PatientOrder


class HISDataAdapter:
    """HIS医嘱数据适配器，负责加载和验证HIS医嘱数据"""

    def __init__(self):
        self.orders: List[PatientOrder] = []

    def load_orders_from_csv(self, path: str) -> List[PatientOrder]:
        """从CSV文件加载医嘱数据"""
        df = pd.read_csv(path)
        return self._parse_dataframe(df)

    def load_orders_from_excel(self, path: str) -> List[PatientOrder]:
        """从Excel文件加载医嘱数据"""
        df = pd.read_excel(path)
        return self._parse_dataframe(df)

    def _parse_dataframe(self, df: pd.DataFrame) -> List[PatientOrder]:
        """解析DataFrame为PatientOrder列表"""
        orders = []
        for _, row in df.iterrows():
            try:
                order = PatientOrder(
                    patient_id=str(row.get("patient_id", "")),
                    patient_name=str(row.get("patient_name", "")),
                    dept=str(row.get("dept", "")),
                    admission_date=str(row.get("admission_date", "")),
                    order_date=str(row.get("order_date", "")),
                    item_code=str(row.get("item_code", "")),
                    item_name=str(row.get("item_name", "")),
                    category=str(row.get("category", "")),
                    unit_price=float(row.get("unit_price", 0)),
                    quantity=float(row.get("quantity", 0)),
                    total_price=float(row.get("total_price", 0)),
                    drg_code=str(row.get("drg_code", "")) if pd.notna(row.get("drg_code")) else None,
                )
                orders.append(order)
            except (ValueError, TypeError) as e:
                # 跳过解析失败的行
                continue
        self.orders = orders
        return orders

    def validate_orders(self) -> Tuple[List[PatientOrder], List[str]]:
        """验证医嘱数据，返回(有效订单, 错误列表)"""
        valid_orders = []
        errors = []

        required_fields = ["patient_id", "patient_name", "dept", "admission_date",
                          "order_date", "item_code", "item_name", "category",
                          "unit_price", "quantity", "total_price"]

        for idx, order in enumerate(self.orders):
            row_errors = []

            # 检查必填字段非空
            if not order.patient_id:
                row_errors.append(f"行{idx+2}: patient_id不能为空")
            if not order.patient_name:
                row_errors.append(f"行{idx+2}: patient_name不能为空")
            if not order.dept:
                row_errors.append(f"行{idx+2}: dept不能为空")
            if not order.admission_date:
                row_errors.append(f"行{idx+2}: admission_date不能为空")
            if not order.order_date:
                row_errors.append(f"行{idx+2}: order_date不能为空")
            if not order.item_code:
                row_errors.append(f"行{idx+2}: item_code不能为空")
            if not order.item_name:
                row_errors.append(f"行{idx+2}: item_name不能为空")
            if not order.category:
                row_errors.append(f"行{idx+2}: category不能为空")

            # 检查日期格式
            if order.admission_date:
                if not self._is_valid_date(order.admission_date):
                    row_errors.append(f"行{idx+2}: admission_date格式无效(需YYYY-MM-DD)")
            if order.order_date:
                if not self._is_valid_date(order.order_date):
                    row_errors.append(f"行{idx+2}: order_date格式无效(需YYYY-MM-DD)")

            # 检查数值字段
            if order.unit_price < 0:
                row_errors.append(f"行{idx+2}: unit_price不能为负数")
            if order.quantity <= 0:
                row_errors.append(f"行{idx+2}: quantity必须大于0")
            if order.total_price < 0:
                row_errors.append(f"行{idx+2}: total_price不能为负数")

            # 检查总价与单价的逻辑一致性（允许小幅浮点误差）
            expected_total = order.unit_price * order.quantity
            if abs(order.total_price - expected_total) > 0.01:
                row_errors.append(f"行{idx+2}: total_price({order.total_price})与unit_price*quantity({expected_total:.2f})不一致")

            if row_errors:
                errors.extend(row_errors)
            else:
                valid_orders.append(order)

        self.orders = valid_orders
        return valid_orders, errors

    def _is_valid_date(self, date_str: str) -> bool:
        """检查日期格式是否有效"""
        try:
            datetime.strptime(date_str, "%Y-%m-%d")
            return True
        except ValueError:
            try:
                datetime.strptime(date_str, "%Y/%m/%d")
                return True
            except ValueError:
                return False

    def get_patient_ids(self) -> List[str]:
        """返回所有患者ID去重列表"""
        return list(set(order.patient_id for order in self.orders if order.patient_id))

    def get_orders_by_patient(self, patient_id: str) -> List[PatientOrder]:
        """返回该患者所有医嘱"""
        return [order for order in self.orders if order.patient_id == patient_id]

    def get_orders_by_dept(self, dept: str) -> List[PatientOrder]:
        """返回该科室所有医嘱"""
        return [order for order in self.orders if order.dept == dept]

    def get_patients_by_dept(self, dept: str) -> List[str]:
        """返回该科室所有患者ID列表（去重）"""
        return list(set(order.patient_id for order in self.orders if order.dept == dept))

    def get_depts(self) -> List[str]:
        """返回所有科室列表（去重）"""
        return list(set(order.dept for order in self.orders if order.dept))

    def get_order_count(self) -> int:
        """返回医嘱总条数"""
        return len(self.orders)

    def get_patient_count(self) -> int:
        """返回患者总人数"""
        return len(self.get_patient_ids())
