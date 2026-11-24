#!/usr/bin/env python3
"""
Zero-Defect Release Gate 測試套件
測試發版閘門的核心功能
"""

import asyncio
import json
import tempfile
import os
from pathlib import Path
import sys

# 動態添加當前目錄到 sys.path
CURRENT_DIR = Path(__file__).parent
sys.path.insert(0, str(CURRENT_DIR))

import pytest
from gate import (
    GateEngine,
    GatePolicy,
    GateContext,
    GateResult,
    GateStage,
    GateStatus,
)


class TestGatePolicy:
    """測試 GatePolicy 配置"""

    def test_default_policy(self):
        """測試預設配置"""
        policy = GatePolicy()
        # 只測試存在的字段
        assert hasattr(policy, 'pre_check_timeout_sec')
        assert hasattr(policy, 'triple_gate_timeout_sec')
        assert hasattr(policy, 'release_gate_timeout_sec')
        assert hasattr(policy, 'auto_rollback_on_fail')
        assert hasattr(policy, 'benchmark_auto_update_enabled')

    def test_custom_policy(self):
        """測試自定義配置 - 使用實際存在的字段"""
        policy = GatePolicy(
            pre_check_timeout_sec=60,
            triple_gate_timeout_sec=300,
            release_gate_timeout_sec=600,
            auto_rollback_on_fail=False,
            benchmark_auto_update_enabled=False,
        )
        assert policy.pre_check_timeout_sec == 60
        assert policy.triple_gate_timeout_sec == 300
        assert policy.release_gate_timeout_sec == 600
        assert policy.auto_rollback_on_fail is False
        assert policy.benchmark_auto_update_enabled is False


class TestGateResult:
    """測試 GateResult 數據結構"""

    def test_pass_result(self):
        """測試通過結果"""
        result = GateResult(
            name="test_check",
            stage=GateStage.PRE_CHECK,
            status=GateStatus.PASS,
            duration_ms=100,
            details={"key": "value"},
        )
        assert result.name == "test_check"
        assert result.stage == GateStage.PRE_CHECK
        assert result.status == GateStatus.PASS
        assert result.duration_ms == 100
        assert result.details == {"key": "value"}
        assert result.error is None

    def test_fail_result(self):
        """測試失敗結果"""
        result = GateResult(
            name="test_check",
            stage=GateStage.RELEASE_GATE,
            status=GateStatus.FAIL,
            duration_ms=50,
            error="Something went wrong",
        )
        assert result.status == GateStatus.FAIL
        assert result.error == "Something went wrong"

    def test_warn_result(self):
        """測試警告結果"""
        result = GateResult(
            name="test_check",
            stage=GateStage.QUALITY_GATE,
            status=GateStatus.WARN,
            duration_ms=75,
        )
        assert result.status == GateStatus.WARN

    def test_skipped_result(self):
        """測試跳過結果"""
        result = GateResult(
            name="test_check",
            stage=GateStage.PRE_CHECK,
            status=GateStatus.SKIPPED,
            duration_ms=10,
        )
        assert result.status == GateStatus.SKIPPED

    def test_result_attributes(self):
        """測試結果屬性訪問（替代 to_dict）"""
        result = GateResult(
            name="test_check",
            stage=GateStage.PRE_CHECK,
            status=GateStatus.PASS,
            duration_ms=100,
            details={"key": "value"},
        )
        assert result.name == "test_check"
        assert result.stage == GateStage.PRE_CHECK
        assert result.status == GateStatus.PASS
        assert result.duration_ms == 100
        assert result.details == {"key": "value"}
        assert result.error is None
        assert result.metrics == {}


class TestGateContext:
    """測試 GateContext 上下文"""

    def test_context_creation(self):
        """測試上下文創建"""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_root = Path(tmpdir)
            ctx = GateContext(commit_sha="abc123", repo_root=repo_root)
            assert ctx.commit_sha == "abc123"
            assert ctx.repo_root == repo_root
            assert ctx.results == []
            # run_id 不是屬性，使用 start_time
            assert ctx.start_time > 0
            assert ctx.policy is not None
            assert ctx.rollback_branch is None
            assert ctx.config_path is None
            assert ctx.benchmarks_path is None


