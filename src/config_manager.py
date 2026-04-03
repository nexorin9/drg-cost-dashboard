"""配置管理模块

提供统一的配置管理，支持：
- 从 config.yaml 读取配置
- 运行时修改配置
- 多套配置切换（开发/生产）
- .env 文件覆盖
"""
import os
from pathlib import Path
from typing import Any, Optional, Dict
import yaml


class ConfigManager:
    """配置管理器（单例模式）"""

    _instance: Optional["ConfigManager"] = None
    _initialized: bool = False

    def __new__(cls, config_path: str = "config.yaml"):
        """单例模式实现"""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, config_path: str = "config.yaml"):
        """初始化配置管理器

        Args:
            config_path: 配置文件路径
        """
        if ConfigManager._initialized:
            return

        self._config_path = config_path
        self._config: Dict[str, Any] = {}
        self._env_overrides: Dict[str, Any] = {}
        self._loaded = False

        # 支持 .env 文件覆盖
        self._load_env_overrides()

        # 加载配置文件
        self.load_config()

        ConfigManager._initialized = True

    def _load_env_overrides(self) -> None:
        """从 .env 文件加载环境变量覆盖"""
        # 查找 .env 文件
        possible_paths = [
            Path(self._config_path).parent / ".env",
            Path.cwd() / ".env",
            Path(__file__).parent.parent / ".env",
        ]

        for env_path in possible_paths:
            if env_path.exists():
                with open(env_path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line or line.startswith("#"):
                            continue
                        if "=" in line:
                            key, value = line.split("=", 1)
                            key = key.strip()
                            value = value.strip()
                            # 移除引号
                            if value.startswith('"') and value.endswith('"'):
                                value = value[1:-1]
                            elif value.startswith("'") and value.endswith("'"):
                                value = value[1:-1]
                            self._env_overrides[key] = value
                break

    def _apply_env_overrides(self) -> None:
        """应用环境变量覆盖到配置"""
        # 映射环境变量到配置键
        env_mappings = {
            "DRG_CONFIG_PATH": "drg_weight_table_path",
            "DRG_WEIGHT_TABLE_PATH": "drg_weight_table_path",
            "POINT_PRICE_PATH": "point_price_path",
            "HIS_DATA_PATH": "his_data_path",
            "OUTPUT_DIR": "output_dir",
            "ALERT_WARNING_THRESHOLD": "alert_thresholds.warning",
            "ALERT_CRITICAL_THRESHOLD": "alert_thresholds.critical",
            "ALERT_OVERBUDGET_THRESHOLD": "alert_thresholds.overbudget",
            "API_HOST": "api.host",
            "API_PORT": "api.port",
            "LOG_LEVEL": "logging.level",
            "LOG_FILE": "logging.file",
        }

        for env_key, config_key in env_mappings.items():
            if env_key in os.environ:
                value = os.environ[env_key]
                # 类型转换
                if config_key in ("api.port", "logging.level"):
                    pass  # 保持字符串
                elif value.replace(".", "", 1).replace("-", "", 1).isdigit():
                    if "." in value:
                        value = float(value)
                    else:
                        value = int(value)
                # 设置嵌套值
                self._set_nested(self._env_overrides, config_key, value)

    def _set_nested(self, data: Dict[str, Any], key_path: str, value: Any) -> None:
        """设置嵌套字典的值

        Args:
            data: 字典数据
            key_path: 点分隔的键路径，如 "alert.thresholds.warning"
            value: 要设置的值
        """
        keys = key_path.split(".")
        current = data
        for key in keys[:-1]:
            if key not in current:
                current[key] = {}
            current = current[key]
        current[keys[-1]] = value

    def _get_nested(self, data: Dict[str, Any], key_path: str, default: Any = None) -> Any:
        """获取嵌套字典的值

        Args:
            data: 字典数据
            key_path: 点分隔的键路径，如 "alert.thresholds.warning"
            default: 默认值

        Returns:
            键对应的值，若不存在返回默认值
        """
        keys = key_path.split(".")
        current = data
        for key in keys:
            if isinstance(current, dict) and key in current:
                current = current[key]
            else:
                return default
        return current

    def load_config(self) -> None:
        """从配置文件加载配置"""
        if os.path.exists(self._config_path):
            with open(self._config_path, "r", encoding="utf-8") as f:
                self._config = yaml.safe_load(f) or {}

        # 应用 .env 覆盖
        self._apply_env_overrides()

        # 应用环境变量覆盖
        env_mappings = {
            "DRG_CONFIG_PATH": "drg_weight_table_path",
            "DRG_WEIGHT_TABLE_PATH": "drg_weight_table_path",
            "POINT_PRICE_PATH": "point_price_path",
            "HIS_DATA_PATH": "his_data_path",
            "OUTPUT_DIR": "output_dir",
            "ALERT_WARNING_THRESHOLD": "alert_thresholds.warning",
            "ALERT_CRITICAL_THRESHOLD": "alert_thresholds.critical",
            "ALERT_OVERBUDGET_THRESHOLD": "alert_thresholds.overbudget",
            "API_HOST": "api.host",
            "API_PORT": "api.port",
            "LOG_LEVEL": "logging.level",
            "LOG_FILE": "logging.file",
        }

        for env_key, config_key in env_mappings.items():
            if env_key in os.environ:
                value = os.environ[env_key]
                # 类型转换
                if config_key == "api.port":
                    value = int(value)
                elif value.replace(".", "", 1).replace("-", "", 1).isdigit():
                    if "." in value:
                        value = float(value)
                    else:
                        value = int(value)
                self.set(config_key, value)

        self._loaded = True

    def get(self, key: str, default: Any = None) -> Any:
        """获取配置项，支持嵌套访问

        Args:
            key: 配置键，支持点分隔的嵌套访问，如 "alert.thresholds.warning"
            default: 默认值，当键不存在时返回

        Returns:
            配置值，若不存在返回默认值
        """
        # 先从 _env_overrides 获取（最高优先级）
        value = self._get_nested(self._env_overrides, key)
        if value is not None:
            return value

        # 再从主配置获取
        return self._get_nested(self._config, key, default)

    def set(self, key: str, value: Any) -> None:
        """运行时修改配置（仅影响内存）

        Args:
            key: 配置键，支持点分隔的嵌套访问
            value: 要设置的值
        """
        self._set_nested(self._config, key, value)

    def save_config(self, config_path: Optional[str] = None) -> bool:
        """将当前配置写回配置文件

        Args:
            config_path: 可选的配置文件路径，若不指定则使用初始路径

        Returns:
            是否保存成功
        """
        path = config_path or self._config_path
        try:
            # 确保目录存在
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                yaml.dump(self._config, f, allow_unicode=True, default_flow_style=False)
            return True
        except Exception:
            return False

    def get_all(self) -> Dict[str, Any]:
        """获取所有配置

        Returns:
            配置字典的深拷贝
        """
        import copy
        result = copy.deepcopy(self._config)
        # 合并环境变量覆盖
        for key, value in self._env_overrides.items():
            if key not in ("alert_thresholds", "api", "logging"):
                continue
            keys = key.split(".")
            current = result
            for k in keys[:-1]:
                if k not in current:
                    current[k] = {}
                current = current[k]
            current[keys[-1]] = value
        return result

    def is_loaded(self) -> bool:
        """检查配置是否已加载

        Returns:
            是否已加载
        """
        return self._loaded

    @classmethod
    def reset_instance(cls) -> None:
        """重置单例实例（主要用于测试）"""
        cls._instance = None
        cls._initialized = False


# 全局默认实例（延迟初始化）
_default_manager: Optional[ConfigManager] = None


def get_config_manager(config_path: str = "config.yaml") -> ConfigManager:
    """获取全局配置管理器实例

    Args:
        config_path: 配置文件路径（仅首次调用时有效）

    Returns:
        ConfigManager 单例实例
    """
    global _default_manager
    if _default_manager is None:
        _default_manager = ConfigManager(config_path)
    return _default_manager


def init_config_manager(config_path: str = "config.yaml") -> ConfigManager:
    """初始化全局配置管理器

    Args:
        config_path: 配置文件路径

    Returns:
        ConfigManager 实例
    """
    global _default_manager
    _default_manager = ConfigManager(config_path)
    return _default_manager