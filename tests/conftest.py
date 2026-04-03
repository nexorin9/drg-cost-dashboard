"""Pytest配置和共享Fixture"""
import os
import sys
import pytest
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# 数据文件路径
DATA_DIR = project_root / "data"
DRG_WEIGHTS_CSV = DATA_DIR / "sample_drg_weights.csv"
POINT_PRICE_CSV = DATA_DIR / "sample_point_price.csv"
HIS_ORDERS_CSV = DATA_DIR / "sample_his_orders.csv"
CONFIG_YAML = project_root / "config.yaml"


@pytest.fixture
def data_dir():
    """返回数据目录路径"""
    return DATA_DIR


@pytest.fixture
def drg_weights_csv():
    """返回DRG权重表CSV文件路径"""
    return str(DRG_WEIGHTS_CSV)


@pytest.fixture
def point_price_csv():
    """返回点数单价CSV文件路径"""
    return str(POINT_PRICE_CSV)


@pytest.fixture
def his_orders_csv():
    """返回HIS医嘱CSV文件路径"""
    return str(HIS_ORDERS_CSV)


@pytest.fixture
def config_yaml():
    """返回配置文件路径"""
    return str(CONFIG_YAML)


@pytest.fixture
def drg_loader():
    """返回初始化好的DRGWeightLoader实例"""
    from src.drg_loader import DRGWeightLoader

    loader = DRGWeightLoader()
    loader.load_from_csv(str(DRG_WEIGHTS_CSV))
    loader.load_point_prices(str(POINT_PRICE_CSV))
    return loader


@pytest.fixture
def his_adapter():
    """返回初始化好的HISDataAdapter实例"""
    from src.his_adapter import HISDataAdapter

    adapter = HISDataAdapter()
    adapter.load_orders_from_csv(str(HIS_ORDERS_CSV))
    return adapter


@pytest.fixture
def cost_engine(drg_loader, his_adapter):
    """返回初始化好的CostEngine实例"""
    from src.cost_engine import CostEngine

    return CostEngine(drg_loader, his_adapter)


@pytest.fixture
def alert_engine(cost_engine, config_yaml):
    """返回初始化好的AlertEngine实例"""
    from src.alert_engine import AlertEngine

    return AlertEngine(cost_engine, str(config_yaml))


@pytest.fixture
def sample_patient_ids():
    """返回示例患者ID列表"""
    return ["P001", "P002", "P003", "P004", "P005", "P006", "P007", "P008", "P009", "P010", "P011", "P012"]


@pytest.fixture
def normal_patient_id():
    """返回正常费用患者ID（消耗比例最低）"""
    return "P004"  # 赵敏，消耗比例 5.6145


@pytest.fixture
def overbudget_patient_id():
    """返回超支患者ID（消耗比例最高）"""
    return "P005"  # 陈军，消耗比例 122.9670