"""
Circuit Breaker 狀態機實作

狀態轉換：
CLOSED -> (失敗超過閾值) -> OPEN
OPEN -> (超過 timeout) -> HALF_OPEN
HALF_OPEN -> (成功) -> CLOSED
HALF_OPEN -> (失敗) -> OPEN
"""

import time
import threading
from enum import Enum
from dataclasses import dataclass, field
from typing import Callable, Any, Optional
import logging

logger = logging.getLogger(__name__)


class CircuitState(Enum):
    """斷路器狀態"""
    CLOSED = "closed"      # 正常運作，允許請求通過
    OPEN = "open"          # 熔斷開啟，拒絕請求並回傳降級回應
    HALF_OPEN = "half_open"  # 半開狀態，嘗試恢復


@dataclass
class CircuitBreakerConfig:
    """斷路器配置"""
    failure_threshold: int = 5          # 連續失敗次數閾值
    success_threshold: int = 2          # HALF_OPEN 狀態下連續成功次數閾值
    timeout: float = 30.0               # OPEN 狀態持續時間（秒）
    excluded_exceptions: tuple = ()     # 不計入失敗的異常類型


@dataclass
class CircuitBreaker:
    """
    斷路器實作
    
    線程安全的狀態機，用於防止級聯失敗。
    """
    config: CircuitBreakerConfig = field(default_factory=CircuitBreakerConfig)
    _state: CircuitState = field(default=CircuitState.CLOSED, init=False)
    _failure_count: int = field(default=0, init=False)
    _success_count: int = field(default=0, init=False)
    _last_failure_time: Optional[float] = field(default=None, init=False)
    _lock: threading.RLock = field(default_factory=threading.RLock, init=False)
    _state_change_callback: Optional[Callable[[CircuitState, CircuitState], None]] = field(default=None, init=False)
    
    @property
    def state(self) -> CircuitState:
        """取得當前狀態（會自動檢查是否該從 OPEN 轉為 HALF_OPEN）"""
        with self._lock:
            self._check_state_transition()
            return self._state
    
    def _check_state_transition(self) -> None:
        """檢查並執行狀態轉換（僅在 OPEN -> HALF_OPEN 時自動觸發）"""
        if self._state == CircuitState.OPEN and self._last_failure_time is not None:
            if time.time() - self._last_failure_time >= self.config.timeout:
                self._transition_to(CircuitState.HALF_OPEN)
    
    def _transition_to(self, new_state: CircuitState) -> None:
        """內部狀態轉換"""
        old_state = self._state
        if old_state != new_state:
            self._state = new_state
            logger.info(f"CircuitBreaker 狀態變更: {old_state.value} -> {new_state.value}")
            if self._state_change_callback:
                try:
                    self._state_change_callback(old_state, new_state)
                except Exception as e:
                    logger.error(f"狀態變更回呼失敗: {e}")
    
    def record_success(self) -> None:
        """記錄成功呼叫"""
        with self._lock:
            if self._state == CircuitState.HALF_OPEN:
                self._success_count += 1
                if self._success_count >= self.config.success_threshold:
                    self._failure_count = 0
                    self._success_count = 0
                    self._transition_to(CircuitState.CLOSED)
            elif self._state == CircuitState.CLOSED:
                self._failure_count = 0  # 成功時重置失敗計數
    
    def record_failure(self, exception: Optional[Exception] = None) -> None:
        """記錄失敗呼叫"""
        with self._lock:
            # 檢查是否為排除的異常類型
            if exception and isinstance(exception, self.config.excluded_exceptions):
                return
            
            self._failure_count += 1
            self._last_failure_time = time.time()
            
            if self._state == CircuitState.HALF_OPEN:
                # HALF_OPEN 狀態下任何失敗直接回到 OPEN
                self._success_count = 0
                self._transition_to(CircuitState.OPEN)
            elif self._state == CircuitState.CLOSED:
                if self._failure_count >= self.config.failure_threshold:
                    self._transition_to(CircuitState.OPEN)
    
    def can_execute(self) -> bool:
        """檢查是否允許執行請求"""
        with self._lock:
            self._check_state_transition()
            return self._state != CircuitState.OPEN
    
    def get_stats(self) -> dict:
        """取得統計資訊"""
        with self._lock:
            return {
                "state": self._state.value,
                "failure_count": self._failure_count,
                "success_count": self._success_count,
                "last_failure_time": self._last_failure_time,
            }
    
    def set_state_change_callback(self, callback: Callable[[CircuitState, CircuitState], None]) -> None:
        """設定狀態變更回呼"""
        self._state_change_callback = callback
    
    def call(self, func: Callable[[], Any]) -> Any:
        """
        執行函數並自動記錄成功/失敗
        
        Args:
            func: 要執行的函數
            
        Returns:
            函數執行結果
            
        Raises:
            CircuitBreakerOpen: 斷路器開啟時拋出
            Exception: 函數本身拋出的異常
        """
        if not self.can_execute():
            raise CircuitBreakerOpen("Circuit breaker is OPEN", self.get_stats())
        
        try:
            result = func()
            self.record_success()
            return result
        except Exception as e:
            self.record_failure(e)
            raise
    
    def reset(self) -> None:
        """重置斷路器到初始狀態"""
        with self._lock:
            self._state = CircuitState.CLOSED
            self._failure_count = 0
            self._success_count = 0
            self._last_failure_time = None


class CircuitBreakerOpen(Exception):
    """斷路器開啟時拋出的異常"""
    def __init__(self, message: str = "Circuit breaker is OPEN", stats: dict = None):
        super().__init__(message)
        self.stats = stats or {}


def create_circuit_breaker(
    failure_threshold: int = 5,
    success_threshold: int = 2,
    timeout: float = 30.0,
    excluded_exceptions: tuple = (),
) -> CircuitBreaker:
    """工廠函數：建立斷路器實例"""
    config = CircuitBreakerConfig(
        failure_threshold=failure_threshold,
        success_threshold=success_threshold,
        timeout=timeout,
        excluded_exceptions=excluded_exceptions,
    )
    return CircuitBreaker(config=config)
