#!/usr/bin/env python3
"""
協作回歸測試 Harness

用於驗證多智能體協作流程的自動化測試框架
支援：工作流模擬、狀態驗證、並行測試、回歸檢測
"""

import asyncio
import inspect
import json
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Optional
from pathlib import Path
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class TestStatus(Enum):
    """測試狀態"""
    __test__ = False
    PENDING = "pending"
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"
    TIMEOUT = "timeout"


class AgentRole(Enum):
    """智能體角色"""
    FIZZ = "fizz"          # 秘書/協調者
    HONEY = "honey"        # 資料研究/輕量執行
    HONEY2 = "honey2"      # 架構企劃
    POLLEN = "pollen"      # 核心工程
    SENTRY = "sentry"      # 安全審核
    WAX = "wax"            # 記憶歸檔
    NECTAR = "nectar"      # 基本面分析
    COMB = "comb"          # 技術動能分析
    ROYAL = "royal"        # 整合裁決


@dataclass
class AgentState:
    """智能體狀態"""
    role: AgentRole
    current_task: Optional[str] = None
    status: str = "idle"
    last_action: float = 0
    messages_received: list = field(default_factory=list)
    messages_sent: list = field(default_factory=list)
    metadata: dict = field(default_factory=dict)


@dataclass
class WorkflowStep:
    """工作流步驟"""
    name: str
    agent: AgentRole = AgentRole.HONEY
    action: Callable = lambda: True
    expected_output: Optional[dict] = None
    timeout: float = 60.0
    dependencies: list = field(default_factory=list)  # 依賴的步驟名稱
    retry_policy: dict = field(default_factory=lambda: {"max_retries": 3, "backoff": 2.0})
    description: str = ""

    def __call__(self, harness):
        """使 WorkflowStep 可直接呼叫，委派給 action"""
        return self.action(harness)


@dataclass
class TestCase:
    """測試用例"""
    name: str
    description: str
    steps: list[WorkflowStep]
    setup: Optional[Callable] = None
    teardown: Optional[Callable] = None
    tags: list = field(default_factory=list)
    timeout: float = 300.0
    metadata: dict = field(default_factory=dict)
    steps_passed: int = 0
    steps_failed: int = 0
    error: Optional[str] = None
    __test__: bool = False
    status: TestStatus = TestStatus.PENDING


@dataclass
class TestResult:
    """測試結果"""
    __test__ = False
    test_name: str
    status: TestStatus
    start_time: float
    end_time: float
    duration: float
    steps_results: list[dict] = field(default_factory=list)
    error: Optional[str] = None
    assertions: list = field(default_factory=list)
    steps_total: int = 0
    steps_passed: int = 0
    steps_failed: int = 0


class MockMessageBus:
    """模擬消息總線 - 用於智能體間通訊"""
    
    def __init__(self):
        self.channels: dict[str, list[dict]] = {}
        self.subscriptions: dict[str, list[Callable]] = {}
        self.lock = asyncio.Lock()
    
    async def publish(self, channel: str, message: dict):
        """發布消息到頻道"""
        async with self.lock:
            if channel not in self.channels:
                self.channels[channel] = []
            self.channels[channel].append({
                **message,
                "timestamp": time.time(),
                "id": str(uuid.uuid4())[:8]
            })
            
            # 通知訂閱者
            if channel in self.subscriptions:
                for callback in self.subscriptions[channel]:
                    try:
                        await callback(message)
                    except Exception as e:
                        logger.warning(f"訂閱者回調失敗: {e}")
    
    async def subscribe(self, channel: str, callback: Callable):
        """訂閱頻道"""
        async with self.lock:
            if channel not in self.subscriptions:
                self.subscriptions[channel] = []
            self.subscriptions[channel].append(callback)
    
    async def get_messages(self, channel: str, since: float = 0) -> list:
        """獲取頻道消息"""
        async with self.lock:
            if channel not in self.channels:
                return []
            return [msg for msg in self.channels[channel] if msg["timestamp"] > since]
    
    async def clear(self, channel: str = None):
        """清理消息"""
        async with self.lock:
            if channel:
                self.channels[channel] = []
            else:
                self.channels.clear()


