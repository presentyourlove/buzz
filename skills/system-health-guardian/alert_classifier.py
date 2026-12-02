"""
S1 system-health-guardian: AlertClassifier Trait
四級制告警分級：Info / Warning / Error / Critical
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional
from metrics_collector import MetricSample, NodeType


class AlertSeverity(Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


@dataclass
class Alert:
    alert_id: str
    node_type: NodeType
    node_id: str
    metric_name: str
    severity: AlertSeverity
    message: str
    value: float
    threshold: float
    timestamp: datetime = field(default_factory=datetime.now)
    labels: Dict[str, str] = field(default_factory=dict)


class AlertClassifier(ABC):
    """告警分級器抽象介面"""
    
    @abstractmethod
    def classify(self, sample: MetricSample) -> Optional[Alert]:
        node_key = self._get_node_key(sample.node_type)
        severity = self._evaluate_threshold(node_key, sample.metric_name, sample.value)
        
        if severity is None:
            return None
        
        self._alert_counter += 1
        actual_key = node_key if (node_key in self._thresholds and sample.metric_name in self._thresholds[node_key]) else "default"
        thresholds = self._thresholds.get(actual_key, {}).get(sample.metric_name, {})
        threshold_value = thresholds.get(severity, 0.0)
        
        return Alert(
            alert_id=f"alert-{self._alert_counter:06d}-{int(datetime.now().timestamp())}",
            node_type=sample.node_type,
            node_id=sample.node_id,
            metric_name=sample.metric_name,
            severity=severity,
            message=f"{sample.node_type.value}:{sample.node_id} {sample.metric_name}={sample.value:.2f}{sample.unit} 觸發 {severity.value.upper()}",
            value=sample.value,
            threshold=threshold_value,
            timestamp=sample.timestamp,
            labels={}
        )

    def classify_batch(self, samples: List[MetricSample]) -> List[Alert]:
        alerts = []
        for sample in samples:
            alert = self.classify(sample)
            if alert:
                alerts.append(alert)
        order = {
            AlertSeverity.INFO: 1,
            AlertSeverity.WARNING: 2,
            AlertSeverity.ERROR: 3,
            AlertSeverity.CRITICAL: 4
        }
        alerts.sort(key=lambda a: order.get(a.severity, 0))
        return alerts

    def update_thresholds(self, thresholds: Dict[str, Dict[AlertSeverity, float]]) -> None:
        """動態更新閾值配置"""
        pass


# 通用預設閾值（可被 update_thresholds 覆蓋）
DEFAULT_THRESHOLDS: Dict[str, Dict[str, Dict[AlertSeverity, float]]] = {
    "default": {
        "cpu_usage": {
            AlertSeverity.INFO: 1,
            AlertSeverity.WARNING: 70.0,
            AlertSeverity.ERROR: 85.0,
            AlertSeverity.CRITICAL: 90.0,
        },
        "memory_usage": {
            AlertSeverity.INFO: 1,
            AlertSeverity.WARNING: 75.0,
            AlertSeverity.ERROR: 85.0,
            AlertSeverity.CRITICAL: 95.0,
        },
        "latency_ms": {
            AlertSeverity.INFO: 1,
            AlertSeverity.WARNING: 500.0,
            AlertSeverity.ERROR: 800.0,
            AlertSeverity.CRITICAL: 1000.0,
        },
        "error_rate": {
            AlertSeverity.INFO: 1,
            AlertSeverity.WARNING: 0.05,
            AlertSeverity.ERROR: 0.10,
            AlertSeverity.CRITICAL: 0.20,
        },
        "throughput": {
            AlertSeverity.INFO: 1,
            AlertSeverity.WARNING: 500.0,
            AlertSeverity.ERROR: 100.0,
            AlertSeverity.CRITICAL: 10.0,
        },
        "ws_connections": {
            AlertSeverity.INFO: 1,
            AlertSeverity.WARNING: 5000,
            AlertSeverity.ERROR: 10000,
            AlertSeverity.CRITICAL: 20000,
        },
        "events_per_sec": {
            AlertSeverity.INFO: 1,
            AlertSeverity.WARNING: 500,
            AlertSeverity.ERROR: 1000,
            AlertSeverity.CRITICAL: 2000,
        },
        "auth_failures": {
            AlertSeverity.INFO: 1,
            AlertSeverity.WARNING: 50,
            AlertSeverity.ERROR: 100,
            AlertSeverity.CRITICAL: 500,
        },
    },
    "relay": {
        "ws_connections": {
            AlertSeverity.INFO: 1,
            AlertSeverity.WARNING: 5000,
            AlertSeverity.ERROR: 10000,
            AlertSeverity.CRITICAL: 20000,
        },
        "events_per_sec": {
            AlertSeverity.INFO: 1,
            AlertSeverity.WARNING: 500,
            AlertSeverity.ERROR: 1000,
            AlertSeverity.CRITICAL: 2000,
        },
        "auth_failures": {
            AlertSeverity.INFO: 1,
            AlertSeverity.WARNING: 50,
            AlertSeverity.ERROR: 100,
            AlertSeverity.CRITICAL: 500,
        },
    },
}


class SimpleAlertClassifier(AlertClassifier):
    """簡單實作：基於閾值的四級分級"""
    
    def __init__(self):
        # Deep copy to avoid mutating defaults
        import copy
        self._thresholds = copy.deepcopy(DEFAULT_THRESHOLDS)
        self._alert_counter = 0
    
    def _get_node_key(self, node_type: NodeType) -> str:
        return node_type.value
    
    def _evaluate_threshold(self, node_key: str, metric_name: str, value: float) -> Optional[AlertSeverity]:
        """評估指標值對應的告警等級，返回最高等級或 None"""
        if node_key not in self._thresholds:
            node_key = "default"
        if metric_name not in self._thresholds.get(node_key, {}):
            # Fallback to default thresholds
            if metric_name not in self._thresholds.get("default", {}):
                return None
            node_key = "default"
        
        thresholds = self._thresholds[node_key][metric_name]
        severity = None
        
        # Check from highest to lowest severity
        for sev in [AlertSeverity.CRITICAL, AlertSeverity.ERROR, AlertSeverity.WARNING, AlertSeverity.INFO]:
            if value >= thresholds.get(sev, float('inf')):
                severity = sev
                break
        
        return severity
    
    def classify(self, sample: MetricSample) -> Optional[Alert]:
        node_key = self._get_node_key(sample.node_type)
        severity = self._evaluate_threshold(node_key, sample.metric_name, sample.value)
        
        if severity is None:
            return None
        
        self._alert_counter += 1
        actual_key = node_key if (node_key in self._thresholds and sample.metric_name in self._thresholds[node_key]) else "default"
        thresholds = self._thresholds.get(actual_key, {}).get(sample.metric_name, {})
        threshold_value = thresholds.get(severity, 0.0)
        
        return Alert(
            alert_id=f"alert-{self._alert_counter:06d}-{int(datetime.now().timestamp())}",
            node_type=sample.node_type,
            node_id=sample.node_id,
            metric_name=sample.metric_name,
            severity=severity,
            message=f"{sample.node_type.value}:{sample.node_id} {sample.metric_name}={sample.value:.2f}{sample.unit} 觸發 {severity.value.upper()}",
            value=sample.value,
            threshold=threshold_value,
            timestamp=sample.timestamp,
            labels={}
        )

    def classify_batch(self, samples: List[MetricSample]) -> List[Alert]:
        alerts = []
        for sample in samples:
            alert = self.classify(sample)
            if alert:
                alerts.append(alert)
        order = {
            AlertSeverity.INFO: 1,
            AlertSeverity.WARNING: 2,
            AlertSeverity.ERROR: 3,
            AlertSeverity.CRITICAL: 4
        }
        alerts.sort(key=lambda a: order.get(a.severity, 0))
        return alerts

    def update_thresholds(self, thresholds: Dict[str, Dict[AlertSeverity, float]]) -> None:
        for node_key, metrics in thresholds.items():
            if node_key not in self._thresholds:
                self._thresholds[node_key] = {}
            for metric_name, severity_map in metrics.items():
                self._thresholds[node_key][metric_name] = severity_map


def create_alert_classifier() -> AlertClassifier:
    """工廠函數：創建告警分級器實例"""
    return SimpleAlertClassifier()