class TestGateEngine:
    """測試 GateEngine 核心邏輯"""

    @pytest.fixture
    def temp_repo(self):
        """創建臨時倉庫"""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_root = Path(tmpdir)
            (repo_root / "Cargo.toml").write_text("""
[package]
name = "test"
version = "0.1.0"
edition = "2021"
""")
            (repo_root / "src").mkdir()
            (repo_root / "src" / "lib.rs").write_text("// test\n")
            yield repo_root

    @pytest.fixture
    def policy(self):
        """測試配置"""
        return GatePolicy(
            pre_check_timeout_sec=30,
            triple_gate_timeout_sec=30,
            release_gate_timeout_sec=30,
        )

    @pytest.fixture
    def engine(self, policy):
        """測試引擎"""
        return GateEngine(policy)

    @pytest.mark.asyncio
    async def test_pre_check_stage(self, engine, temp_repo):
        """測試 Pre-check 階段"""
        ctx = GateContext(commit_sha="abc123", repo_root=temp_repo)
        success, results = await engine.run(ctx)
        
        # 至少應該有結果
        assert len(results) > 0
        
        # 檢查 pre_check 階段的結果
        pre_check_results = [r for r in results if r.stage == GateStage.PRE_CHECK]
        assert len(pre_check_results) > 0
        
        # 如果沒有 cargo，可能會失敗，但不應該崩潰
        for r in pre_check_results:
            assert r.status in (GateStatus.PASS, GateStatus.FAIL, GateStatus.WARN, GateStatus.SKIPPED)
            assert r.duration_ms >= 0

    @pytest.mark.asyncio
    async def test_run_returns_tuple(self, engine, temp_repo):
        """測試 run 返回 (bool, list[GateResult])"""
        ctx = GateContext(commit_sha="abc123", repo_root=temp_repo)
        result = await engine.run(ctx)
        
        assert isinstance(result, tuple)
        assert len(result) == 2
        success, results = result
        assert isinstance(success, bool)
        assert isinstance(results, list)
        assert all(isinstance(r, GateResult) for r in results)

    @pytest.mark.asyncio
    async def test_results_have_required_fields(self, engine, temp_repo):
        """測試結果包含必要字段"""
        ctx = GateContext(commit_sha="abc123", repo_root=temp_repo)
        success, results = await engine.run(ctx)
        
        for r in results:
            assert hasattr(r, "name")
            assert hasattr(r, "stage")
            assert hasattr(r, "status")
            assert hasattr(r, "duration_ms")
            assert hasattr(r, "details")
            assert hasattr(r, "error")
            assert hasattr(r, "metrics")
            assert isinstance(r.name, str)
            assert isinstance(r.duration_ms, int)
            assert r.duration_ms >= 0

    @pytest.mark.asyncio
    async def test_context_results_populated(self, engine, temp_repo):
        """測試上下文結果被填充"""
        ctx = GateContext(commit_sha="abc123", repo_root=temp_repo)
        await engine.run(ctx)
        
        assert len(ctx.results) > 0
        assert all(isinstance(r, GateResult) for r in ctx.results)


class TestGateStages:
    """測試三個階段枚舉"""

    def test_gate_stage_values(self):
        """測試階段枚舉值"""
        assert GateStage.PRE_CHECK.value == "pre_check"
        assert GateStage.QUALITY_GATE.value == "quality_gate"
        assert GateStage.RELEASE_GATE.value == "release_gate"

    def test_gate_status_values(self):
        """測試狀態枚舉值"""
        assert GateStatus.PENDING.value == "pending"
        assert GateStatus.RUNNING.value == "running"
        assert GateStatus.PASS.value == "pass"
        assert GateStatus.FAIL.value == "fail"
        assert GateStatus.WARN.value == "warn"
        assert GateStatus.SKIPPED.value == "skipped"


class TestIntegration:
    """集成測試"""

    @pytest.mark.asyncio
    async def test_full_pipeline_execution(self):
        """測試完整管道執行"""
        with tempfile.TemporaryDirectory() as tmpdir:
            repo_root = Path(tmpdir)
            (repo_root / "Cargo.toml").write_text("""
[package]
name = "integration_test"
version = "0.1.0"
edition = "2021"
""")
            (repo_root / "src").mkdir()
            (repo_root / "src" / "lib.rs").write_text("pub fn hello() {}\n")
            
            policy = GatePolicy(
                pre_check_timeout_sec=30,
                triple_gate_timeout_sec=30,
                release_gate_timeout_sec=30,
            )
            engine = GateEngine(policy)
            
            ctx = GateContext(commit_sha="integration_test", repo_root=repo_root)
            success, results = await engine.run(ctx)
            
            # 應該有結果產生
            assert len(results) > 0
            
            # 所有結果都應該有有效狀態
            for r in results:
                assert r.status in (GateStatus.PASS, GateStatus.FAIL, GateStatus.WARN, GateStatus.SKIPPED)

    @pytest.mark.asyncio
    async def test_concurrent_contexts(self):
        """測試並發上下文（模擬並行發版）"""
        async def run_gate(commit_sha: str):
            with tempfile.TemporaryDirectory() as tmpdir:
                repo_root = Path(tmpdir)
                (repo_root / "Cargo.toml").write_text("""
[package]
name = "concurrent_test"
version = "0.1.0"
edition = "2021"
""")
                (repo_root / "src").mkdir()
                (repo_root / "src" / "lib.rs").write_text("// test\n")
                
                policy = GatePolicy(
                    pre_check_timeout_sec=30,
                    triple_gate_timeout_sec=30,
                    release_gate_timeout_sec=30,
                )
                engine = GateEngine(policy)
                
                ctx = GateContext(commit_sha=commit_sha, repo_root=repo_root)
                return await engine.run(ctx)
        
        # 並發運行 3 個
        tasks = [run_gate(f"commit_{i}") for i in range(3)]
        results = await asyncio.gather(*tasks)
        
        # 所有都應該完成
        assert len(results) == 3
        for success, gate_results in results:
            assert isinstance(success, bool)
            assert isinstance(gate_results, list)
            assert len(gate_results) > 0
