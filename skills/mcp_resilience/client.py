"""
ResilientMCPClient - 韌性 MCP 客戶端包裝器

包裝原生 MCP 客戶端，提供：
- 連線池管理
- 自動重試（整合 retry_with_backoff）
- 斷路器保護
- 請求冪等鍵去重
- 健康探針
"""

import asyncio
import hashlib
import json
import logging
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set
from collections import OrderedDict

from mcp_resilience.circuit_breaker import CircuitBreaker, CircuitState, CircuitBreakerOpen
from mcp_resilience.retry import retry_with_backoff, MCP_CONNECTION_RETRY_POLICY

logger = logging.getLogger(__name__)


@dataclass
class MCPServerParams:
    """MCP 伺服器連線參數"""
    command: str
    args: List[str] = field(default_factory=list)
    env: Dict[str, str] = field(default_factory=dict)
    cwd: Optional[str] = None


@dataclass
class CallResult:
    """呼叫結果封裝"""
    success: bool
    result: Any = None
    error: Optional[str] = None
    circuit_state: Optional[CircuitState] = None
    attempt: int = 1
    duration_ms: float = 0.0
    from_cache: bool = False


class IdempotencyCache:
    """冪等鍵快取，支援 LRU 淘汰"""
    
    def __init__(self, max_size: int = 1000, ttl_seconds: float = 300.0):
        self.max_size = max_size
        self.ttl_seconds = ttl_seconds
        self._cache: OrderedDict[str, tuple] = OrderedDict()  # key -> (result, timestamp)
        self._lock = asyncio.Lock()
    
    def _make_key(self, method: str, params: Dict[str, Any]) -> str:
        """生成冪等鍵"""
        content = json.dumps({"method": method, "params": params}, sort_keys=True)
        return hashlib.sha256(content.encode()).hexdigest()[:32]
    
    async def get(self, method: str, params: Dict[str, Any]) -> Optional[Any]:
        """取得快取結果"""
        key = self._make_key(method, params)
        async with self._lock:
            if key in self._cache:
                result, timestamp = self._cache[key]
                if time.time() - timestamp < self.ttl_seconds:
                    # 移到最末端（最近使用）
                    self._cache.move_to_end(key)
                    return result
                else:
                    # 過期，刪除
                    del self._cache[key]
            return None
    
    async def set(self, method: str, params: Dict[str, Any], result: Any) -> None:
        """設定快取結果"""
        key = self._make_key(method, params)
        async with self._lock:
            # 如果已存在，先刪除舊的
            if key in self._cache:
                del self._cache[key]
            # 加入新的
            self._cache[key] = (result, time.time())
            # 檢查大小限制
            if len(self._cache) > self.max_size:
                self._cache.popitem(last=False)  # 移除最舊的
    
    async def clear(self) -> None:
        """清空快取"""
        async with self._lock:
            self._cache.clear()


