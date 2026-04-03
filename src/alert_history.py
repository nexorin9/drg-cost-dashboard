"""预警历史记录模块"""
import json
import os
from datetime import datetime
from typing import List, Optional, Dict
from pathlib import Path

from .models import Alert, AlertRecord


class AlertHistory:
    """预警历史记录管理器，使用JSON文件持久化存储"""

    def __init__(self, storage_path: str = "data/alert_history.json"):
        """初始化预警历史管理器

        Args:
            storage_path: 历史记录存储文件路径
        """
        self._storage_path = storage_path
        self._records: List[Dict] = []
        self._load()

    def _load(self):
        """从JSON文件加载历史记录"""
        if os.path.exists(self._storage_path):
            try:
                with open(self._storage_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self._records = data.get("records", [])
            except (json.JSONDecodeError, IOError):
                self._records = []
        else:
            self._records = []

    def _save(self):
        """保存历史记录到JSON文件"""
        # 确保目录存在
        Path(self._storage_path).parent.mkdir(parents=True, exist_ok=True)

        data = {
            "version": "1.0",
            "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "records": self._records,
        }

        with open(self._storage_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def _alert_to_dict(self, alert: Alert) -> Dict:
        """将Alert对象转换为字典"""
        return {
            "patient_id": alert.patient_id,
            "patient_name": alert.patient_name,
            "dept": alert.dept,
            "cost": alert.cost,
            "standard": alert.standard,
            "ratio": alert.ratio,
            "level": alert.level,
            "message": alert.message,
            "timestamp": alert.timestamp,
        }

    def _dict_to_alert(self, data: Dict) -> Alert:
        """将字典转换为Alert对象"""
        return Alert(
            patient_id=data["patient_id"],
            patient_name=data["patient_name"],
            dept=data["dept"],
            cost=data["cost"],
            standard=data["standard"],
            ratio=data["ratio"],
            level=data["level"],
            message=data["message"],
            timestamp=data["timestamp"],
        )

    def _dict_to_alert_record(self, data: Dict) -> AlertRecord:
        """将字典转换为AlertRecord对象"""
        alert = self._dict_to_alert(data["alert"])
        return AlertRecord(
            alert=alert,
            triggered_at=data.get("triggered_at", ""),
            acknowledged_at=data.get("acknowledged_at"),
            resolved_at=data.get("resolved_at"),
            status=data.get("status", "active"),
        )

    def add_alert(self, alert: Alert) -> AlertRecord:
        """记录新触发的预警

        Args:
            alert: Alert对象

        Returns:
            新创建的AlertRecord
        """
        # 检查是否已存在相同患者的活跃预警
        existing_active = self._find_active_record(alert.patient_id)
        if existing_active:
            # 更新已有预警记录
            existing_active["alert"] = self._alert_to_dict(alert)
            existing_active["triggered_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            existing_active["status"] = "active"
            existing_active["resolved_at"] = None
            self._save()
            return self._dict_to_alert_record(existing_active)

        # 创建新记录
        record = {
            "alert": self._alert_to_dict(alert),
            "triggered_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "acknowledged_at": None,
            "resolved_at": None,
            "status": "active",
        }
        self._records.append(record)
        self._save()
        return self._dict_to_alert_record(record)

    def _find_active_record(self, patient_id: str) -> Optional[Dict]:
        """查找指定患者的活跃预警记录"""
        for record in self._records:
            if record["alert"]["patient_id"] == patient_id and record["status"] == "active":
                return record
        return None

    def acknowledge_alert(self, patient_id: str, timestamp: Optional[str] = None) -> bool:
        """标记预警为已确认

        Args:
            patient_id: 患者ID
            timestamp: 确认时间，若不提供则使用当前时间

        Returns:
            是否成功标记
        """
        record = self._find_active_record(patient_id)
        if record is None:
            return False

        record["acknowledged_at"] = timestamp or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        record["status"] = "acknowledged"
        self._save()
        return True

    def resolve_alert(self, patient_id: str, timestamp: Optional[str] = None) -> bool:
        """标记预警为已解决

        Args:
            patient_id: 患者ID
            timestamp: 解决时间，若不提供则使用当前时间

        Returns:
            是否成功标记
        """
        record = self._find_active_record(patient_id)
        if record is None:
            return False

        record["resolved_at"] = timestamp or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        record["status"] = "resolved"
        self._save()
        return True

    def get_history(self, patient_id: str) -> List[AlertRecord]:
        """获取指定患者的所有历史预警记录

        Args:
            patient_id: 患者ID

        Returns:
            该患者的历史预警记录列表（按时间倒序）
        """
        records = [r for r in self._records if r["alert"]["patient_id"] == patient_id]
        # 按触发时间倒序
        records.sort(key=lambda x: x.get("triggered_at", ""), reverse=True)
        return [self._dict_to_alert_record(r) for r in records]

    def get_active_alerts(self) -> List[AlertRecord]:
        """获取当前所有活跃的预警

        Returns:
            当前仍活跃的预警列表
        """
        active_records = [r for r in self._records if r["status"] == "active"]
        return [self._dict_to_alert_record(r) for r in active_records]

    def get_all_history(self) -> List[AlertRecord]:
        """获取所有预警历史记录

        Returns:
            所有预警记录列表（按时间倒序）
        """
        records = sorted(
            self._records,
            key=lambda x: x.get("triggered_at", ""),
            reverse=True
        )
        return [self._dict_to_alert_record(r) for r in records]

    def clear_history(self):
        """清空所有历史记录（谨慎使用）"""
        self._records = []
        self._save()
