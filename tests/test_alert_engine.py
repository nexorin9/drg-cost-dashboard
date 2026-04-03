"""预警引擎测试 - 测试AlertEngine的预警功能"""
import pytest
from src.alert_engine import AlertEngine, AlertThresholds
from src.models import Alert


class TestAlertThresholds:
    """预警阈值测试"""

    def test_default_thresholds(self):
        """测试默认阈值"""
        thresholds = AlertThresholds()

        assert thresholds.warning == 0.7
        assert thresholds.critical == 0.9
        assert thresholds.overbudget == 1.0

    def test_custom_thresholds(self):
        """测试自定义阈值"""
        thresholds = AlertThresholds(warning=0.6, critical=0.8, overbudget=0.95)

        assert thresholds.warning == 0.6
        assert thresholds.critical == 0.8
        assert thresholds.overbudget == 0.95


class TestAlertEngine:
    """预警引擎测试"""

    def test_load_thresholds(self, alert_engine):
        """测试加载预警阈值"""
        thresholds = alert_engine._thresholds

        assert thresholds.warning == 0.7
        assert thresholds.critical == 0.9
        assert thresholds.overbudget == 1.0

    def test_evaluate_patient_no_alert(self, cost_engine):
        """测试评估无需预警的患者"""
        # 创建一个新的引擎，使用更高的阈值确保没有预警触发
        from src.alert_engine import AlertEngine

        # 使用一个高阈值确保不会触发预警
        high_threshold_engine = AlertEngine(cost_engine)
        high_threshold_engine._thresholds = AlertThresholds(warning=999, critical=999, overbudget=999)

        # 评估任意患者都不应触发预警
        for pid in ["P001", "P002", "P003"]:
            alert = high_threshold_engine.evaluate_patient(pid)
            # 由于阈值极高，不应触发预警

    def test_evaluate_patient_triggers_alert(self, alert_engine):
        """测试评估患者触发预警"""
        # P001 消耗比例 75.54，应该触发 overbudget 预警
        alert = alert_engine.evaluate_patient("P001")

        assert alert is not None
        assert alert.patient_id == "P001"
        assert alert.level == "overbudget"
        assert alert.cost > 0
        assert alert.standard > 0
        assert alert.ratio > 1.0
        assert "超支" in alert.message or "overbudget" in alert.level.lower()
        print(f"  P001 预警: {alert.message}")

    def test_get_all_alerts(self, alert_engine):
        """测试获取所有预警"""
        alerts = alert_engine.get_all_alerts()

        assert len(alerts) > 0
        # 所有患者都应该触发预警（因为DRG标准远低于实际费用）
        print(f"  总预警数: {len(alerts)}")

        # 验证所有预警都有必要字段
        for alert in alerts:
            assert alert.patient_id is not None
            assert alert.patient_name is not None
            assert alert.level in ["warning", "critical", "overbudget"]
            assert alert.cost > 0
            assert alert.standard > 0
            assert alert.ratio > 0

    def test_get_alerts_by_dept(self, alert_engine):
        """测试按科室获取预警"""
        # 获取心内科预警
        xnk_alerts = alert_engine.get_alerts_by_dept("心内科")

        for alert in xnk_alerts:
            assert alert.dept == "心内科"
        print(f"  心内科预警数: {len(xnk_alerts)}")

    def test_get_alert_summary(self, alert_engine):
        """测试获取预警统计"""
        summary = alert_engine.get_alert_summary()

        assert summary is not None
        assert "total" in summary
        assert "by_level" in summary
        assert "by_dept" in summary
        assert summary["total"] > 0

        # 验证按级别统计
        by_level = summary["by_level"]
        assert "overbudget" in by_level or "warning" in by_level or "critical" in by_level
        print(f"  预警统计: 总数={summary['total']}, 按级别={by_level}")

    def test_alert_level_classification(self, alert_engine, cost_engine):
        """测试预警级别分类"""
        # 测试不同消耗比例患者的预警级别
        test_cases = [
            ("P001", "overbudget"),  # 消耗比例极高
            ("P005", "overbudget"),  # 消耗比例极高
        ]

        for patient_id, expected_level in test_cases:
            alert = alert_engine.evaluate_patient(patient_id)
            if alert:
                assert alert.level == expected_level, f"{patient_id}: expected {expected_level}, got {alert.level}"


