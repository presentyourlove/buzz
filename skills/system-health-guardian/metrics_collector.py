"""
S1 system-health-guardian: MetricsCollector Trait
五類節點指標收集：Relay / Agent / DB / Redis / SkillRuntime
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional
import time
import random


class NodeType(Enum):
    RELAY = "relay"
    AGENT = "agent"
    DB = "db"
    REDIS = "redis"
    SKILL_RUNTIME = "skill_runtime"


@dataclass
class MetricSample:
    """單一指標樣本"""
    node_type: NodeType
    node_id: str
    metric_name: str
    value: float
    unit: str
    timestamp: datetime
    metadata: Dict = field(default_factory=dict)


class MetricsCollector(ABC):
    """指標收集器介面：定義五類節點的指標收集契約"""
    
    @abstractmethod
    def register_node(self, node_type: NodeType, node_id: str, endpoint: str) -> None:
        """註冊監控節點"""
        pass
    
    @abstractmethod
    def collect(self, node_type: NodeType, node_id: str) -> List[MetricSample]:
        key = f"{node_type.value}:{node_id}"
        if key not in self._nodes:
            return []
        
        node = self._nodes[key]
        now = datetime.now()
        samples = [
            MetricSample(node_type, node_id, "cpu_usage", random.uniform(10, 80), "%", now),
            MetricSample(node_type, node_id, "memory_usage", random.uniform(20, 75), "%", now),
            MetricSample(node_type, node_id, "latency_ms", random.uniform(5, 100), "ms", now),
        ]
        return samples

    def collect_all(self) -> List[MetricSample]:
        """收集所有已註冊節點指標"""
        pass


class SimpleMetricsCollector(MetricsCollector):
    """簡單實作：模擬從五類節點收集指標"""
    
    def __init__(self):
        self._nodes: Dict[str, Dict] = {}
    
    def _node_key(self, node_type: NodeType, node_id: str) -> str:
        return f"{node_type.value}:{node_id}"
    
    def register_node(self, node_type: NodeType, node_id: str, endpoint: str) -> None:
        key = f"{node_type.value}:{node_id}"
        self._nodes[key] = {
            "node_type": node_type,
            "node_id": node_id,
            "endpoint": endpoint,
            "registered_at": datetime.now()
        }
    
    def collect(self, node_type: NodeType, node_id: str) -> List[MetricSample]:
        key = f"{node_type.value}:{node_id}"
        if key not in self._nodes:
            return []
        
        node = self._nodes[key]
        now = datetime.now()
        samples = [
            MetricSample(node_type, node_id, "cpu_usage", random.uniform(10, 80), "%", now),
            MetricSample(node_type, node_id, "memory_usage", random.uniform(20, 75), "%", now),
            MetricSample(node_type, node_id, "latency_ms", random.uniform(5, 100), "ms", now),
        ]
        return samples

    def collect_all(self) -> List[MetricSample]:
        all_samples = []
        for key, node in self._nodes.items():
            samples = self.collect(node["node_type"], node["node_id"])
            all_samples.extend(samples)
        return all_samples


def create_metrics_collector() -> MetricsCollector:
    """工廠函數：創建指標收集器實例"""
    return SimpleMetricsCollector()
