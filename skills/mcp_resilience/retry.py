"""
指數退避重試裝飾器（含 jitter）

支援：
- 指數退避：base_delay * (2 ** attempt)
- Jitter：隨機抖動防止 thundering herd
- 可自訂重試條件（哪些異常值得重試）
- 最大延遲上限
"""

import asyncio
import random
import logging
from functools import wraps
from typing import Callable, Any, Tuple, Type, Optional, Union, Awaitable
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class RetryPolicy:
    """重試策略配置"""
    max_attempts: int = 3
    base_delay: float = 1.0
    max_delay: float = 60.0
    exponential_base: float = 2.0
    jitter: bool = True
    jitter_factor: float = 0.1
    retry_exceptions: Tuple[Type[BaseException], ...] = (Exception,)
    should_retry: Optional[Callable[[BaseException], bool]] = None
    on_retry: Optional[Callable[[BaseException, int, float], Any]] = None

    def decorator(self, on_retry: Optional[Callable[[Exception, int, float], None]] = None) -> Callable:
        """產生裝飾器"""
        return retry_with_backoff(
            max_attempts=self.max_attempts,
            base_delay=self.base_delay,
            max_delay=self.max_delay,
            exponential_base=self.exponential_base,
            jitter=self.jitter,
            jitter_factor=self.jitter_factor,
            retry_exceptions=self.retry_exceptions,
            should_retry=self.should_retry,
            on_retry=on_retry,
        )

    async def execute(self, func: Callable[..., Awaitable[Any]], *args: Any, **kwargs: Any) -> Any:
        """直接執行帶重試的函數"""
        @self.decorator()
        async def wrapped():
            return await func(*args, **kwargs)
        return await wrapped()


def retry_with_backoff(
    max_attempts: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: float = 2.0,
    jitter: bool = True,
    jitter_factor: float = 0.1,
    retry_exceptions: Tuple[Type[BaseException], ...] = (Exception,),
    should_retry: Optional[Callable[[BaseException], bool]] = None,
    on_retry: Optional[Callable[[BaseException, int, float], Any]] = None,
    policy: Optional[RetryPolicy] = None,
) -> Callable[[Callable[..., Awaitable[Any]]], Callable[..., Awaitable[Any]]]:
    """
    異步函數指數退避重試裝飾器
    
    參數優先級：若提供 `policy`，則使用 policy 的值；否則使用個別參數。
    """
    # 若提供 policy，使用 policy 覆蓋個別參數
    if policy is not None:
        max_attempts = policy.max_attempts
        base_delay = policy.base_delay
        max_delay = policy.max_delay
        exponential_base = policy.exponential_base
        jitter = policy.jitter
        jitter_factor = policy.jitter_factor
        retry_exceptions = policy.retry_exceptions
        should_retry = policy.should_retry
        on_retry = policy.on_retry
    
    def decorator(func: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
        @wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            last_exception = None
            
            for attempt in range(1, max_attempts + 1):
                try:
                    result = await func(*args, **kwargs)
                    if attempt > 1:
                        logger.info(f"重試成功: {func.__name__} (第 {attempt} 次嘗試)")
                    return result
                except retry_exceptions as e:
                    last_exception = e
                    
                    # 檢查自訂重試條件
                    if should_retry and not should_retry(e):
                        logger.debug(f"自訂條件判定不重試: {func.__name__}, 錯誤: {e}")
                        raise
                    
                    # 最後一次嘗試失敗，直接拋出
                    if attempt == max_attempts:
                        logger.error(f"重試耗盡: {func.__name__} 經過 {max_attempts} 次嘗試仍失敗", exc_info=True)
                        raise
                    
                    # 計算延遲：指數退避 + jitter
                    delay = min(base_delay * (exponential_base ** (attempt - 1)), max_delay)
                    
                    if jitter:
                        # Full jitter: random value between 0 and delay
                        # 這比 ±factor 更好的分散效果
                        delay = random.uniform(0, delay)
                    
                    logger.warning(
                        f"呼叫失敗，準備重試: {func.__name__} "
                        f"(第 {attempt}/{max_attempts} 次, 延遲 {delay:.2f}s, 錯誤: {e})"
                    )
                    
                    # 執行重試前回呼
                    if on_retry:
                        try:
                            on_retry(e, attempt, delay)
                        except Exception as cb_err:
                            logger.debug(f"on_retry 回呼異常: {cb_err}")
                    
                    await asyncio.sleep(delay)
            
            # 理論上不會到達這裡
            raise last_exception
        
        return wrapper
    return decorator


# 預定義常用策略
DEFAULT_RETRY_POLICY = RetryPolicy(
    max_attempts=3,
    base_delay=1.0,
    max_delay=30.0,
)

AGGRESSIVE_RETRY_POLICY = RetryPolicy(
    max_attempts=5,
    base_delay=0.5,
    max_delay=60.0,
    exponential_base=2.0,
)

CONSERVATIVE_RETRY_POLICY = RetryPolicy(
    max_attempts=2,
    base_delay=2.0,
    max_delay=10.0,
)

# MCP 連線專用策略（針對 connection closed -32000 等錯誤）
MCP_CONNECTION_RETRY_POLICY = RetryPolicy(
    max_attempts=5,
    base_delay=1.0,
    max_delay=30.0,
    retry_exceptions=(
        ConnectionError,
        TimeoutError,
        OSError,
        IOError,
    ),
    should_retry=lambda e: (
        isinstance(e, (ConnectionError, TimeoutError, OSError, IOError)) or
        (hasattr(e, 'args') and any('-32000' in str(arg) for arg in e.args)) or
        (hasattr(e, 'code') and e.code == -32000)
    ),
)