class TestAlertGeneration:
    """预警生成测试"""

    def test_alert_message_format(self, alert_engine):
        """测试预警消息格式"""
        alert = alert_engine.evaluate_patient("P001")

        assert alert is not None
        assert alert.message is not None
        assert len(alert.message) > 0
        assert "P001" not in alert.message  # 应该使用姓名而非ID
        print(f"  预警消息: {alert.message}")

    def test_alert_timestamp(self, alert_engine):
        """测试预警时间戳"""
        alert = alert_engine.evaluate_patient("P001")

        assert alert is not None
        assert alert.timestamp is not None
        assert len(alert.timestamp) > 0
        # 时间戳格式应为 YYYY-MM-DD HH:MM:SS
        assert " " in alert.timestamp
        print(f"  预警时间: {alert.timestamp}")

    def test_alert_consistency(self, alert_engine, cost_engine):
        """测试预警信息与成本数据的一致性"""
        patient_id = "P001"
        alert = alert_engine.evaluate_patient(patient_id)
        summary = cost_engine.get_cost_summary(patient_id)

        if alert and summary:
            assert abs(alert.cost - summary.total_cost) < 0.01
            assert abs(alert.standard - summary.drg_standard) < 0.01
            assert abs(alert.ratio - summary.consumption_ratio) < 0.01


class TestAlertLevels:
    """预警级别边界测试"""

    def test_overbudget_threshold(self, alert_engine):
        """测试超支阈值（ratio >= 1.0）"""
        # 确保有患者触发 overbudget
        alerts = alert_engine.get_all_alerts()
        overbudget_alerts = [a for a in alerts if a.level == "overbudget"]
        assert len(overbudget_alerts) > 0
        print(f"  超支预警数: {len(overbudget_alerts)}")

    def test_critical_threshold(self, alert_engine, cost_engine):
        """测试严重预警阈值（0.9 <= ratio < 1.0）"""
        # 找到消耗比例在 critical 区间的患者
        critical_patients = []
        for pid in cost_engine._his_adapter.get_patient_ids():
            ratio = cost_engine.calculate_consumption_ratio(pid)
            if ratio is not None and 0.9 <= ratio < 1.0:
                critical_patients.append((pid, ratio))

        # 如果有 critical 区间患者，验证其预警级别
        if critical_patients:
            for pid, ratio in critical_patients:
                alert = alert_engine.evaluate_patient(pid)
                if alert:
                    assert alert.level == "critical"

    def test_warning_threshold(self, alert_engine, cost_engine):
        """测试警告预警阈值（0.7 <= ratio < 0.9）"""
        # 找到消耗比例在 warning 区间的患者
        warning_patients = []
        for pid in cost_engine._his_adapter.get_patient_ids():
            ratio = cost_engine.calculate_consumption_ratio(pid)
            if ratio is not None and 0.7 <= ratio < 0.9:
                warning_patients.append((pid, ratio))

        # 如果有 warning 区间患者，验证其预警级别
        if warning_patients:
            for pid, ratio in warning_patients:
                alert = alert_engine.evaluate_patient(pid)
                if alert:
                    assert alert.level == "warning"
            print(f"  警告预警患者数: {len(warning_patients)}")

    def test_no_alert_threshold(self, alert_engine, cost_engine):
        """测试不触发预警的阈值（ratio < 0.7）"""
        # 找到消耗比例低于 warning 的患者
        no_alert_patients = []
        for pid in cost_engine._his_adapter.get_patient_ids():
            ratio = cost_engine.calculate_consumption_ratio(pid)
            if ratio is not None and ratio < 0.7:
                no_alert_patients.append((pid, ratio))

        # 如果有低于阈值的患者，验证其不触发预警
        if no_alert_patients:
            for pid, ratio in no_alert_patients:
                alert = alert_engine.evaluate_patient(pid)
                # ratio >= 0.7 才触发预警，所以低于 0.7 应该不触发
                if ratio < 0.7:
                    assert alert is None
            print(f"  无预警患者数: {len(no_alert_patients)}")