"""API鉴权与多租户支持模块

提供：
- 简单的 API Key 鉴权（X-API-Key header）
- 多租户数据隔离（每个 API Key 对应不同科室数据视图）
"""
import os
from typing import Optional, Dict, List
from functools import wraps
from fastapi import HTTPException, Security, Request
from fastapi.security import APIKeyHeader

from src.config_manager import get_config_manager


# API Key 请求头
API_KEY_HEADER = APIKeyHeader(name="X-API-Key", auto_error=False)


class AuthContext:
    """认证上下文，包含当前用户的认证信息"""

    def __init__(
        self,
        api_key: str,
        dept: Optional[str] = None,
        is_admin: bool = False,
        allowed_depts: Optional[List[str]] = None,
    ):
        """
        Args:
            api_key: API密钥
            dept: 该API Key关联的科室（若为None且非admin则表示无科室限制）
            is_admin: 是否为管理员（管理员可访问所有数据）
            allowed_depts: 允许访问的科室列表（用于未来扩展细粒度权限）
        """
        self.api_key = api_key
        self.dept = dept
        self.is_admin = is_admin
        self.allowed_depts = allowed_depts or []

    def can_access_dept(self, dept: str) -> bool:
        """检查是否可以访问指定科室的数据"""
        if self.is_admin:
            return True
        if self.dept is None:
            return True  # 无科室限制
        return self.dept == dept

    def filter_by_dept(self, items: List[Dict], dept_field: str = "dept") -> List[Dict]:
        """根据认证上下文的科室过滤数据列表"""
        if self.is_admin or self.dept is None:
            return items
        return [item for item in items if item.get(dept_field) == self.dept]


def get_api_keys_config() -> Dict[str, str]:
    """从配置中获取 API Keys 映射表

    Returns:
        Dict[str, str]: {api_key: dept} 映射
    """
    config = get_config_manager()
    return config.get("api_keys", {})


def verify_api_key(api_key: str) -> AuthContext:
    """验证 API Key 并返回认证上下文

    Args:
        api_key: API密钥

    Returns:
        AuthContext: 认证上下文

    Raises:
        HTTPException: 无效的API Key
    """
    if not api_key:
        raise HTTPException(
            status_code=401,
            detail="缺少 API Key，请通过 X-API-Key header 提供",
            headers={"WWW-Authenticate": "API-Key"},
        )

    api_keys = get_api_keys_config()

    # 检查是否为管理员密钥（配置中 dept 为 "*" 表示管理员）
    admin_keys = [k for k, v in api_keys.items() if v == "*"]
    if api_key in admin_keys:
        return AuthContext(api_key=api_key, is_admin=True)

    # 检查是否为有效科室密钥
    if api_key in api_keys:
        dept = api_keys[api_key]
        return AuthContext(api_key=api_key, dept=dept)

    # 无效的 API Key
    raise HTTPException(
        status_code=401,
        detail="无效的 API Key",
        headers={"WWW-Authenticate": "API-Key"},
    )


async def get_auth_context(
    request: Request,
    api_key: Optional[str] = Security(API_KEY_HEADER),
) -> AuthContext:
    """FastAPI 依赖注入函数，获取当前请求的认证上下文

    Args:
        request: FastAPI 请求对象
        api_key: 从 header 提取的 API Key

    Returns:
        AuthContext: 认证上下文
    """
    # 如果未配置 API Keys，跳过认证（开发模式）
    api_keys = get_api_keys_config()
    if not api_keys:
        return AuthContext(api_key="", is_admin=True)

    return verify_api_key(api_key)


def require_auth(func):
    """装饰器：要求有效的 API Key 认证"""
    @wraps(func)
    async def wrapper(*args, **kwargs):
        # 获取函数参数中的 auth_context
        auth_context = kwargs.get("auth_context")
        if auth_context is None:
            raise HTTPException(status_code=401, detail="认证上下文缺失")
        return await func(*args, **kwargs)
    return wrapper


class MultiTenantFilter:
    """多租户数据过滤器

    用于在查询结果返回前，根据认证上下文过滤数据
    """

    def __init__(self, auth_context: AuthContext):
        self.auth_context = auth_context

    def filter_patients(self, patients: List[Dict]) -> List[Dict]:
        """过滤患者列表"""
        if self.auth_context.is_admin or self.auth_context.dept is None:
            return patients
        return [p for p in patients if p.get("dept") == self.auth_context.dept]

    def filter_alerts(self, alerts: List[Dict]) -> List[Dict]:
        """过滤预警列表"""
        if self.auth_context.is_admin or self.auth_context.dept is None:
            return alerts
        return [a for a in alerts if a.get("dept") == self.auth_context.dept]

    def filter_departments(self, departments: List[str]) -> List[str]:
        """过滤科室列表"""
        if self.auth_context.is_admin or self.auth_context.dept is None:
            return departments
        if self.auth_context.dept in departments:
            return [self.auth_context.dept]
        return []

    def check_dept_access(self, dept: str) -> bool:
        """检查是否有权访问指定科室"""
        return self.auth_context.can_access_dept(dept)