class AgentSimulator:
    """智能體模擬器"""
    
    def __init__(self, role: AgentRole, message_bus: MockMessageBus):
        self.role = role
        self.message_bus = message_bus
        self.state = AgentState(role=role)
        self.handlers: dict[str, Callable] = {}
        self._register_default_handlers()
    
    def _register_default_handlers(self):
        """註冊默認處理器"""
        # 根據角色註冊不同的頻道處理
        channel_map = {
            AgentRole.FIZZ: "hive-coordination",
            AgentRole.HONEY: "hive-research",
            AgentRole.HONEY2: "hive-planning",
            AgentRole.POLLEN: "hive-engineering",
            AgentRole.SENTRY: "hive-review",
            AgentRole.WAX: "hive-archive",
            AgentRole.NECTAR: "investment-fundamental",
            AgentRole.COMB: "investment-technical",
            AgentRole.ROYAL: "investment-decision",
        }
        
        self.primary_channel = channel_map.get(self.role, "hive-general")
    
    async def handle_message(self, message: dict):
        """處理接收到的消息"""
        self.state.messages_received.append(message)
        self.state.last_action = time.time()
        
        msg_type = message.get("type", "unknown")
        if msg_type in self.handlers:
            try:
                result = await self.handlers[msg_type](message)
                return result
            except Exception as e:
                logger.error(f"{self.role.value} 處理消息失敗: {e}")
                return {"error": str(e)}
        return {"status": "unhandled", "type": msg_type}
    
    def register_handler(self, msg_type: str, handler: Callable):
        """註冊消息處理器"""
        self.handlers[msg_type] = handler
    
    async def send_message(self, target_channel: str, msg_type: str, payload: dict):
        """發送消息"""
        message = {
            "type": msg_type,
            "from": self.role.value,
            "payload": payload,
        }
        self.state.messages_sent.append(message)
        await self.message_bus.publish(target_channel, message)
        return message
    
    async def delegate_task(self, target_role: AgentRole, task_name: str, params: dict):
        """委派任務給其他智能體"""
        channel_map = {
            AgentRole.FIZZ: "hive-coordination",
            AgentRole.HONEY: "hive-research",
            AgentRole.HONEY2: "hive-planning",
            AgentRole.POLLEN: "hive-engineering",
            AgentRole.SENTRY: "hive-review",
            AgentRole.WAX: "hive-archive",
            AgentRole.NECTAR: "investment-fundamental",
            AgentRole.COMB: "investment-technical",
            AgentRole.ROYAL: "investment-decision",
        }
        
        target_channel = channel_map.get(target_role, "hive-general")
        
        self.state.current_task = task_name
        self.state.status = "delegating"
        
        return await self.send_message(target_channel, "task_delegation", {
            "task": task_name,
            "params": params,
            "delegator": self.role.value,
            "correlation_id": str(uuid.uuid4())[:8]
        })
    
    async def report_completion(self, task_name: str, result: dict):
        """報告任務完成"""
        self.state.status = "completed"
        self.state.current_task = None
        
        return await self.send_message(self.primary_channel, "task_completion", {
            "task": task_name,
            "result": result,
            "agent": self.role.value
        })