class ResilientMCPClient:
    """
    韌性 MCP 客戶端
    
    整合斷路器、重試、冪等快取、連線管理。
    """
    
    def __init__(
        self,
        server_params: MCPServerParams,
        circuit_breaker: Optional[CircuitBreaker] = None,
        idempotency_cache: Optional[IdempotencyCache] = None,
        connection_timeout: float = 30.0,
        max_concurrent_calls: int = 10,
    ):
        self.server_params = server_params
        self.circuit_breaker = circuit_breaker or CircuitBreaker()
        self.idempotency_cache = idempotency_cache or IdempotencyCache()
        self.connection_timeout = connection_timeout
        self.max_concurrent_calls = max_concurrent_calls
        
        self._client = None
        self._connection_lock = asyncio.Lock()
        self._semaphore = asyncio.Semaphore(max_concurrent_calls)
        self._active_calls: Set[str] = set()
        self._call_id_counter = 0
        
        # 設定斷路器狀態變更回呼
        self.circuit_breaker.set_state_change_callback(self._on_circuit_state_change)
    
    def _on_circuit_state_change(self, old_state: CircuitState, new_state: CircuitState) -> None:
        """斷路器狀態變更處理"""
        logger.warning(f"MCP 客戶端斷路器狀態變更: {old_state.value} -> {new_state.value}")
        if new_state == CircuitState.OPEN:
            # 斷路器開啟時，關閉現有連線強制重新連線
            asyncio.create_task(self._force_reconnect())
    
    async def _force_reconnect(self) -> None:
        """強制重新連線"""
        async with self._connection_lock:
            if self._client:
                try:
                    await self._client.__aexit__(None, None, None)
                except Exception as e:
                    logger.error(f"關閉舊連線失敗: {e}")
                self._client = None
    
    async def _ensure_connected(self) -> Any:
        """確保連線建立（延遲初始化）"""
        if self._client is None:
            async with self._connection_lock:
                if self._client is None:
                    # 這裡使用 rmcp 的標準連線方式
                    from rmcp import ServiceExt
                    from rmcp.transport import TokioChildProcess
                    
                    transport = TokioChildProcess(
                        command=self.server_params.command,
                        args=self.server_params.args,
                        env=self.server_params.env,
                        cwd=self.server_params.cwd,
                    )
                    
                    self._client = await asyncio.wait_for(
                        ServiceExt(transport).start(),
                        timeout=self.connection_timeout,
                    )
                    logger.info(f"MCP 連線已建立: {self.server_params.command}")
        return self._client
    
    @retry_with_backoff(
        max_attempts=3,
        base_delay=0.5,
        max_delay=10.0,
        retry_exceptions=(ConnectionError, TimeoutError, OSError, IOError),
    )
    async def _call_with_retry(self, method: str, params: Dict[str, Any]) -> Any:
        """帶重試的底層呼叫"""
        client = await self._ensure_connected()
        
        # 使用 rmcp 的 call_tool 方法
        from rmcp.model import CallToolRequestParams
        
        request = CallToolRequestParams(name=method, arguments=params)
        response = await asyncio.wait_for(
            client.call_tool(request),
            timeout=self.connection_timeout,
        )
        return response
    
    async def call(
        self,
        method: str,
        params: Dict[str, Any],
        idempotent: bool = True,
        use_circuit_breaker: bool = True,
    ) -> CallResult:
        """
        執行 MCP 工具呼叫
        
        Args:
            method: 工具方法名
            params: 參數字典
            idempotent: 是否使用冪等快取
            use_circuit_breaker: 是否使用斷路器保護
        
        Returns:
            CallResult 物件
        """
        call_id = f"{method}-{uuid.uuid4().hex[:8]}"
        start_time = time.time()
        
        # 檢查冪等快取
        if idempotent:
            cached = await self.idempotency_cache.get(method, params)
            if cached is not None:
                return CallResult(
                    success=True,
                    result=cached,
                    circuit_state=self.circuit_breaker.state,
                    duration_ms=(time.time() - start_time) * 1000,
                    from_cache=True,
                )
        
        # 檢查斷路器
        if use_circuit_breaker and not self.circuit_breaker.can_execute():
            stats = self.circuit_breaker.get_stats()
            return CallResult(
                success=False,
                error=f"斷路器開啟: {stats['state']}",
                circuit_state=self.circuit_breaker.state,
                duration_ms=(time.time() - start_time) * 1000,
            )
        
        # 併發控制
        async with self._semaphore:
            self._active_calls.add(call_id)
            try:
                # 執行呼叫（帶重試）
                result = await self._call_with_retry(method, params)
                
                # 記錄成功
                if use_circuit_breaker:
                    self.circuit_breaker.record_success()
                
                # 存入冪等快取
                if idempotent:
                    await self.idempotency_cache.set(method, params, result)
                
                return CallResult(
                    success=True,
                    result=result,
                    circuit_state=self.circuit_breaker.state,
                    duration_ms=(time.time() - start_time) * 1000,
                )
                
            except Exception as e:
                # 記錄失敗
                if use_circuit_breaker:
                    self.circuit_breaker.record_failure(e)
                
                return CallResult(
                    success=False,
                    error=str(e),
                    circuit_state=self.circuit_breaker.state,
                    duration_ms=(time.time() - start_time) * 1000,
                )
            finally:
                self._active_calls.discard(call_id)
    
    async def health_check(self) -> Dict[str, Any]:
        """健康檢查"""
        try:
            # 嘗試簡單呼叫或 ping
            # 這裡假設有 ping 方法，或直接檢查連線狀態
            client = await self._ensure_connected()
            
            return {
                "healthy": True,
                "circuit_state": self.circuit_breaker.state.value,
                "circuit_stats": self.circuit_breaker.get_stats(),
                "active_calls": len(self._active_calls),
                "cache_size": len(self.idempotency_cache._cache) if self.idempotency_cache else 0,
            }
        except Exception as e:
            return {
                "healthy": False,
                "error": str(e),
                "circuit_state": self.circuit_breaker.state.value,
                "circuit_stats": self.circuit_breaker.get_stats(),
            }
    
    async def close(self) -> None:
        """關閉連線"""
        async with self._connection_lock:
            if self._client:
                try:
                    await self._client.__aexit__(None, None, None)
                except Exception as e:
                    logger.error(f"關閉 MCP 連線失敗: {e}")
                self._client = None
    
    async def __aenter__(self) -> "ResilientMCPClient":
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self.close()


@asynccontextmanager
async def create_resilient_client(
    server_params: MCPServerParams,
    circuit_breaker: Optional[CircuitBreaker] = None,
    **kwargs,
) -> ResilientMCPClient:
    """建立韌性客戶端的上下文管理器"""
    client = ResilientMCPClient(server_params, circuit_breaker, **kwargs)
    try:
        yield client
    finally:
        await client.close()
