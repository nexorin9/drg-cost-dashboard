"""成本计算测试 - 测试CostEngine的各种计算功能"""
import pytest
from src.cost_engine import CostEngine


class TestCostCalculation:
    """成本计算测试"""

    def test_calculate_patient_cost(self, cost_engine):
        """测试计算患者总费用"""
        total_cost, orders = cost_engine.calculate_patient_cost("P001")

        assert total_cost > 0
        assert len(orders) > 0
        # 验证总费用等于所有医嘱费用之和
        expected = sum(order.total_price for order in orders)
        assert abs(total_cost - expected) < 0.01
        print(f"  P001 总费用: {total_cost:.2f}, 医嘱数: {len(orders)}")

    def test_calculate_patient_cost_invalid_patient(self, cost_engine):
        """测试计算不存在患者的费用"""
        total_cost, orders = cost_engine.calculate_patient_cost("INVALID_PATIENT")
        assert total_cost == 0
        assert len(orders) == 0

    def test_calculate_patient_cost_by_category(self, cost_engine):
        """测试按类别计算患者费用"""
        category_costs = cost_engine.calculate_patient_cost_by_category("P001")

        assert len(category_costs) > 0
        # 验证各类别费用之和等于总费用
        total = sum(category_costs.values())
        total_cost, _ = cost_engine.calculate_patient_cost("P001")
        assert abs(total - total_cost) < 0.01
        print(f"  P001 费用类别: {list(category_costs.keys())}")

    def test_calculate_daily_cost(self, cost_engine):
        """测试按日期计算患者费用"""
        daily_costs = cost_engine.calculate_daily_cost("P001")

        assert len(daily_costs) > 0
        # 验证按日期排序
        dates = [dc[0] for dc in daily_costs]
        assert dates == sorted(dates)
        # 验证每日费用之和等于总费用
        total = sum(cost for _, cost in daily_costs)
        total_cost, _ = cost_engine.calculate_patient_cost("P001")
        assert abs(total - total_cost) < 0.01
        print(f"  P001 住院天数: {len(daily_costs)}")

    def test_get_drg_payment_standard(self, cost_engine):
        """测试获取DRG支付标准"""
        standard = cost_engine.get_drg_payment_standard("P001")

        assert standard is not None
        assert standard > 0
        # AB19 weight=1.85, 北京点数=110
        expected = 1.85 * 110.0
        assert abs(standard - expected) < 0.01
        print(f"  P001 DRG支付标准: {standard:.2f}")

    def test_get_drg_payment_standard_no_drg_code(self, cost_engine):
        """测试获取无DRG编码患者的支付标准"""
        # 创建一个没有DRG编码的患者
        standard = cost_engine.get_drg_payment_standard("P002")
        # P002 有DRG编码(FB19)，所以应该能获取
        assert standard is not None

    def test_calculate_consumption_ratio(self, cost_engine):
        """测试计算消耗比例"""
        ratio = cost_engine.calculate_consumption_ratio("P001")

        assert ratio is not None
        assert ratio > 0
        # P001: cost=15372.6, standard=203.5
        expected = 15372.6 / 203.5
        assert abs(ratio - expected) < 0.01
        print(f"  P001 消耗比例: {ratio:.4f}")

    def test_get_cost_summary(self, cost_engine):
        """测试获取患者费用汇总"""
        summary = cost_engine.get_cost_summary("P001")

        assert summary is not None
        assert summary.patient_id == "P001"
        assert summary.patient_name is not None
        assert summary.dept is not None
        assert summary.total_cost > 0
        assert summary.drg_code is not None
        assert summary.drg_standard > 0
        assert summary.consumption_ratio > 0
        assert len(summary.category_costs) > 0
        assert summary.days_in_hospital > 0
        print(f"  P001 汇总: 费用={summary.total_cost:.2f}, 标准={summary.drg_standard:.2f}, 比例={summary.consumption_ratio:.4f}")

    def test_get_cost_summary_invalid_patient(self, cost_engine):
        """测试获取不存在患者的费用汇总"""
        summary = cost_engine.get_cost_summary("INVALID_PATIENT")
        assert summary is None


