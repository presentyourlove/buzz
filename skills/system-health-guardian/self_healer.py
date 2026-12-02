"""
S1 system-health-guardian: SelfHealer Trait
自癒重試：動作集 {Restart, Degrade, NoOp}
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional, Callable, Any
import time


class HealingAction(Enum):
    RESTART = "restart"       # 重啟服務/組件
    DEGRADE = "degrade"       # 降級（如關閉非核心功能、限流）
    NOOP = "noop"             # 無操作（僅記錄、觀察）


@dataclass
class HealingContext:
    node_type: str
    node_id: str
    alert_severity: str
    metric_name: str
    current_value: float
    threshold: float
    consecutive_failures: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class HealingResult:
    action: HealingAction
    success: bool
    message: str
    timestamp: datetime = field(default_factory=datetime.now)
    duration_ms: float = 0.0
    details: Dict[str, Any] = field(default_factory=dict)


class SelfHealer(ABC):
    """自癒器抽象介面"""
    
    @abstractmethod
    def heal(self, context: HealingContext) -> HealingResult:
        """根據上下文執行自癒動作"""
        pass
    
    @abstractmethod
    def register_healing_strategy(self, 
                                   alert_severity: str, 
                                   node_type: str, 
                                   action: HealingAction,
                                   handler: Callable[[HealingContext], HealingResult]) -> None:
        """註冊自癒策略"""
        pass
    
    @abstractmethod
    def get_healing_history(self, node_id: Optional[str] = None, limit: int = 100) -> List[HealingResult]:
        """獲取自癒歷史"""
        pass


class SimpleSelfHealer(SelfHealer):
    """簡單實作：基於規則的自癒器"""
    
    def __init__(self):
        # 策略映射：(severity, node_type) -> (action, handler)
        self._strategies: Dict[tuple, tuple] = {}
        self._history: List[HealingResult] = []
        self._default_strategies()
    
    def _default_strategies(self) -> None:
        """註冊默認自癒策略"""
        
        # Critical 級別：嘗試重啟
        self.register_healing_strategy("critical", "relay", HealingAction.RESTART, self._handle_restart)
        self.register_healing_strategy("critical", "agent", HealingAction.RESTART, self._handle_restart)
        self.register_healing_strategy("critical", "db", HealingAction.RESTART, self._handle_restart)
        self.register_healing_strategy("critical", "redis", HealingAction.RESTART, self._handle_restart)
        self.register_healing_strategy("critical", "skill_runtime", HealingAction.RESTART, self._handle_restart)
        
        # Error 級別：降級
        self.register_healing_strategy("error", "relay", HealingAction.DEGRADE, self._handle_degrade)
        self.register_healing_strategy("error", "agent", HealingAction.DEGRADE, self._handle_degrade)
        self.register_healing_strategy("error", "db", HealingAction.DEGRADE, self._handle_degrade)
        self.register_healing_strategy("error", "redis", HealingAction.DEGRADE, self._handle_degrade)
        self.register_healing_strategy("error", "skill_runtime", HealingAction.DEGRADE, self._handle_degrade)
        
        # Warning 級別：觀察
        self.register_healing_strategy("warning", "relay", HealingAction.NOOP, self._handle_noop)
        self.register_healing_strategy("warning", "agent", HealingAction.NOOP, self._handle_noop)
        self.register_healing_strategy("warning", "db", HealingAction.NOOP, self._handle_noop)
        self.register_healing_strategy("warning", "redis", HealingAction.NOOP, self._handle_noop)
        self.register_healing_strategy("warning", "skill_runtime", HealingAction.NOOP, self._handle_noop)
        
        # Info 級別：觀察
        self.register_healing_strategy("info", "relay", HealingAction.NOOP, self._handle_noop)
        self.register_healing_strategy("info", "agent", HealingAction.NOOP, self._handle_noop)
        self.register_healing_strategy("info", "db", HealingAction.NOOP, self._handle_noop)
        self.register_healing_strategy("info", "redis", HealingAction.NOOP, self._handle_noop)
        self.register_healing_strategy("info", "skill_runtime", HealingAction.NOOP, self._handle_noop)
    
    def heal(self, context: HealingContext) -> HealingResult:
        start_time = time.perf_counter()
        
        key = (context.alert_severity.lower(), context.node_type.lower())
        if key in self._strategies:
            action, handler = self._strategies[key]
        else:
            # 默認策略：根據嚴重程度選擇
            if context.alert_severity.lower() == "critical":
                action, handler = HealingAction.RESTART, self._handle_restart
            elif context.alert_severity.lower() == "error":
                action, handler = HealingAction.DEGRADE, self._handle_degrade
            else:
                action, handler = HealingAction.NOOP, self._handle_noop
        
        result = handler(context)
        result.duration_ms = (time.perf_counter() - start_time) * 1000
        
        # 記錄歷史
        self._history.append(result)
        if len(self._history) > 1000:
            self._history = self._history[-1000:]
        
        return result
    
    def register_healing_strategy(self, 
                                   alert_severity: str, 
                                   node_type: str, 
                                   action: HealingAction,
                                   handler: Callable[[HealingContext], HealingResult]) -> None:
        key = (alert_severity.lower(), node_type.lower())
        self._strategies[key] = (action, handler)
    
    def get_healing_history(self, node_id: Optional[str] = None, limit: int = 100) -> List[HealingResult]:
        history = self._history
        if node_id:
            # 注意：HealingResult 沒有 node_id，這裡簡單返回最近記錄
            pass
        return history[-limit:]
    
    # --- 內部處理器 ---
    
    def _handle_restart(self, context: HealingContext) -> HealingResult:
        """重啟處理器（MVP 模擬）"""
        # 實際場景中這裡會調用系統管理 API 重啟服務
        return HealingResult(
            action=HealingAction.RESTART,
            success=True,
            message=f"模擬重啟 (restart) {context.node_type}:{context.node_id}",
            details={
                "trigger_metric": context.metric_name,
                "trigger_value": context.current_value,
                "threshold": context.threshold,
            }
        )
    
    def _handle_degrade(self, context: HealingContext) -> HealingResult:
        """降級處理器（MVP 模擬）"""
        degrade_actions = {
            "relay": "啟用連接限流、關閉非核心 WebSocket",
            "agent": "暫停非關鍵技能、降低並發度",
            "db": "啟用只讀模式、減少連接池",
            "redis": "啟用緩存淘汰策略、關閉非必要訂閱",
            "skill_runtime": "卸載非核心技能、限制並發執行",
        }
        action_desc = degrade_actions.get(context.node_type, "通用降級措施")
        
        return HealingResult(
            action=HealingAction.DEGRADE,
            success=True,
            message=f"模擬降級 (degrade) {context.node_type}:{context.node_id} - {action_desc}",
            details={
                "trigger_metric": context.metric_name,
                "trigger_value": context.current_value,
                "threshold": context.threshold,
                "degrade_action": action_desc,
            }
        )
    
    def _handle_noop(self, context: HealingContext) -> HealingResult:
        """觀察處理器"""
        return HealingResult(
            action=HealingAction.NOOP,
            success=True,
            message=f"觀察模式 {context.node_type}:{context.node_id} - 持續監控",
            details={
                "trigger_metric": context.metric_name,
                "trigger_value": context.current_value,
                "threshold": context.threshold,
            }
        )


def create_self_healer() -> SelfHealer:
    """工廠函數：創建自癒器實例"""
    return SimpleSelfHealer()
