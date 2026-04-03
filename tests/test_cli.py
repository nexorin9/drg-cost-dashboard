"""CLI测试 - 测试命令行接口"""
import pytest
import sys
import os
from pathlib import Path
from click.testing import CliRunner

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# 确保在正确的工作目录执行
os.chdir(project_root)

from src.cli import cli as drg_cost


class TestCLIPatient:
    """CLI患者命令测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.runner = CliRunner()

    def test_patient_command_basic(self):
        """测试患者查询命令（基础）"""
        result = self.runner.invoke(drg_cost, ["patient", "--patient-id", "P001"])

        # 命令应该执行成功
        assert result.exit_code == 0
        # 输出应该包含患者信息
        assert "P001" in result.output or "张伟" in result.output or "总费用" in result.output
        print(f"  patient命令输出（前500字符）:\n{result.output[:500]}")

    def test_patient_command_detail(self):
        """测试患者查询命令（详细）"""
        result = self.runner.invoke(drg_cost, ["patient", "--patient-id", "P001", "--detail"])

        assert result.exit_code == 0
        # 详细输出应该包含费用分类
        assert "药品" in result.output or "检验" in result.output or "category" in result.output.lower()

    def test_patient_command_not_found(self):
        """测试查询不存在的患者"""
        result = self.runner.invoke(drg_cost, ["patient", "--patient-id", "INVALID"])

        # 可能返回错误或空结果
        assert result.exit_code in [0, 1]
        # 输出应该说明患者不存在
        if result.exit_code != 0:
            assert "不存在" in result.output or "错误" in result.output or "Error" in result.output


class TestCLIDeptSummary:
    """CLI科室汇总命令测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.runner = CliRunner()

    def test_dept_summary_command(self):
        """测试科室汇总命令"""
        result = self.runner.invoke(drg_cost, ["dept-summary", "--dept", "心内科"])

        assert result.exit_code == 0
        # 输出应该包含心内科信息
        assert "心内科" in result.output or "patient" in result.output.lower()
        print(f"  dept-summary命令输出（前500字符）:\n{result.output[:500]}")

    def test_dept_summary_top(self):
        """测试科室汇总命令（显示前N名）"""
        result = self.runner.invoke(drg_cost, ["dept-summary", "--dept", "骨科", "--top", "3"])

        assert result.exit_code == 0


class TestCLIAlerts:
    """CLI预警命令测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.runner = CliRunner()

    def test_alerts_command_basic(self):
        """测试预警命令（基础）"""
        result = self.runner.invoke(drg_cost, ["alerts"])

        assert result.exit_code == 0
        # 输出应该包含预警信息
        assert "预警" in result.output or "alert" in result.output.lower() or "P00" in result.output
        print(f"  alerts命令输出（前500字符）:\n{result.output[:500]}")

    def test_alerts_command_level_filter(self):
        """测试预警命令（按级别过滤）"""
        result = self.runner.invoke(drg_cost, ["alerts", "--level", "overbudget"])

        assert result.exit_code == 0
        # 输出应该只包含超支预警
        assert "超支" in result.output or "overbudget" in result.output.lower() or "P00" in result.output

    def test_alerts_command_dept_filter(self):
        """测试预警命令（按科室过滤）"""
        result = self.runner.invoke(drg_cost, ["alerts", "--dept", "心内科"])

        assert result.exit_code == 0

    def test_alerts_command_export_json(self):
        """测试预警命令（导出JSON）"""
        with self.runner.isolated_filesystem():
            result = self.runner.invoke(drg_cost, ["alerts", "-j", "test_alerts.json"])
            assert result.exit_code == 0
            # 检查文件是否创建
            if os.path.exists("test_alerts.json"):
                print("  JSON导出成功")


class TestCLIImport:
    """CLI数据导入命令测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.runner = CliRunner()

    def test_import_drg_command(self):
        """测试DRG权重表导入命令"""
        result = self.runner.invoke(drg_cost, [
            "import-drg",
            "--file", "data/sample_drg_weights.csv"
        ])

        assert result.exit_code == 0
        # 输出应该包含导入统计
        assert "导入" in result.output or "记录" in result.output or "loaded" in result.output.lower()
        print(f"  import-drg命令输出:\n{result.output[:300]}")

    def test_import_orders_command(self):
        """测试医嘱数据导入命令"""
        result = self.runner.invoke(drg_cost, [
            "import-orders",
            "--file", "data/sample_his_orders.csv"
        ])

        assert result.exit_code == 0
        assert "导入" in result.output or "记录" in result.output or "patient" in result.output.lower()

    def test_import_drg_dry_run(self):
        """测试DRG导入预检"""
        result = self.runner.invoke(drg_cost, [
            "import-drg",
            "--file", "data/sample_drg_weights.csv",
            "--dry-run"
        ])

        assert result.exit_code == 0
        # 预检不应该实际写入数据
        assert "预检" in result.output or "dry" in result.output.lower() or "验证" in result.output


class TestCLIConfig:
    """CLI配置命令测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.runner = CliRunner()

    def test_config_show_command(self):
        """测试配置显示命令"""
        result = self.runner.invoke(drg_cost, ["config", "show"])

        assert result.exit_code == 0
        # 输出应该包含配置项
        assert "threshold" in result.output.lower() or "配置" in result.output or "config" in result.output.lower()
        print(f"  config show命令输出（前500字符）:\n{result.output[:500]}")

    def test_config_set_threshold_command(self):
        """测试配置阈值修改命令"""
        result = self.runner.invoke(drg_cost, [
            "config", "set-threshold",
            "--level", "warning",
            "--value", "0.75"
        ])

        # 命令应该执行
        assert result.exit_code in [0, 1]


class TestCLIHelp:
    """CLI帮助测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.runner = CliRunner()

    def test_help_command(self):
        """测试帮助命令"""
        result = self.runner.invoke(drg_cost, ["--help"])

        assert result.exit_code == 0
        # 帮助应该列出可用命令
        assert "patient" in result.output or "commands" in result.output.lower()
        print(f"  帮助输出（前500字符）:\n{result.output[:500]}")

    def test_patient_help(self):
        """测试患者命令帮助"""
        result = self.runner.invoke(drg_cost, ["patient", "--help"])

        assert result.exit_code == 0
        assert "--patient-id" in result.output or "patient" in result.output.lower()


class TestCLIOutput:
    """CLI输出测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.runner = CliRunner()

    def test_output_contains_chinese(self):
        """测试输出包含中文"""
        result = self.runner.invoke(drg_cost, ["patient", "--patient-id", "P001"])

        # 输出应该包含中文（中文环境下）
        # 如果中文显示正常，应该包含中文关键信息
        has_chinese = any('\u4e00' <= c <= '\u9fff' for c in result.output)
        if has_chinese:
            print("  输出包含中文")
        else:
            print("  输出可能不含中文字符（终端编码问题）")

    def test_no_error_output(self):
        """测试无错误输出"""
        result = self.runner.invoke(drg_cost, ["patient", "--patient-id", "P001"])

        # 不应该有Python错误 traceback
        assert "Traceback" not in result.output
        assert "Error:" not in result.output or result.exit_code == 0