from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Dict, List, Optional, Callable
import threading
import time

class EscalationLevel(Enum):
    CRITICAL = "critical"
    LEVEL_1 = "level_1"
    LEVEL_2 = "level_2"
    LEVEL_3 = "level_3"
    LEVEL_4 = "level_4"

class EscalationStatus(Enum):
    ACTIVE = "active"
    NOTIFIED = "notified"
    PENDING = "pending"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
    EXPIRED = "expired"

@dataclass
class EscalationEvent:
    event_id: str
    node_type: str
    node_id: str
    alert_severity: str
    metric_name: str
    current_value: float
    threshold: float
    level: EscalationLevel
    status: EscalationStatus = EscalationStatus.ACTIVE
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    notified_at: Optional[datetime] = None
    acknowledged_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None
    acknowledged_by: Optional[str] = None
    message: str = ""
    metadata: Dict = field(default_factory=dict)

class EscalationPolicy(ABC):
    @abstractmethod
    def evaluate(self, context: Dict) -> List[EscalationEvent]:
        pass
    @abstractmethod
    def acknowledge(self, event_id: str, acknowledged_by: str) -> bool:
        pass
    @abstractmethod
    def resolve(self, event_id: str) -> bool:
        pass
    @abstractmethod
    def get_active_escalations(self) -> List[EscalationEvent]:
        pass
    @abstractmethod
    def register_notifier(self, level: EscalationLevel, notifier: Callable[[EscalationEvent], bool]) -> None:
        pass

class SimpleEscalationPolicy(EscalationPolicy):
    def __init__(self):
        self._events: Dict[str, EscalationEvent] = {}
        self._lock = threading.RLock()
        self._event_counter = 0

    def evaluate(self, context: Dict) -> List[EscalationEvent]:
        node_type = context.get("node_type", "")
        node_id = context.get("node_id", "")
        sev = str(context.get("alert_severity", "")).lower()
        metric = context.get("metric_name", "")
        key = f"{node_type}:{node_id}:{metric}"
        with self._lock:
            if sev == "critical":
                if key in self._events:
                    ev = self._events[key]
                    age = datetime.now() - ev.created_at
                    if age.total_seconds() >= 300:
                        ev.status = EscalationStatus.NOTIFIED
                        ev.notified_at = datetime.now()
                    return [ev]
                else:
                    self._event_counter += 1
                    ev = EscalationEvent(
                        event_id=f"esc_{self._event_counter}",
                        node_type=node_type,
                        node_id=node_id,
                        alert_severity=sev,
                        metric_name=metric,
                        current_value=float(context.get("current_value", 0.0)),
                        threshold=float(context.get("threshold", 0.0)),
                        level=EscalationLevel.CRITICAL,
                        status=EscalationStatus.ACTIVE,
                        message=f"Critical alert on {node_id}"
                    )
                    self._events[key] = ev
                    return [ev]
            return []

    def acknowledge(self, event_id: str, acknowledged_by: str) -> bool:
        with self._lock:
            for ev in self._events.values():
                if ev.event_id == event_id:
                    ev.status = EscalationStatus.ACKNOWLEDGED
                    ev.acknowledged_by = acknowledged_by
                    ev.acknowledged_at = datetime.now()
                    return True
        return False

    def resolve(self, event_id: str) -> bool:
        with self._lock:
            for ev in self._events.values():
                if ev.event_id == event_id:
                    ev.status = EscalationStatus.RESOLVED
                    ev.resolved_at = datetime.now()
                    return True
        return False

    def get_active_escalations(self) -> List[EscalationEvent]:
        with self._lock:
            return [e for e in self._events.values() if e.status in (EscalationStatus.ACTIVE, EscalationStatus.NOTIFIED, EscalationStatus.PENDING)]

    def register_notifier(self, level: EscalationLevel, notifier: Callable[[EscalationEvent], bool]) -> None:
        pass

def create_escalation_policy() -> EscalationPolicy:
    return SimpleEscalationPolicy()
