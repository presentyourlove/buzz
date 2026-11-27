"""
健康探針與統一呼叫入口

提供：
- health_check: 單一客戶端健康檢查
- resilient_call: 統一呼叫介面（自動建立/複用客戶端）
- 全域客戶端池管理
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from mcp_resilience.client import ResilientMCPClient, MCPServerParams
from mcp_resilience.circuit_breaker import CircuitBreaker

logger = logging.getLogger(__name__)


@dataclass
class ClientPoolConfig:
    """客戶端池配置"""
    max_clients: int = 10
    client_idle_timeout: float = 300.0  # 5 分鐘無使用自動關閉
    health_check_interval: float = 30.0  # 健康檢查間隔


class MCPClientPool:
    """MCP 韌性客戶端池"""
    
    def __init__(self, config: Optional[ClientPoolConfig] = None):
        self.config = config or ClientPoolConfig()
        self._clients: Dict[str, ResilientMCPClient] = {}
        self._client_params: Dict[str, MCPServerParams] = {}
        self._last_used: Dict[str, float] = {}
        _lock = asyncio.Lock()
        self._lock = _lock
        self._cleanup_task: Optional[asyncio.Task] = None
        self._health_check_task: Optional[asyncio.Task] = None
        self._started = False
    
    async def start(self) -> None:
        """啟動背景任務"""
        if self._started:
            return
        self._started = True
        self._cleanup_task = asyncio.create_task(self._cleanup_loop())
        self._health_check_task = asyncio.create_task(self._health_check_loop())
        logger.info("MCP 客戶端池已啟動")
    
    async def stop(self) -> None:
        """停止背景任務並關閉所有客戶端"""
        self._started = False
        
        for task in [self._cleanup_task, self._health_check_task]:
            if task:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        
        async with self._lock:
            for client in self._clients.values():
                await client.close()
            self._clients.clear()
            self._client_params.clear()
            self._last_used.clear()
        
        logger.info("MCP 客戶端池已停止")
    
    def _make_pool_key(self, params: MCPServerParams) -> str:
        """生成池鍵"""
        import hashlib
        content = f"{params.command}:{':'.join(params.args)}:{params.cwd}"
        return hashlib.sha256(content.encode()).hexdigest()[:16]
    
    async def get_client(self, params: MCPServerParams) -> ResilientMCPClient:
        """取得或建立客戶端"""
        key = self._make_pool_key(params)
        
        async with self._lock:
            if key in self._clients:
                self._last_used[key] = asyncio.get_event_loop().time()
                return self._clients[key]
            
            # 檢查池大小限制
            if len(self._clients) >= self.config.max_clients:
                # 移除最久未使用的
                oldest_key = min(self._last_used, key=self._last_used.get)
                await self._clients[oldest_key].close()
                del self._clients[oldest_key]
                del self._client_params[oldest_key]
                del self._last_used[oldest_key]
            
            # 建立新客戶端
            client = ResilientMCPClient(params)
            self._clients[key] = client
            self._client_params[key] = params
            self._last_used[key] = asyncio.get_event_loop().time()
            return client
    
    async def _cleanup_loop(self) -> None:
        """定期清理閒置客戶端"""
        while self._started:
            try:
                await asyncio.sleep(60)  # 每分鐘檢查一次
                await self._cleanup_idle()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"客戶端池清理失敗: {e}")
    
    async def _cleanup_idle(self) -> None:
        """清理閒置客戶端"""
        now = asyncio.get_event_loop().time()
        to_remove = []
        
        async with self._lock:
            for key, last_used in self._last_used.items():
                if now - last_used > self.config.client_idle_timeout:
                    to_remove.append(key)
            
            for key in to_remove:
                await self._clients[key].close()
                del self._clients[key]
                del self._client_params[key]
                del self._last_used[key]
                logger.info(f"清理閒置 MCP 客戶端: {key}")
    
    async def _health_check_loop(self) -> None:
        """定期健康檢查"""
        while self._started:
            try:
                await asyncio.sleep(self.config.health_check_interval)
                await self._health_check_all()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"健康檢查失敗: {e}")
    
    async def _health_check_all(self) -> None:
        """對所有客戶端執行健康檢查"""
        async with self._lock:
            clients = list(self._clients.items())
        
        for key, client in clients:
            try:
                health = await client.health_check()
                if not health.get("healthy", False):
                    logger.warning(f"MCP 客戶端不健康: {key}, {health}")
            except Exception as e:
                logger.error(f"健康檢查異常: {key}, {e}")
    
    async def health_check_all(self) -> Dict[str, Any]:
        """取得所有客戶端健康狀態"""
        async with self._lock:
            clients = dict(self._clients)
        
        results = {}
        for key, client in clients.items():
            try:
                results[key] = await client.health_check()
            except Exception as e:
                results[key] = {"healthy": False, "error": str(e)}
        
        return {
            "pool_size": len(clients),
            "max_size": self.config.max_clients,
            "clients": results,
        }


# 全域客戶端池單例
_global_pool: Optional[MCPClientPool] = None
_pool_lock = asyncio.Lock()


async def get_global_pool() -> MCPClientPool:
    """取得全域客戶端池"""
    global _global_pool
    async with _pool_lock:
        if _global_pool is None:
            _global_pool = MCPClientPool()
            await _global_pool.start()
        return _global_pool


async def close_global_pool() -> None:
    """關閉全域客戶端池"""
    global _global_pool
    async with _pool_lock:
        if _global_pool:
            await _global_pool.stop()
            _global_pool = None


async def resilient_call(
    server_params: MCPServerParams,
    method: str,
    params: Dict[str, Any],
    idempotent: bool = True,
    use_circuit_breaker: bool = True,
    pool: Optional[MCPClientPool] = None,
) -> Any:
    """
    統一韌性呼叫介面
    
    這是主要的公開 API，自動處理：
    - 客戶端池管理
    - 連線重試
    - 斷路器保護
    - 冪等快取
    
    Args:
        server_params: 伺服器連線參數
        method: 工具方法名
        params: 參數字典
        idempotent: 是否使用冪等快取
        use_circuit_breaker: 是否使用斷路器
        pool: 可選的自定義客戶端池
    
    Returns:
        呼叫結果（成功時回傳 result，失敗時拋出異常）
    """
    if pool is None:
        pool = await get_global_pool()
    
    client = await pool.get_client(server_params)
    result = await client.call(
        method=method,
        params=params,
        idempotent=idempotent,
        use_circuit_breaker=use_circuit_breaker,
    )
    
    if not result.success:
        # 統一拋出異常，方便上層處理
        raise RuntimeError(f"MCP 呼叫失敗: {result.error}")
    
    return result.result


async def health_check(
    server_params: Optional[MCPServerParams] = None,
    pool: Optional[MCPClientPool] = None,
) -> Dict[str, Any]:
    """
    健康檢查端點
    
    Args:
        server_params: 指定檢查特定伺服器，None 時檢查所有
        pool: 可選的自定義客戶端池
    
    Returns:
        健康狀態字典
    """
    if pool is None:
        pool = await get_global_pool()
    
    if server_params:
        # 檢查特定伺服器
        client = await pool.get_client(server_params)
        return await client.health_check()
    else:
        # 檢查所有
        return await pool.health_check_all()


# 便利函數：建立伺服器參數
def create_server_params(
    command: str,
    args: List[str] = None,
    env: Dict[str, str] = None,
    cwd: Optional[str] = None,
) -> MCPServerParams:
    """建立伺服器參數的便利函數"""
    return MCPServerParams(
        command=command,
        args=args or [],
        env=env or {},
        cwd=cwd,
    )
