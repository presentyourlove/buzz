"""
MCP Resilience Adapter - 統一的 MCP 客戶端韌性包裝器

提供：
- ResilientMCPClient: 內建連線池、重試、斷路器的 MCP 客戶端
- CircuitBreaker: 狀態機 (CLOSED/OPEN/HALF_OPEN)
- retry_with_backoff: 指數退避重試裝飾器（含 jitter）
- resilient_call: 統一呼叫入口
- health_check: 健康探針端點
"""

from .circuit_breaker import CircuitBreaker, CircuitState
from .retry import retry_with_backoff
from .client import ResilientMCPClient
from .health import health_check, resilient_call

__all__ = [
    "ResilientMCPClient",
    "CircuitBreaker",
    "CircuitState",
    "retry_with_backoff",
    "resilient_call",
    "health_check",
]

__version__ = "1.0.0"
