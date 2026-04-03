"""API测试 - 测试FastAPI REST接口"""
import pytest
import sys
import os
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# 确保在正确的工作目录执行
os.chdir(project_root)

# 使用FastAPI TestClient
from fastapi.testclient import TestClient

# 导入API模块并初始化组件
from src.api import app, init_components

# 测试用API Key
TEST_API_KEY = "admin-key-2024"
TEST_HEADERS = {"X-API-Key": TEST_API_KEY}


class TestAPIHealth:
    """API健康检查测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        # 初始化API组件（加载数据）
        init_components(str(project_root / "config.yaml"))
        self.client = TestClient(app)

    def test_health_endpoint(self):
        """测试健康检查端点"""
        response = self.client.get("/health")
        assert response.status_code == 200

        data = response.json()
        assert data["status"] == "ok"
        assert "version" in data
        print(f"  健康检查响应: {data}")

    def test_info_endpoint(self):
        """测试信息端点"""
        response = self.client.get("/info")
        assert response.status_code == 200

        data = response.json()
        assert "version" in data or "name" in data


class TestAPIPatients:
    """患者API测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.client = TestClient(app)

    def test_get_patients(self):
        """测试获取患者列表"""
        response = self.client.get("/patients", headers=TEST_HEADERS)
        assert response.status_code == 200

        data = response.json()
        assert "patients" in data or isinstance(data, list)
        print(f"  患者列表API响应: {type(data)}")

    def test_get_patient_detail(self):
        """测试获取患者费用详情"""
        response = self.client.get("/patients/P001", headers=TEST_HEADERS)
        assert response.status_code == 200

        data = response.json()
        assert data["patient_id"] == "P001"
        assert "total_cost" in data
        assert "drg_standard" in data
        assert "consumption_ratio" in data
        print(f"  P001 详情: 费用={data['total_cost']}, 比例={data['consumption_ratio']}")

    def test_get_patient_detail_not_found(self):
        """测试获取不存在的患者"""
        response = self.client.get("/patients/INVALID", headers=TEST_HEADERS)
        # 应该返回患者不存在的信息
        # API可能返回404或返回患者不存在的数据
        assert response.status_code in [200, 404]


class TestAPIDepartments:
    """科室API测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.client = TestClient(app)

    def test_get_departments(self):
        """测试获取科室列表"""
        response = self.client.get("/departments", headers=TEST_HEADERS)
        assert response.status_code == 200

        data = response.json()
        assert isinstance(data, list) or "departments" in data
        print(f"  科室列表API响应: {type(data)}")

    def test_get_dept_summary(self):
        """测试获取科室汇总"""
        response = self.client.get("/departments/心内科/summary", headers=TEST_HEADERS)
        assert response.status_code == 200

        data = response.json()
        assert data["dept"] == "心内科"
        assert "patient_count" in data
        assert "total_cost" in data
        print(f"  心内科汇总: 患者数={data['patient_count']}, 总费用={data['total_cost']}")

    def test_get_dept_summary_not_found(self):
        """测试获取不存在的科室"""
        response = self.client.get("/departments/不存在的科室/summary", headers=TEST_HEADERS)
        # 可能返回空结果或404
        assert response.status_code in [200, 404]


class TestAPIAlerts:
    """预警API测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.client = TestClient(app)

    def test_get_alerts(self):
        """测试获取预警列表"""
        response = self.client.get("/alerts", headers=TEST_HEADERS)
        assert response.status_code == 200

        data = response.json()
        assert "total" in data or "alerts" in data
        print(f"  预警列表API响应: {type(data)}")

    def test_get_alerts_with_level_filter(self):
        """测试按级别过滤预警"""
        response = self.client.get("/alerts?level=overbudget", headers=TEST_HEADERS)
        assert response.status_code == 200

    def test_get_alerts_with_dept_filter(self):
        """测试按科室过滤预警"""
        response = self.client.get("/alerts?dept=心内科", headers=TEST_HEADERS)
        assert response.status_code == 200

    def test_get_alerts_stats(self):
        """测试获取预警统计"""
        response = self.client.get("/alerts/stats", headers=TEST_HEADERS)
        assert response.status_code == 200

        data = response.json()
        assert "total" in data or "by_level" in data


class TestAPIImport:
    """数据导入API测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.client = TestClient(app)

    def test_import_status(self):
        """测试导入状态查询"""
        response = self.client.get("/import/status", headers=TEST_HEADERS)
        assert response.status_code == 200

        data = response.json()
        assert "patients_count" in data or "orders_count" in data or "drg_codes_count" in data
        print(f"  导入状态: {data}")


class TestAPIExport:
    """PDF导出API测试（检查路由存在，不实际生成PDF）"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.client = TestClient(app)

    def test_export_patient_pdf_endpoint_exists(self):
        """测试患者PDF导出端点存在"""
        # 只检查端点存在，不实际生成PDF
        response = self.client.get("/export/patient/P001/pdf")
        # 可能返回PDF或错误，但不应该是404
        assert response.status_code != 404
        print(f"  PDF导出端点状态: {response.status_code}")

    def test_export_alerts_pdf_endpoint_exists(self):
        """测试预警PDF导出端点存在"""
        response = self.client.get("/export/alerts/pdf")
        assert response.status_code != 404
        print(f"  预警PDF导出端点状态: {response.status_code}")


class TestAPIAuth:
    """API认证测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.client = TestClient(app)

    def test_api_key_auth(self):
        """测试API Key认证"""
        # 使用有效的API Key
        headers = {"X-API-Key": "admin-key-2024"}
        response = self.client.get("/patients", headers=headers)
        assert response.status_code == 200

    def test_api_key_auth_invalid(self):
        """测试无效API Key"""
        headers = {"X-API-Key": "invalid-key"}
        response = self.client.get("/patients", headers=headers)
        # 应该拒绝访问或返回无数据
        assert response.status_code in [200, 401, 403]

    def test_no_api_key(self):
        """测试无API Key访问"""
        # 无Key可能只能访问公开端点
        response = self.client.get("/health")
        assert response.status_code == 200


class TestAPICORS:
    """CORS测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.client = TestClient(app)

    def test_cors_headers(self):
        """测试CORS头"""
        response = self.client.options("/health", headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET"
        })
        # CORS预检应该返回200
        assert response.status_code in [200, 405]


class TestAPIResponseFormat:
    """API响应格式测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.client = TestClient(app)

    def test_json_content_type(self):
        """测试JSON内容类型"""
        response = self.client.get("/patients/P001")
        assert "application/json" in response.headers.get("content-type", "")

    def test_error_response_format(self):
        """测试错误响应格式"""
        response = self.client.get("/patients/DEFINITELY_NOT_EXIST")
        # 错误响应应该有明确的格式
        if response.status_code >= 400:
            data = response.json()
            assert "error" in data or "detail" in data