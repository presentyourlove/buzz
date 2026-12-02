"""
S1 system-health-guardian: CircuitBreakerRegistry Trait
三態熔斷器：Closed / HalfOpen / Open，復用 Orchestrator 熔斷機制
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Dict, Optional
import threading
import time


class CircuitState(Enum):
    CLOSED = "closed"      # 正常：允許執行
    HALF_OPEN = "half_open"  # 半開：嘗試恢復
    OPEN = "open"          # 開啟：阻斷執行


@dataclass
class CircuitBreakerConfig:
    failure_threshold: int = 5           # 連續失敗次數觸發熔斷
    success_threshold: int = 3           # 半開狀態下連續成功次數恢復
    timeout_seconds: float = 30.0        # Open 狀態持續時間後轉 HalfOpen
    excluded_exceptions: tuple = ()      # 不計入失敗的異常類型


@dataclass
class CircuitBreakerStats:
    total_calls: int = 0
    successful_calls: int = 0
    failed_calls: int = 0
    consecutive_failures: int = 0
    consecutive_successes: int = 0
    last_failure_time: Optional[datetime] = None
    last_success_time: Optional[datetime] = None
    state_changed_at: datetime = field(default_factory=datetime.now)
    state: CircuitState = CircuitState.CLOSED


class CircuitBreaker(ABC):
    """單個熔斷器抽象介面"""
    
    @abstractmethod
    def can_execute(self) -> bool:
        """檢查是否允許執行"""
        pass
    
    @abstractmethod
    def record_success(self) -> None:
        """記錄成功"""
        pass
    
    @abstractmethod
    def record_failure(self, exception: Optional[Exception] = None) -> None:
        """記錄失敗"""
        pass
    
    @abstractmethod
    def get_state(self) -> CircuitState:
        """獲取當前狀態"""
        pass
    
    @abstractmethod
    def get_stats(self) -> CircuitBreakerStats:
        """獲取統計信息"""
        pass
    
    @abstractmethod
    def reset(self) -> None:
        """重置熔斷器"""
        pass


class SimpleCircuitBreaker(CircuitBreaker):
    """簡單實作：三態熔斷器"""
    
    def __init__(self, name: str, config: Optional[CircuitBreakerConfig] = None):
        self.name = name
        self.config = config or CircuitBreakerConfig()
        self._stats = CircuitBreakerStats()
        self._lock = threading.RLock()
    
    def can_execute(self) -> bool:
        with self._lock:
            if self._stats.state == CircuitState.CLOSED:
                return True
            
            if self._stats.state == CircuitState.OPEN:
                # 檢查是否超過超時時間，轉為 HALF_OPEN
                elapsed = (datetime.now() - self._stats.last_failure_time).total_seconds()
                if elapsed >= self.config.timeout_seconds:
                    self._transition_to_half_open()
                    return True
                return False
            
            # HALF_OPEN 狀態允許嘗試執行
            return True
    
    def record_success(self) -> None:
        with self._lock:
            self._stats.total_calls += 1
            self._stats.successful_calls += 1
            self._stats.consecutive_failures = 0
            self._stats.consecutive_successes += 1
            self._stats.last_success_time = datetime.now()
            
            if self._stats.state == CircuitState.HALF_OPEN:
                if self._stats.consecutive_successes >= self.config.success_threshold:
                    self._transition_to_closed()
    
    def record_failure(self, exception: Optional[Exception] = None) -> None:
        with self._lock:
            # 檢查是否為排除的異常
            if exception and isinstance(exception, self.config.excluded_exceptions):
                return
            
            self._stats.total_calls += 1
            self._stats.failed_calls += 1
            self._stats.consecutive_successes = 0
            self._stats.consecutive_failures += 1
            self._stats.last_failure_time = datetime.now()
            
            if self._stats.state == CircuitState.CLOSED:
                if self._stats.consecutive_failures >= self.config.failure_threshold:
                    self._transition_to_open()
            elif self._stats.state == CircuitState.HALF_OPEN:
                # 半開狀態下任何失敗直接回到 OPEN
                self._transition_to_open()
    
    def get_state(self) -> CircuitState:
        with self._lock:
            # 檢查 OPEN 狀態是否應轉為 HALF_OPEN
            if self._stats.state == CircuitState.OPEN and self._stats.last_failure_time:
                elapsed = (datetime.now() - self._stats.last_failure_time).total_seconds()
                if elapsed >= self.config.timeout_seconds:
                    self._transition_to_half_open()
            return self._stats.state
    
    def get_stats(self) -> CircuitBreakerStats:
        with self._lock:
            return CircuitBreakerStats(
                total_calls=self._stats.total_calls,
                successful_calls=self._stats.successful_calls,
                failed_calls=self._stats.failed_calls,
                consecutive_failures=self._stats.consecutive_failures,
                consecutive_successes=self._stats.consecutive_successes,
                last_failure_time=self._stats.last_failure_time,
                last_success_time=self._stats.last_success_time,
                state_changed_at=self._stats.state_changed_at,
                state=self.get_state()
            )
    
    def reset(self) -> None:
        with self._lock:
            self._stats = CircuitBreakerStats()
    
    def _transition_to_open(self) -> None:
        self._stats.state = CircuitState.OPEN
        self._stats.state_changed_at = datetime.now()
        self._stats.consecutive_successes = 0
    
    def _transition_to_half_open(self) -> None:
        self._stats.state = CircuitState.HALF_OPEN
        self._stats.state_changed_at = datetime.now()
        self._stats.consecutive_successes = 0
        self._stats.consecutive_failures = 0
    
    def _transition_to_closed(self) -> None:
        self._stats.state = CircuitState.CLOSED
        self._stats.state_changed_at = datetime.now()
        self._stats.consecutive_failures = 0
        self._stats.consecutive_successes = 0


class CircuitBreakerRegistry(ABC):
    """熔斷器註冊表抽象介面"""
    
    @abstractmethod
    def get_or_create(self, name: str, config: Optional[CircuitBreakerConfig] = None) -> CircuitBreaker:
        """獲取或創建熔斷器"""
        pass
    
    @abstractmethod
    def get(self, name: str) -> Optional[CircuitBreaker]:
        """獲取熔斷器"""
        pass
    
    @abstractmethod
    def remove(self, name: str) -> bool:
        """移除熔斷器"""
        pass
    
    @abstractmethod
    def list_all(self) -> Dict[str, CircuitState]:
        """列出所有熔斷器狀態"""
        pass
    
    @abstractmethod
    def reset_all(self) -> None:
        """重置所有熔斷器"""
        pass


class SimpleCircuitBreakerRegistry(CircuitBreakerRegistry):
    """簡單實作：線程安全的熔斷器註冊表"""
    
    def __init__(self):
        self._breakers: Dict[str, CircuitBreaker] = {}
        self._lock = threading.RLock()
    
    def get_or_create(self, name: str, config: Optional[CircuitBreakerConfig] = None) -> CircuitBreaker:
        with self._lock:
            if name not in self._breakers:
                self._breakers[name] = SimpleCircuitBreaker(name, config)
            return self._breakers[name]
    
    def get(self, name: str) -> Optional[CircuitBreaker]:
        with self._lock:
            return self._breakers.get(name)
    
    def remove(self, name: str) -> bool:
        with self._lock:
            if name in self._breakers:
                del self._breakers[name]
                return True
            return False
    
    def list_all(self) -> Dict[str, CircuitState]:
        with self._lock:
            return {name: breaker.get_state() for name, breaker in self._breakers.items()}
    
    def reset_all(self) -> None:
        with self._lock:
            for breaker in self._breakers.values():
                breaker.reset()


def create_circuit_breaker_registry() -> CircuitBreakerRegistry:
    """工廠函數：創建熔斷器註冊表實例"""
    return SimpleCircuitBreakerRegistry()
