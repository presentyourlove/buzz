#!/usr/bin/env python3
"""
Collab Regression Harness 測試套件
"""

import sys
from pathlib import Path

CURRENT_DIR = Path(__file__).resolve().parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

import pytest
import asyncio
from harness import (
    CollabRegressionHarness,
    TestCaseBuilder,
    AgentRole,
    WorkflowStep,
    TestCase,
    TestResult,
    TestStatus,
)


class TestCollabRegressionHarness:
    """測試協作回歸測試 Harness 核心功能"""

    @pytest.fixture
    def harness(self):
        """測試 Harness 實例"""
        return CollabRegressionHarness({
            "test_timeout": 30,
            "parallel_workers": 2,
            "retry_attempts": 1,
        })

    def test_harness_creation(self, harness):
        """測試 Harness 創建"""
        assert harness is not None
        assert harness.config["test_timeout"] == 30
        assert harness.config["parallel_workers"] == 2
        assert harness.config["retry_attempts"] == 1

    def test_agent_roles(self):
        """測試 AgentRole 枚舉"""
        assert AgentRole.FIZZ.value == "fizz"
        assert AgentRole.HONEY.value == "honey"
        assert AgentRole.HONEY2.value == "honey2"
        assert AgentRole.POLLEN.value == "pollen"
        assert AgentRole.SENTRY.value == "sentry"
        assert AgentRole.WAX.value == "wax"
        assert AgentRole.NECTAR.value == "nectar"
        assert AgentRole.COMB.value == "comb"
        assert AgentRole.ROYAL.value == "royal"

    def test_workflow_states(self):
        """測試 TestStatus 枚舉"""
        assert TestStatus.PENDING.value == "pending"
        assert TestStatus.RUNNING.value == "running"
        assert TestStatus.PASSED.value == "passed"
        assert TestStatus.FAILED.value == "failed"
        assert TestStatus.SKIPPED.value == "skipped"
        assert TestStatus.TIMEOUT.value == "timeout"

    def test_test_case_builder(self):
        """測試測試用例構建器"""
        builder = TestCaseBuilder("test_example")
        builder.with_setup(lambda: None).with_teardown(lambda: None)
        builder.add_step(lambda: True, "step 1")
        async def async_step():
            return True
        builder.add_async_step(async_step, "async step 1")
        test_case = builder.build()
        
        assert test_case.name == "test_example"
        assert test_case.setup is not None
        assert test_case.teardown is not None
        assert len(test_case.steps) == 2

    @pytest.mark.asyncio
    async def test_simple_workflow(self, harness):
        """測試簡單工作流"""
        async def test_fn():
            return True
        
        builder = TestCaseBuilder("simple_test")
        builder.add_step(test_fn, "simple step")
        test_case = builder.build()
        
        result = await harness.run_test(test_case)
        
        assert result.test_name == "simple_test"
        assert result.status in (TestStatus.PASSED, TestStatus.FAILED)
        assert result.duration >= 0

    @pytest.mark.asyncio
    async def test_workflow_with_multiple_agents(self, harness):
        """測試多 Agent 協作工作流"""
        steps_executed = []
        
        def step1():
            steps_executed.append("fizz_dispatch")
            return True
        
        def step2():
            steps_executed.append("pollen_implement")
            return True
        
        def step3():
            steps_executed.append("sentry_review")
            return True
        
        def step4():
            steps_executed.append("wax_archive")
            return True
        
        builder = TestCaseBuilder("multi_agent_test")
        builder.add_step(step1, "Fizz 派工")
        builder.add_step(step2, "Pollen 實作")
        builder.add_step(step3, "Sentry 審核")
        builder.add_step(step4, "Wax 歸檔")
        test_case = builder.build()
        
        result = await harness.run_test(test_case)
        
        assert result.status == TestStatus.PASSED
        assert len(steps_executed) == 4
        assert steps_executed == ["fizz_dispatch", "pollen_implement", "sentry_review", "wax_archive"]

    @pytest.mark.asyncio
    async def test_parallel_workflows(self, harness):
        """測試並行工作流執行"""
        results = []
        
        def make_test(name, delay):
            async def test_fn():
                await asyncio.sleep(delay)
                results.append(name)
                return True
            return test_fn
        
        test_cases = []
        for i in range(3):
            builder = TestCaseBuilder(f"parallel_test_{i}")
            builder.add_step(make_test(f"test_{i}", 0.01), f"step {i}")
            test_cases.append(builder.build())
        
        await harness.run_parallel(test_cases)
        
        assert len(results) == 3
        assert set(results) == {"test_0", "test_1", "test_2"}

    @pytest.mark.asyncio
    async def test_regression_detection(self, harness):
        """測試回歸檢測"""
        baseline_results = []
        
        def baseline_step():
            baseline_results.append("baseline")
            return True
        
        builder = TestCaseBuilder("regression_test")
        builder.add_step(baseline_step, "baseline step")
        test_case = builder.build()
        
        result1 = await harness.run_test(test_case)
        assert result1.status == TestStatus.PASSED
        
        result2 = await harness.run_test(test_case)
        assert result2.status == TestStatus.PASSED
        
        assert harness.get_history() is not None

    def test_create_harness_factory(self):
        """測試工廠函數"""
        from harness import create_harness
        h = create_harness({"test_timeout": 60})
        assert h.config["test_timeout"] == 60

    def test_create_test_case_factory(self):
        """測試測試用例構建器工廠"""
        from harness import create_test_case
        builder = create_test_case("factory_test")
        assert isinstance(builder, TestCaseBuilder)
        tc = builder.build()
        assert tc.name == "factory_test"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
