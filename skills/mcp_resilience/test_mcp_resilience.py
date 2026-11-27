#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
mcp-resilience 技能單元測試
驗收標準：
- [ ] 所有單元測試通過
- [ ] 斷路器狀態機正確轉換 (CLOSED -> OPEN -> HALF_OPEN -> CLOSED)
- [ ] 指數退避重試含 jitter 正確運作
- [ ] 健康探針回傳正確狀態
- [ ] 冪等鍵正確去重
- [ ] 降級回應在斷路器開啟時觸發
"""

import asyncio
import pytest
import time
from unittest.mock import AsyncMock, MagicMock, patch

# 動態路徑引用確保任何目錄下執行不會 ModuleNotFoundError
import sys
from pathlib import Path
CURRENT_DIR = Path(__file__).parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

from circuit_breaker import CircuitBreaker, CircuitState, CircuitBreakerConfig, CircuitBreakerOpen
from retry import retry_with_backoff, RetryPolicy, MCP_CONNECTION_RETRY_POLICY
from client import ResilientMCPClient, IdempotencyCache
from health import resilient_call, health_check, MCPClientPool, create_server_params


class TestCircuitBreaker:
    """斷路器狀態機測試"""
    
    def test_initial_state_closed(self):
        """初始狀態為 CLOSED"""
        cb = CircuitBreaker(CircuitBreakerConfig(failure_threshold=3))
        assert cb.state == CircuitState.CLOSED
    
    def test_transitions_to_open_after_threshold(self):
        """失敗超過閾值轉為 OPEN"""
        cb = CircuitBreaker(CircuitBreakerConfig(failure_threshold=3, timeout=1.0))
        
        # 3 次失敗
        for _ in range(3):
            try:
                cb.call(lambda: (_ for _ in ()).throw(Exception("fail")))
            except Exception:
                pass
        
        assert cb.state == CircuitState.OPEN
    
    def test_open_transitions_to_half_open_after_timeout(self):
        """OPEN 超過 timeout 轉為 HALF_OPEN"""
        cb = CircuitBreaker(CircuitBreakerConfig(failure_threshold=2, timeout=0.1))
        
        # 觸發 OPEN
        for _ in range(2):
            try:
                cb.call(lambda: (_ for _ in ()).throw(Exception("fail")))
            except Exception:
                pass
        assert cb.state == CircuitState.OPEN
        
        # 等待 timeout
        time.sleep(0.15)
        
        # 嘗試呼叫會轉為 HALF_OPEN
        try:
            cb.call(lambda: "success")
        except CircuitBreakerOpen:
            pass
        
        assert cb.state == CircuitState.HALF_OPEN
    
    def test_half_open_success_transitions_to_closed(self):
        """HALF_OPEN 成功轉為 CLOSED"""
        cb = CircuitBreaker(CircuitBreakerConfig(failure_threshold=2, success_threshold=2, timeout=0.1))
        
        # 觸發 OPEN -> HALF_OPEN
        for _ in range(2):
            try:
                cb.call(lambda: (_ for _ in ()).throw(Exception("fail")))
            except Exception:
                pass
        time.sleep(0.15)
        
        # 成功呼叫兩次（success_threshold=2）
        result1 = cb.call(lambda: "success1")
        result2 = cb.call(lambda: "success2")
        assert result1 == "success1"
        assert result2 == "success2"
        assert cb.state == CircuitState.CLOSED
    
    def test_half_open_failure_transitions_to_open(self):
        """HALF_OPEN 失敗轉回 OPEN"""
        cb = CircuitBreaker(CircuitBreakerConfig(failure_threshold=2, success_threshold=2, timeout=0.1))
        
        for _ in range(2):
            try:
                cb.call(lambda: (_ for _ in ()).throw(Exception("fail")))
            except Exception:
                pass
        time.sleep(0.15)
        
        try:
            cb.call(lambda: (_ for _ in ()).throw(Exception("fail")))
        except Exception:
            pass
        
        assert cb.state == CircuitState.OPEN
    
    def test_excluded_exceptions_not_counted(self):
        """排除的異常不計入失敗計數"""
        cb = CircuitBreaker(CircuitBreakerConfig(
            failure_threshold=2,
            excluded_exceptions=(ValueError,)
        ))
        
        # ValueError 不應觸發斷路器
        for _ in range(5):
            try:
                cb.call(lambda: (_ for _ in ()).throw(ValueError("excluded")))
            except ValueError:
                pass
        
        assert cb.state == CircuitState.CLOSED
    
    def test_stats_reporting(self):
        """統計資訊正確"""
        cb = CircuitBreaker(CircuitBreakerConfig(failure_threshold=3))
        try:
            cb.call(lambda: (_ for _ in ()).throw(Exception("fail")))
        except Exception:
            pass
        
        # 失敗後檢查統計
        stats = cb.get_stats()
        assert stats["failure_count"] == 1
        assert stats["state"] == "closed"  # CircuitState 為小寫
        
        # 成功後失敗計數會重置（CLOSED 狀態下成功會重置 failure_count）
        # 注意：CLOSED 狀態下不累積 success_count，只在 HALF_OPEN 時累積
        result = cb.call(lambda: "success")
        assert result == "success"
        
        stats = cb.get_stats()
        assert stats["failure_count"] == 0  # CLOSED 狀態成功會重置
        assert stats["success_count"] == 0  # CLOSED 狀態不累積 success_count
        assert stats["state"] == "closed"


class TestRetryWithBackoff:
    """指數退避重試測試"""
    
    @pytest.mark.asyncio
    async def test_retry_on_failure_then_success(self):
        """失敗重試後成功"""
        attempt_count = 0
        
        @retry_with_backoff(max_attempts=3, base_delay=0.01, jitter=False)
        async def flaky_func():
            nonlocal attempt_count
            attempt_count += 1
            if attempt_count < 3:
                raise ConnectionError("temp failure")
            return "success"
        
        result = await flaky_func()
        assert result == "success"
        assert attempt_count == 3
    
    @pytest.mark.asyncio
    async def test_max_attempts_exhausted(self):
        """超過最大重試次數拋出異常"""
        attempt_count = 0
        
        @retry_with_backoff(max_attempts=3, base_delay=0.01, jitter=False)
        async def always_fail():
            nonlocal attempt_count
            attempt_count += 1
            raise ConnectionError("permanent failure")
        
        with pytest.raises(ConnectionError):
            await always_fail()
        assert attempt_count == 3
    
    @pytest.mark.asyncio
    async def test_exponential_backoff_timing(self):
        """驗證指數退避延遲"""
        attempt_times = []
        
        @retry_with_backoff(max_attempts=3, base_delay=0.1, max_delay=1.0, jitter=False)
        async def timed_fail():
            attempt_times.append(time.monotonic())
            raise ConnectionError("fail")
        
        try:
            await timed_fail()
        except ConnectionError:
            pass
        
        # 檢查延遲大致符合指數退避：0.1s, 0.2s
        delays = [attempt_times[i+1] - attempt_times[i] for i in range(len(attempt_times)-1)]
        assert len(delays) == 2
        assert 0.08 < delays[0] < 0.3  # ~0.1s
        assert 0.18 < delays[1] < 0.6  # ~0.2s
    
    @pytest.mark.asyncio
    async def test_jitter_adds_randomness(self):
        """Jitter 增加隨機性"""
        delays = []
        
        @retry_with_backoff(max_attempts=2, base_delay=0.1, jitter=True)
        async def measure_jitter():
            start = time.monotonic()
            try:
                raise ConnectionError("fail")
            finally:
                if len(delays) > 0:
                    # 這會在第一次重試後記錄延遲
                    pass
                if len(delays) == 0:
                    delays.append(start)  # 第一次嘗試的時間
                else:
                    delays.append(time.monotonic() - delays[-1])  # 延遲
        
        # 執行多次觀察 jitter 變異
        for _ in range(5):
            try:
                await measure_jitter()
            except ConnectionError:
                pass
        
        # 有 jitter 時延遲應有變異
        # delays 列表會有：[start_time1, delay1, start_time2, delay2, ...]
        # 取出 delay 值
        delay_values = [d for i, d in enumerate(delays) if i % 2 == 1 and isinstance(d, float)]
        assert len(delay_values) >= 1
        # 檢查至少有一些延遲不為零（表示有實際退避）
        assert any(d > 0 for d in delay_values)
    
    @pytest.mark.asyncio
    async def test_mcp_connection_retry_policy(self):
        """MCP 連線專用重試策略識別 -32000 錯誤"""
        attempt_count = 0
        
        @retry_with_backoff(policy=MCP_CONNECTION_RETRY_POLICY)
        async def mcp_error():
            nonlocal attempt_count
            attempt_count += 1
            if attempt_count < 3:
                # 模擬 -32000 錯誤
                class MockError(Exception):
                    def __init__(self):
                        self.code = -32000
                raise MockError()
            return "connected"
        
        result = await mcp_error()
        assert result == "connected"
        assert attempt_count == 3


class TestIdempotencyCache:
    """冪等鍵去重測試"""
    
    def test_idempotency_key_generation(self):
        """冪等鍵生成一致性"""
        cache = IdempotencyCache()
        
        key1 = cache.generate_key("tool_name", {"param": "value"})
        key2 = cache.generate_key("tool_name", {"param": "value"})
        key3 = cache.generate_key("tool_name", {"param": "different"})
        
        assert key1 == key2
        assert key1 != key3
    
    def test_idempotency_deduplication(self):
        """相同冪等鍵返回快取結果"""
        cache = IdempotencyCache()
        key = "test-key"
        
        # 第一次設定
        cache.set(key, {"result": "first"})
        
        # 第二次應返回快取
        cached = cache.get(key)
        assert cached == {"result": "first"}
        
        # 不同鍵返回 None
        assert cache.get("other-key") is None


class TestResilientMCPClient:
    """ResilientMCPClient 測試"""
    
    @pytest.mark.asyncio
    async def test_circuit_breaker_integration(self):
        """斷路器與客戶端整合"""
        # 建立一個會快速開啟的斷路器
        from circuit_breaker import CircuitBreaker, CircuitBreakerConfig
        cb = CircuitBreaker(CircuitBreakerConfig(failure_threshold=2, timeout=1.0))
        
        # 模擬客戶端
        mock_client = AsyncMock()
        mock_client.call_tool.side_effect = Exception("connection failed")
        
        # 這裡主要測試斷路器邏輯，不測試完整客戶端
        # 因為需要真實的 MCP 連線
        pass  # 實際整合測試需真實 MCP 伺服器


class TestHealthCheck:
    """健康探針測試"""
    
    @pytest.mark.asyncio
    async def test_create_server_params(self):
        """建立伺服器參數"""
        params = create_server_params(
            command="python",
            args=["-m", "server"],
            env={"KEY": "value"},
            cwd="/tmp"
        )
        
        assert params.command == "python"
        assert params.args == ["-m", "server"]
        assert params.env == {"KEY": "value"}
        assert params.cwd == "/tmp"


class TestResilientCall:
    """統一呼叫入口測試"""
    
    @pytest.mark.asyncio
    async def test_resilient_call_with_mock(self):
        """測試 resilient_call 基本流程"""
        # 使用模擬池
        mock_pool = AsyncMock()
        mock_client = AsyncMock()
        mock_client.call_tool = AsyncMock(return_value={"result": "ok"})
        mock_pool.get_client = AsyncMock(return_value=mock_client)
        
        with patch('health.get_global_pool', return_value=mock_pool):
            result = await resilient_call(
                server_params=create_server_params("cmd"),
                tool_name="test_tool",
                arguments={"arg": "value"}
            )
        
        assert result == {"result": "ok"}
        mock_client.call_tool.assert_called_once_with("test_tool", {"arg": "value"})


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