class CollabRegressionHarness:
    """協作回歸測試 Harness 主類"""
    
    def __init__(self, config: dict = None):
        self.config = config or {}
        self.message_bus = MockMessageBus()
        self.agents: dict[AgentRole, AgentSimulator] = {}
        self.test_cases: list[TestCase] = []
        self.results: list[TestResult] = []
        self._initialize_agents()
    
    def _initialize_agents(self):
        """初始化所有智能體"""
        for role in AgentRole:
            self.agents[role] = AgentSimulator(role, self.message_bus)
    
    def get_agent(self, role: AgentRole) -> AgentSimulator:
        """獲取智能體模擬器"""
        return self.agents.get(role)
    
    def register_test_case(self, test_case: TestCase):
        """註冊測試用例"""
        self.test_cases.append(test_case)
    
    async def _safe_execute(self, fn: Callable):
        """安全調用步驟或鉤子函數，支援同步/異步與 0 參/1 參兼容"""
        if not fn:
            return
        sig = inspect.signature(fn)
        args = (self,) if len(sig.parameters) > 0 else ()
        if inspect.iscoroutinefunction(fn):
            return await fn(*args)
        res = fn(*args)
        if inspect.isawaitable(res):
            return await res
        return res

    async def run_test_case(self, test_case: TestCase) -> TestResult:
        """執行單個測試用例"""
        start_time = time.time()
        test_case.status = TestStatus.RUNNING
        
        try:
            # 執行設置
            if test_case.setup:
                await self._safe_execute(test_case.setup)
            
            # 執行測試步驟
            for i, step in enumerate(test_case.steps):
                step_start = time.time()
                try:
                    await self._safe_execute(step.action)
                    test_case.steps_passed += 1
                except Exception as e:
                    test_case.steps_failed += 1
                    test_case.error = f"Step {i} failed: {e}"
                    raise
            
            # 執行清理
            if test_case.teardown:
                await self._safe_execute(test_case.teardown)
            
            test_case.status = TestStatus.PASSED
            end_time = time.time()
            duration = end_time - start_time
            
            result = TestResult(
                test_name=test_case.name,
                status=TestStatus.PASSED,
                start_time=start_time,
                end_time=end_time,
                duration=duration,
                steps_total=len(test_case.steps),
                steps_passed=test_case.steps_passed,
                steps_failed=test_case.steps_failed,
                error=None
            )
            
        except Exception as e:
            test_case.status = TestStatus.FAILED
            end_time = time.time()
            duration = end_time - start_time
            
            if test_case.teardown:
                try:
                    await self._safe_execute(test_case.teardown)
                except:
                    pass
            
            result = TestResult(
                test_name=test_case.name,
                status=TestStatus.FAILED,
                start_time=start_time,
                end_time=end_time,
                duration=duration,
                steps_total=len(test_case.steps),
                steps_passed=test_case.steps_passed,
                steps_failed=test_case.steps_failed,
                error=str(e)
            )
        
        self.results.append(result)
        return result
    
    async def run_all_tests(self, parallel: bool = True) -> list[TestResult]:
        """執行所有已註冊測試用例"""
        if parallel and len(self.test_cases) > 1:
            semaphore = asyncio.Semaphore(self.config.get("parallel_workers", 4))
            
            async def run_with_semaphore(tc: TestCase):
                async with semaphore:
                    return await self.run_test_case(tc)
            
            tasks = [run_with_semaphore(tc) for tc in self.test_cases]
            return await asyncio.gather(*tasks)
        else:
            results = []
            for tc in self.test_cases:
                results.append(await self.run_test_case(tc))
            return results
    
    def get_summary(self) -> dict:
        """獲取測試摘要"""
        total = len(self.results)
        passed = sum(1 for r in self.results if r.status == TestStatus.PASSED)
        failed = sum(1 for r in self.results if r.status == TestStatus.FAILED)
        skipped = sum(1 for r in self.results if r.status == TestStatus.SKIPPED)
        total_duration = sum(r.duration for r in self.results)
        
        return {
            "total": total,
            "passed": passed,
            "failed": failed,
            "skipped": skipped,
            "success_rate": passed / total if total > 0 else 0,
            "total_duration": total_duration,
            "results": [
                {
                    "name": r.test_name,
                    "status": r.status.value,
                    "duration": r.duration,
                    "error": r.error
                }
                for r in self.results
            ]
        }

    async def run_parallel(self, test_cases: list[TestCase]) -> list[TestResult]:
        """並行執行測試用例列表"""
        semaphore = asyncio.Semaphore(self.config.get("parallel_workers", 4))
        
        async def run_with_semaphore(tc: TestCase):
            async with semaphore:
                return await self.run_test_case(tc)
                
        tasks = [run_with_semaphore(tc) for tc in test_cases]
        return await asyncio.gather(*tasks)

    def get_history(self) -> list[TestResult]:
        """獲取歷史測試結果"""
        return self.results

    async def run_test(self, test_case: TestCase) -> TestResult:
        """執行單個測試用例（別名方法，供測試套件調用）"""
        return await self.run_test_case(test_case)


# 預定義測試用例構建器
class TestCaseBuilder:
    """測試用例構建器 - 流式 API"""
    __test__ = False
    
    def __init__(self, name: str):
        self.test_case = TestCase(name=name, description="", steps=[])
    
    def with_setup(self, setup_fn: Callable):
        self.test_case.setup = setup_fn
        return self
    
    def with_teardown(self, teardown_fn: Callable):
        self.test_case.teardown = teardown_fn
        return self
    
    def add_step(self, step_fn: Callable, description: str = ""):
        step = WorkflowStep(name=description or f"step_{len(self.test_case.steps) + 1}", action=step_fn, description=description)
        self.test_case.steps.append(step)
        if description:
            self.test_case.metadata[f"step_{len(self.test_case.steps)}"] = description
        return self
    
    def add_async_step(self, step_fn: Callable, description: str = ""):
        step = WorkflowStep(name=description or f"step_{len(self.test_case.steps) + 1}", action=step_fn, description=description)
        self.test_case.steps.append(step)
        if description:
            self.test_case.metadata[f"step_{len(self.test_case.steps)}"] = description
        return self
    
    def build(self) -> TestCase:
        return self.test_case


# 便利函數
def create_harness(config: dict = None) -> CollabRegressionHarness:
    """創建協作回歸測試 Harness 實例"""
    return CollabRegressionHarness(config)


def create_test_case(name: str) -> TestCaseBuilder:
    """創建測試用例構建器"""
    return TestCaseBuilder(name)
