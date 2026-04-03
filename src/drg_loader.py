"""DRG权重表加载器模块"""
import csv
from pathlib import Path
from typing import List, Optional, Dict
import pandas as pd

from .models import DRGWeightRecord, DRGWeightTable, PointPrice


class DRGWeightLoader:
    """DRG权重表加载器"""

    def __init__(self, config: Optional[Dict] = None):
        """初始化加载器

        Args:
            config: 配置字典，包含 drg_weight_table_path, point_price_path 等
        """
        self._weight_table: Optional[DRGWeightTable] = None
        self._point_prices: List[PointPrice] = []
        self._drg_code_to_record: Dict[str, DRGWeightRecord] = {}
        self._config = config or {}

    def load_from_csv(self, path: str) -> DRGWeightTable:
        """从CSV文件加载DRG权重表

        Args:
            path: CSV文件路径

        Returns:
            DRGWeightTable对象
        """
        records = []
        version = ""
        region = ""
        published_date = ""

        with open(path, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames or []

            # 检查是否有元数据行
            for row in reader:
                if 'version' in row and row['version'].strip():
                    version = row['version']
                    continue
                if 'region' in row and row['region'].strip():
                    region = row['region']
                    continue
                if 'published_date' in row and row['published_date'].strip():
                    published_date = row['published_date']
                    continue

                code = row.get('code', '').strip()
                name = row.get('name', '').strip()
                weight_str = row.get('weight', '0').strip()
                base_fee_str = row.get('base_fee', '0').strip()

                if not code:
                    continue

                try:
                    weight = float(weight_str) if weight_str else 0.0
                    base_fee = float(base_fee_str) if base_fee_str else 0.0
                except ValueError:
                    weight = 0.0
                    base_fee = 0.0

                records.append(DRGWeightRecord(
                    code=code,
                    name=name,
                    weight=weight,
                    base_fee=base_fee
                ))

        self._weight_table = DRGWeightTable(
            version=version or Path(path).stem,
            region=region,
            records=records,
            published_date=published_date
        )

        # 构建索引
        self._drg_code_to_record = {r.code: r for r in records}

        return self._weight_table

    def load_from_excel(self, path: str, sheet_name: str = 0) -> DRGWeightTable:
        """从Excel文件加载DRG权重表

        Args:
            path: Excel文件路径
            sheet_name: 工作表名称或索引

        Returns:
            DRGWeightTable对象
        """
        df = pd.read_excel(path, sheet_name=sheet_name)
        records = []

        for _, row in df.iterrows():
            code = str(row.get('code', '')).strip()
            name = str(row.get('name', '')).strip()
            weight_str = str(row.get('weight', '0')).strip()
            base_fee_str = str(row.get('base_fee', '0')).strip()

            if not code or code == 'nan':
                continue

            try:
                weight = float(weight_str) if weight_str and weight_str != 'nan' else 0.0
                base_fee = float(base_fee_str) if base_fee_str and base_fee_str != 'nan' else 0.0
            except ValueError:
                weight = 0.0
                base_fee = 0.0

            records.append(DRGWeightRecord(
                code=code,
                name=name,
                weight=weight,
                base_fee=base_fee
            ))

        self._weight_table = DRGWeightTable(
            version=Path(path).stem,
            region="",
            records=records,
            published_date=""
        )

        self._drg_code_to_record = {r.code: r for r in records}

        return self._weight_table

    def load_point_prices(self, path: str) -> List[PointPrice]:
        """加载点数单价配置

        Args:
            path: CSV文件路径

        Returns:
            PointPrice列表
        """
        self._point_prices = []

        try:
            df = pd.read_csv(path)
            for _, row in df.iterrows():
                province = str(row.get('province', '')).strip()
                city = str(row.get('city', '')).strip()
                price_str = str(row.get('price_per_point', '0')).strip()

                if not province:
                    continue

                try:
                    price = float(price_str) if price_str and price_str != 'nan' else 0.0
                except ValueError:
                    price = 0.0

                self._point_prices.append(PointPrice(
                    province=province,
                    city=city,
                    price_per_point=price
                ))
        except Exception:
            pass

        return self._point_prices

    def set_default_point_price(self, price_per_point: float, province: str = "默认", city: str = "默认"):
        """设置默认点数单价

        Args:
            price_per_point: 单点价格
            province: 省份名称
            city: 城市名称
        """
        self._point_prices = [PointPrice(
            province=province,
            city=city,
            price_per_point=price_per_point
        )]

    def get_payment_standard(self, drg_code: str, price_per_point: Optional[float] = None) -> Optional[float]:
        """获取DRG组支付标准

        计算公式：支付标准 = weight × price_per_point

        Args:
            drg_code: DRG编码
            price_per_point: 点数单价，若不提供则使用默认/第一个

        Returns:
            支付标准金额，若未找到DRG编码返回None
        """
        record = self._drg_code_to_record.get(drg_code)
        if record is None:
            return None

        if price_per_point is None:
            if self._point_prices:
                price_per_point = self._point_prices[0].price_per_point
            else:
                price_per_point = 100.0  # 默认值

        return record.weight * price_per_point

    def get_all_drg_codes(self) -> List[str]:
        """获取所有DRG编码列表

        Returns:
            DRG编码列表
        """
        return list(self._drg_code_to_record.keys())

    def get_drg_info(self, drg_code: str) -> Optional[DRGWeightRecord]:
        """获取DRG详细信息

        Args:
            drg_code: DRG编码

        Returns:
            DRGWeightRecord对象，若未找到返回None
        """
        return self._drg_code_to_record.get(drg_code)

    @property
    def weight_table(self) -> Optional[DRGWeightTable]:
        """获取当前加载的权重表"""
        return self._weight_table

    @property
    def point_prices(self) -> List[PointPrice]:
        """获取当前加载的点数单价列表"""
        return self._point_prices

    def get_all_records(self) -> List[DRGWeightRecord]:
        """获取所有DRG记录"""
        if self._weight_table:
            return self._weight_table.records
        return []