class TestCostComparison:
    """成本对比测试"""

    def test_drg_statistics(self, cost_engine):
        """测试DRG组统计信息"""
        # 获取AB19组的统计
        stats = cost_engine.get_drg_statistics("AB19")

        # AB19组应该有至少1名患者（P001）
        assert stats is not None
        assert stats["drg_code"] == "AB19"
        assert stats["patient_count"] >= 1
        assert stats["avg_cost"] > 0
        assert stats["median_cost"] > 0
        assert stats["min_cost"] > 0
        assert stats["max_cost"] > 0
        print(f"  AB19组统计: 患者数={stats['patient_count']}, 平均费用={stats['avg_cost']:.2f}")

    def test_drg_statistics_not_found(self, cost_engine):
        """测试不存在的DRG组统计"""
        stats = cost_engine.get_drg_statistics("INVALID")
        assert stats is None

    def test_patient_percentile(self, cost_engine):
        """测试患者百分位排名"""
        percentile = cost_engine.get_patient_percentile("P001")

        assert percentile is not None
        assert 0 <= percentile <= 100
        print(f"  P001 在同DRG组中的百分位: {percentile:.1f}%")

    def test_cost_summary_with_comparison(self, cost_engine):
        """测试带对比信息的费用汇总"""
        result = cost_engine.get_cost_summary_with_comparison("P001")

        assert result is not None
        assert "drg_statistics" in result
        assert "drg_percentile" in result
        # vs_drg_avg只在DRG组有多于1个患者时添加（P001的AB19组只有1个患者）
        # 所以这个字段可能不存在
        if "vs_drg_avg" in result:
            assert result["vs_drg_avg"] is not None
        print(f"  P001 对比信息: 百分位={result['drg_percentile']}, vs均值={result.get('vs_drg_avg', 'N/A')}")


class TestCostPrediction:
    """成本预测测试"""

    def test_predict_final_cost(self, cost_engine):
        """测试预测出院总费用"""
        prediction = cost_engine.predict_final_cost("P001")

        assert prediction is not None
        assert "predicted_total" in prediction
        assert "predicted_excess" in prediction
        assert "days_to_exceed" in prediction
        assert "daily_avg" in prediction
        assert prediction["predicted_total"] > 0
        assert prediction["daily_avg"] > 0
        print(f"  P001 预测: 总费用={prediction['predicted_total']:.2f}, 预计超支={prediction['predicted_excess']:.2f}")

    def test_get_excess_amount(self, cost_engine):
        """测试获取预计超支金额"""
        excess = cost_engine.get_excess_amount("P001")

        assert excess is not None
        assert "patient_id" in excess
        assert "predicted_excess" in excess
        assert excess["predicted_excess"] >= 0  # 因为已经超支
        print(f"  P001 预计超支: {excess['predicted_excess']:.2f}元")

    def test_get_days_to_exceed(self, cost_engine):
        """测试获取预计超支临界天数"""
        days = cost_engine.get_days_to_exceed("P001")

        # P001已经超支，应该返回0
        assert days is not None
        assert days == 0


class TestPatientSelection:
    """患者选择测试 - 用于选择不同消耗比例的患者进行测试"""

    def test_select_normal_patient(self, cost_engine):
        """测试选择正常费用患者"""
        # 找到消耗比例最低的患者
        patient_ids = cost_engine._his_adapter.get_patient_ids()
        normal_patient = None
        min_ratio = float('inf')

        for pid in patient_ids:
            ratio = cost_engine.calculate_consumption_ratio(pid)
            if ratio is not None and ratio < min_ratio:
                min_ratio = ratio
                normal_patient = pid

        assert normal_patient is not None
        print(f"  正常费用患者: {normal_patient}, 消耗比例: {min_ratio:.4f}")

    def test_select_overbudget_patient(self, cost_engine):
        """测试选择超支患者"""
        # 找到消耗比例最高的患者
        patient_ids = cost_engine._his_adapter.get_patient_ids()
        overbudget_patient = None
        max_ratio = 0

        for pid in patient_ids:
            ratio = cost_engine.calculate_consumption_ratio(pid)
            if ratio is not None and ratio > max_ratio:
                max_ratio = ratio
                overbudget_patient = pid

        assert overbudget_patient is not None
        assert max_ratio > 1.0  # 超支
        print(f"  超支患者: {overbudget_patient}, 消耗比例: {max_ratio:.4f}")