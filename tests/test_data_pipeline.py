"""数据管道测试 - 测试DRGWeightLoader和HISDataAdapter的加载功能"""
import pytest
from src.drg_loader import DRGWeightLoader
from src.his_adapter import HISDataAdapter


class TestDRGWeightLoader:
    """DRG权重表加载器测试"""

    def test_load_from_csv(self, drg_weights_csv):
        """测试从CSV文件加载DRG权重表"""
        loader = DRGWeightLoader()
        table = loader.load_from_csv(drg_weights_csv)

        assert table is not None
        assert len(table.records) > 0
        print(f"  加载了 {len(table.records)} 条DRG记录")

    def test_load_point_prices(self, point_price_csv):
        """测试加载点数单价配置"""
        loader = DRGWeightLoader()
        loader.load_point_prices(point_price_csv)

        assert len(loader.point_prices) > 0
        # 检查点数单价值合理
        for pp in loader.point_prices:
            assert pp.price_per_point > 0
        print(f"  加载了 {len(loader.point_prices)} 个省市的点数单价")

    def test_get_payment_standard(self, drg_loader):
        """测试获取DRG支付标准"""
        # AB19: 权重1.85, 点数单价110（北京）
        standard = drg_loader.get_payment_standard("AB19")
        assert standard is not None
        expected = 1.85 * 110.0  # 203.5
        assert abs(standard - expected) < 0.01

    def test_get_payment_standard_not_found(self, drg_loader):
        """测试获取不存在的DRG编码"""
        standard = drg_loader.get_payment_standard("INVALID")
        assert standard is None

    def test_get_all_drg_codes(self, drg_loader):
        """测试获取所有DRG编码"""
        codes = drg_loader.get_all_drg_codes()
        assert len(codes) > 0
        assert "AB19" in codes
        assert "FB19" in codes
        assert "PJ13" in codes
        print(f"  共 {len(codes)} 个DRG编码")

    def test_get_drg_info(self, drg_loader):
        """测试获取DRG详细信息"""
        info = drg_loader.get_drg_info("AB19")
        assert info is not None
        assert info.code == "AB19"
        assert info.name == "急性心肌梗死伴支架植入"
        assert info.weight == 1.85


class TestHISDataAdapter:
    """HIS数据适配器测试"""

    def test_load_orders_from_csv(self, his_orders_csv):
        """测试从CSV文件加载医嘱数据"""
        adapter = HISDataAdapter()
        orders = adapter.load_orders_from_csv(his_orders_csv)

        assert len(orders) > 0
        print(f"  加载了 {len(orders)} 条医嘱记录")

    def test_validate_orders(self, his_adapter):
        """测试医嘱数据验证"""
        valid_orders, errors = his_adapter.validate_orders()

        assert len(valid_orders) > 0
        # 验证通过应该没有严重错误（warnings可以接受）
        print(f"  有效医嘱: {len(valid_orders)}, 错误: {len(errors)}")

    def test_get_patient_ids(self, his_adapter):
        """测试获取所有患者ID"""
        patient_ids = his_adapter.get_patient_ids()
        assert len(patient_ids) > 0
        print(f"  共 {len(patient_ids)} 名患者")

    def test_get_orders_by_patient(self, his_adapter):
        """测试按患者ID获取医嘱"""
        orders = his_adapter.get_orders_by_patient("P001")
        assert len(orders) > 0
        # 验证所有医嘱属于同一患者
        for order in orders:
            assert order.patient_id == "P001"
        print(f"  P001 有 {len(orders)} 条医嘱")

    def test_get_orders_by_dept(self, his_adapter):
        """测试按科室获取医嘱"""
        orders = his_adapter.get_orders_by_dept("心内科")
        assert len(orders) > 0
        # 验证所有医嘱属于心内科
        for order in orders:
            assert order.dept == "心内科"
        print(f"  心内科共 {len(orders)} 条医嘱")

    def test_get_patients_by_dept(self, his_adapter):
        """测试按科室获取患者列表"""
        patient_ids = his_adapter.get_patients_by_dept("骨科")
        assert len(patient_ids) > 0
        # 验证所有患者属于骨科
        for pid in patient_ids:
            orders = his_adapter.get_orders_by_patient(pid)
            for order in orders:
                assert order.dept == "骨科"
        print(f"  骨科有 {len(patient_ids)} 名患者")

    def test_get_depts(self, his_adapter):
        """测试获取所有科室"""
        depts = his_adapter.get_depts()
        assert len(depts) > 0
        assert "心内科" in depts
        assert "骨科" in depts
        assert "消化内科" in depts
        print(f"  共 {len(depts)} 个科室: {depts}")

    def test_order_fields(self, his_adapter):
        """测试医嘱记录字段完整性"""
        orders = his_adapter.get_orders_by_patient("P001")
        assert len(orders) > 0

        order = orders[0]
        assert order.patient_id == "P001"
        assert order.patient_name is not None
        assert order.dept is not None
        assert order.admission_date is not None
        assert order.order_date is not None
        assert order.item_code is not None
        assert order.item_name is not None
        assert order.category is not None
        assert order.unit_price >= 0
        assert order.quantity > 0
        assert order.total_price >= 0


class TestDataPipelineIntegration:
    """数据管道集成测试"""

    def test_full_data_pipeline(self, drg_loader, his_adapter, drg_weights_csv, point_price_csv, his_orders_csv):
        """测试完整数据加载流程"""
        # 1. 加载DRG权重表
        table = drg_loader.load_from_csv(drg_weights_csv)
        assert len(table.records) > 0

        # 2. 加载点数单价
        drg_loader.load_point_prices(point_price_csv)
        assert len(drg_loader.point_prices) > 0

        # 3. 加载HIS数据
        his_adapter.load_orders_from_csv(his_orders_csv)
        assert len(his_adapter.orders) > 0

        # 4. 验证数据关联
        patient_ids = his_adapter.get_patient_ids()
        for pid in patient_ids[:3]:  # 检查前3个患者
            orders = his_adapter.get_orders_by_patient(pid)
            if orders and orders[0].drg_code:
                standard = drg_loader.get_payment_standard(orders[0].drg_code)
                assert standard is not None

        print("  完整数据管道测试通过")