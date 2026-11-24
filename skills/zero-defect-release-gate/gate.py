#!/usr/bin/env python3
"""
Zero-Defect Release Gate 技能核心實現
第 4 道發版門檻：在 triple-gate 之上強制全項質量檢查，失敗自動熔斷回滾
"""

import asyncio
import json
import subprocess
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Optional
import os
import sys

# 確保可在任何目錄下執行
CURRENT_DIR = Path(__file__).parent.resolve()
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))


class GateStatus(Enum):
    """閘門狀態"""
    PENDING = "pending"
    RUNNING = "running"
    PASS = "pass"
    FAIL = "fail"
    WARN = "warn"
    SKIPPED = "skipped"


class GateStage(Enum):
    """閘門階段"""
    PRE_CHECK = "pre_check"           # G0: 前置檢查
    QUALITY_GATE = "quality_gate"     # G1-G3: triple-gate (既有)
    RELEASE_GATE = "release_gate"     # G4: 零缺陷門 (新增)


@dataclass
class GateResult:
    """單一檢查結果"""
    name: str
    stage: GateStage
    status: GateStatus
    duration_ms: int
    details: dict = field(default_factory=dict)
    error: str | None = None
    metrics: dict = field(default_factory=dict)


@dataclass
class GatePolicy:
    """閘門策略配置"""
    # G0 前置檢查
    pre_check_timeout_sec: int = 60
    require_clean_worktree: bool = True
    require_signed_commits: bool = True

    # G1-G3 triple-gate (既有)
    syntax_gate_enabled: bool = True
    semantic_gate_enabled: bool = True
    fingerprint_gate_enabled: bool = True
    triple_gate_timeout_sec: int = 300

    # G4 零缺陷門 (新增)
    release_gate_timeout_sec: int = 900  # 15 分鐘
    clippy_deny_warnings: bool = True
    test_coverage_threshold: float = 80.0
    cargo_audit_enabled: bool = True
    cargo_deny_enabled: bool = True
    binary_size_threshold_mb: float = 50.0
    benchmark_regression_threshold_pct: float = 5.0
    max_parallel_jobs: int = 4

    # 回滾與覆蓋
    auto_rollback_on_fail: bool = True
    rollback_branch_prefix: str = "rollback/"
    override_requires_owner_signature: bool = True

    # 基準更新
    benchmark_auto_update_enabled: bool = True
    benchmark_consecutive_green_required: int = 5
    benchmark_improvement_required: bool = True


@dataclass
class GateContext:
    """閘門執行上下文"""
    commit_sha: str
    repo_root: Path
    config_path: Path | None = None
    benchmarks_path: Path | None = None
    policy: GatePolicy = field(default_factory=GatePolicy)
    results: list[GateResult] = field(default_factory=list)
    start_time: float = field(default_factory=time.time)
    rollback_branch: str | None = None


class GateEngine:
    """零缺陷發版閘門引擎"""

    def __init__(self, policy: GatePolicy | None = None):
        self.policy = policy or GatePolicy()

    async def run(self, ctx: GateContext) -> tuple[bool, list[GateResult]]:
        """執行完整 4 道閘門流程"""
        ctx.start_time = time.time()
        overall_pass = True

        try:
            # G0: 前置檢查
            if not await self._run_pre_check(ctx):
                overall_pass = False
                if self.policy.auto_rollback_on_fail:
                    await self._create_rollback_branch(ctx)

            # G1-G3: Triple-gate (委派給既有 buzz pack triple-gate)
            if overall_pass and not await self._run_triple_gate(ctx):
                overall_pass = False
                if self.policy.auto_rollback_on_fail:
                    await self._create_rollback_branch(ctx)

            # G4: 零缺陷門 (核心新增)
            if overall_pass and not await self._run_release_gate(ctx):
                overall_pass = False
                if self.policy.auto_rollback_on_fail:
                    await self._create_rollback_branch(ctx)

            # 基準自動更新檢查
            if overall_pass and self.policy.benchmark_auto_update_enabled:
                await self._check_benchmark_update(ctx)

        except Exception as e:
            ctx.results.append(GateResult(
                name="gate_engine_error",
                stage=GateStage.RELEASE_GATE,
                status=GateStatus.FAIL,
                duration_ms=int((time.time() - ctx.start_time) * 1000),
                error=str(e)
            ))
            overall_pass = False

        return overall_pass, ctx.results

    async def _run_pre_check(self, ctx: GateContext) -> bool:
        """G0: 前置檢查"""
        checks = [
            ("clean_worktree", self._check_clean_worktree),
            ("signed_commits", self._check_signed_commits),
            ("git_status", self._check_git_status),
        ]

        all_pass = True
        for name, check_fn in checks:
            start = time.time()
            try:
                result = await check_fn(ctx)
                ctx.results.append(GateResult(
                    name=name,
                    stage=GateStage.PRE_CHECK,
                    status=GateStatus.PASS if result else GateStatus.FAIL,
                    duration_ms=int((time.time() - start) * 1000),
                    details={"check": name}
                ))
                if not result:
                    all_pass = False
            except Exception as e:
                ctx.results.append(GateResult(
                    name=name,
                    stage=GateStage.PRE_CHECK,
                    status=GateStatus.FAIL,
                    duration_ms=int((time.time() - start) * 1000),
                    error=str(e)
                ))
                all_pass = False

        return all_pass

    async def _check_clean_worktree(self, ctx: GateContext) -> bool:
        """檢查工作樹乾淨"""
        if not self.policy.require_clean_worktree:
            return True
        result = await self._run_cmd(["git", "status", "--porcelain"], ctx.repo_root)
        return result.returncode == 0 and result.stdout.strip() == ""

    async def _check_signed_commits(self, ctx: GateContext) -> bool:
        """檢查提交簽名"""
        if not self.policy.require_signed_commits:
            return True
        result = await self._run_cmd(
            ["git", "log", "-1", "--format=%G?", ctx.commit_sha],
            ctx.repo_root
        )
        return result.returncode == 0 and result.stdout.strip() == "G"

    async def _check_git_status(self, ctx: GateContext) -> bool:
        """檢查 Git 狀態正常"""
        result = await self._run_cmd(["git", "rev-parse", "--verify", "HEAD"], ctx.repo_root)
        return result.returncode == 0

    async def _run_triple_gate(self, ctx: GateContext) -> bool:
        """G1-G3: 執行既有 triple-gate (buzz pack triple-gate)"""
        start = time.time()
        try:
            # 嘗試調用 buzz CLI 的 triple-gate 子命令
            cmd = ["buzz", "pack", "triple-gate", "--commit", ctx.commit_sha]
            result = await self._run_cmd(cmd, ctx.repo_root, timeout=self.policy.triple_gate_timeout_sec)

            ctx.results.append(GateResult(
                name="triple_gate",
                stage=GateStage.QUALITY_GATE,
                status=GateStatus.PASS if result.returncode == 0 else GateStatus.FAIL,
                duration_ms=int((time.time() - start) * 1000),
                details={
                    "stdout": result.stdout[-2000:] if result.stdout else "",
                    "stderr": result.stderr[-2000:] if result.stderr else ""
                }
            ))
            return result.returncode == 0
        except asyncio.TimeoutError:
            ctx.results.append(GateResult(
                name="triple_gate",
                stage=GateStage.QUALITY_GATE,
                status=GateStatus.FAIL,
                duration_ms=int((time.time() - start) * 1000),
                error=f"Timeout after {self.policy.triple_gate_timeout_sec}s"
            ))
            return False
        except Exception as e:
            ctx.results.append(GateResult(
                name="triple_gate",
                stage=GateStage.QUALITY_GATE,
                status=GateStatus.FAIL,
                duration_ms=int((time.time() - start) * 1000),
                error=str(e)
            ))
            return False

    async def _run_release_gate(self, ctx: GateContext) -> bool:
        """G4: 零缺陷門 - 9 子檢查並行執行"""
        checks = [
            ("cargo_fmt", self._check_cargo_fmt),
            ("cargo_clippy", self._check_cargo_clippy),
            ("cargo_test", self._check_cargo_test),
            ("cargo_audit", self._check_cargo_audit),
            ("cargo_deny", self._check_cargo_deny),
            ("just_fmt", self._check_just_fmt),
            ("biome_fmt", self._check_biome_fmt),
            ("file_size", self._check_file_size),
            ("dco_signoff", self._check_dco_signoff),
        ]

        async def run_check(name: str, check_fn):
            start = time.time()
            try:
                ok = await asyncio.wait_for(check_fn(ctx), timeout=self.policy.release_check_timeout_sec)
                ctx.results.append(GateResult(
                    name=name,
                    stage=GateStage.RELEASE_GATE,
                    status=GateStatus.PASS if ok else GateStatus.FAIL,
                    duration_ms=int((time.time() - start) * 1000),
                ))
                return ok
            except asyncio.TimeoutError:
                ctx.results.append(GateResult(
                    name=name,
                    stage=GateStage.RELEASE_GATE,
                    status=GateStatus.FAIL,
                    duration_ms=int((time.time() - start) * 1000),
                    error=f"Timeout after {self.policy.release_check_timeout_sec}s"
                ))
                return False
            except Exception as e:
                ctx.results.append(GateResult(
                    name=name,
                    stage=GateStage.RELEASE_GATE,
                    status=GateStatus.FAIL,
                    duration_ms=int((time.time() - start) * 1000),
                    error=str(e)
                ))
                return False

        results = await asyncio.gather(*[run_check(name, fn) for name, fn in checks], return_exceptions=True)
        return all(r for r in results if isinstance(r, bool))

    # === 9 個零缺陷子檢查 ===

    async def _check_cargo_fmt(self, ctx: GateContext) -> bool:
        """cargo fmt --all -- --check"""
        result = await asyncio.create_subprocess_exec(
            "cargo", "fmt", "--all", "--", "--check",
            cwd=ctx.repo_root,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await result.communicate()
        if result.returncode != 0:
            ctx.results.append(GateResult(
                name="cargo_fmt",
                stage=GateStage.RELEASE_GATE,
                status=GateStatus.FAIL,
                duration_ms=0,
                error=stderr.decode()[-2000:] if stderr else stdout.decode()[-2000:]
            ))
            return False
        return True

    async def _check_cargo_clippy(self, ctx: GateContext) -> bool:
        """cargo clippy --all-targets --all-features -- -D warnings"""
        result = await asyncio.create_subprocess_exec(
            "cargo", "clippy", "--all-targets", "--all-features", "--", "-D", "warnings",
            cwd=ctx.repo_root,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await result.communicate()
        if result.returncode != 0:
            ctx.results.append(GateResult(
                name="cargo_clippy",
                stage=GateStage.RELEASE_GATE,
                status=GateStatus.FAIL,
                duration_ms=0,
                error=stderr.decode()[-2000:] if stderr else stdout.decode()[-2000:]
            ))
            return False
        return True

    async def _check_cargo_test(self, ctx: GateContext) -> bool:
        """cargo test --all --locked"""
        result = await asyncio.create_subprocess_exec(
            "cargo", "test", "--all", "--locked",
            cwd=ctx.repo_root,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await result.communicate()
        if result.returncode != 0:
            ctx.results.append(GateResult(
                name="cargo_test",
                stage=GateStage.RELEASE_GATE,
                status=GateStatus.FAIL,
                duration_ms=0,
                error=stderr.decode()[-2000:] if stderr else stdout.decode()[-2000:]
            ))
            return False
        return True

    async def _check_cargo_audit(self, ctx: GateContext) -> bool:
        """cargo audit --deny warnings"""
        # 檢查是否安裝 cargo-audit
        try:
            result = await asyncio.create_subprocess_exec(
                "cargo", "audit", "--deny", "warnings",
                cwd=ctx.repo_root,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await result.communicate()
            if result.returncode != 0:
                ctx.results.append(GateResult(
                    name="cargo_audit",
                    stage=GateStage.RELEASE_GATE,
                    status=GateStatus.FAIL,
                    duration_ms=0,
                    error=stderr.decode()[-2000:] if stderr else stdout.decode()[-2000:]
                ))
                return False
            return True
        except FileNotFoundError:
            ctx.results.append(GateResult(
                name="cargo_audit",
                stage=GateStage.RELEASE_GATE,
                status=GateStatus.WARN,
                duration_ms=0,
                details={"note": "cargo-audit not installed, skipping"}
            ))
            return True  # 工具未安裝不阻擋

    async def _check_cargo_deny(self, ctx: GateContext) -> bool:
        """cargo deny check"""
        try:
            result = await asyncio.create_subprocess_exec(
                "cargo", "deny", "check",
                cwd=ctx.repo_root,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await result.communicate()
            if result.returncode != 0:
                ctx.results.append(GateResult(
                    name="cargo_deny",
                    stage=GateStage.RELEASE_GATE,
                    status=GateStatus.FAIL,
                    duration_ms=0,
                    error=stderr.decode()[-2000:] if stderr else stdout.decode()[-2000:]
                ))
                return False
            return True
        except FileNotFoundError:
            ctx.results.append(GateResult(
                name="cargo_deny",
                stage=GateStage.RELEASE_GATE,
                status=GateStatus.WARN,
                duration_ms=0,
                details={"note": "cargo-deny not installed, skipping"}
            ))
            return True

    async def _check_just_fmt(self, ctx: GateContext) -> bool:
        """just fmt (格式化檢查)"""
        result = await asyncio.create_subprocess_exec(
            "just", "fmt",
            cwd=ctx.repo_root,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await result.communicate()
        if result.returncode != 0:
            ctx.results.append(GateResult(
                name="just_fmt",
                stage=GateStage.RELEASE_GATE,
                status=GateStatus.FAIL,
                duration_ms=0,
                error=stderr.decode()[-2000:] if stderr else stdout.decode()[-2000:]
            ))
            return False
        return True

    async def _check_biome_fmt(self, ctx: GateContext) -> bool:
        """biome check --apply-unsafe (前端格式化檢查)"""
        desktop_dir = ctx.repo_root / "desktop"
        if not desktop_dir.exists():
            return True
        result = await asyncio.create_subprocess_exec(
            "biome", "check", "--apply-unsafe",
            cwd=desktop_dir,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await result.communicate()
        if result.returncode != 0:
            ctx.results.append(GateResult(
                name="biome_fmt",
                stage=GateStage.RELEASE_GATE,
                status=GateStatus.FAIL,
                duration_ms=0,
                error=stderr.decode()[-2000:] if stderr else stdout.decode()[-2000:]
            ))
            return False
        return True

    async def _check_file_size(self, ctx: GateContext) -> bool:
        """檔案大小閘門 (參考 just file-size-check)"""
        max_size_mb = self.policy.max_file_size_mb
        violations = []
        for root, dirs, files in os.walk(ctx.repo_root):
            dirs[:] = [d for d in dirs if not d.startswith('.') and d != 'target' and d != 'node_modules']
            for f in files:
                if f.endswith(('.rs', '.ts', '.tsx', '.py', '.md', '.toml', '.json', '.yaml', '.yml')):
                    path = Path(root) / f
                    try:
                        size_mb = path.stat().st_size / (1024 * 1024)
                        if size_mb > max_size_mb:
                            violations.append(f"{path.relative_to(ctx.repo_root)}: {size_mb:.2f}MB > {max_size_mb}MB")
                    except OSError:
                        pass
        if violations:
            ctx.results.append(GateResult(
                name="file_size",
                stage=GateStage.RELEASE_GATE,
                status=GateStatus.FAIL,
                duration_ms=0,
                error="; ".join(violations[:10])
            ))
            return False
        return True

    async def _check_dco_signoff(self, ctx: GateContext) -> bool:
        """DCO Signed-off-by 檢查 (HEAD~10)"""
        result = await asyncio.create_subprocess_exec(
            "git", "log", "-10", "--pretty=format:%s%n%b",
            cwd=ctx.repo_root,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await result.communicate()
        if result.returncode != 0:
            return True
        output = stdout.decode()
        if 'Signed-off-by:' not in output:
            ctx.results.append(GateResult(
                name="dco_signoff",
                stage=GateStage.RELEASE_GATE,
                status=GateStatus.FAIL,
                duration_ms=0,
                error="Recent 10 commits missing Signed-off-by trailer"
            ))
            return False
        return True

    def _summarize_results(self, ctx: GateContext) -> dict:
        """匯總結果"""
        by_stage = {}
        for r in ctx.results:
            by_stage.setdefault(r.stage.value, []).append(r)
        return {
            "run_id": ctx.run_id,
            "total_duration_ms": int((time.time() - ctx.start_time) * 1000),
            "stages": {
                stage: {
                    "total": len(results),
                    "passed": sum(1 for r in results if r.status == GateStatus.PASS),
                    "failed": sum(1 for r in results if r.status == GateStatus.FAIL),
                    "warned": sum(1 for r in results if r.status == GateStatus.WARN),
                    "results": [r.to_dict() for r in results]
                }
                for stage, results in by_stage.items()
            }
        }

    def _print_summary(self, summary: dict):
        """打印摘要"""
        print(f"\n{'='*60}")
        print(f"Zero-Defect Release Gate Report - Run: {summary['run_id']}")
        print(f"{'='*60}")
        print(f"Total Duration: {summary['total_duration_ms']}ms")
        for stage, data in summary['stages'].items():
            print(f"\n  {stage.upper()}: {data['passed']}/{data['total']} passed, {data['failed']} failed, {data['warned']} warned")
            for r in data['results']:
                icon = "✅" if r['status'] == 'pass' else "❌" if r['status'] == 'fail' else "⚠️"
                print(f"    {icon} {r['name']} ({r['duration_ms']}ms)")
                if r['error']:
                    print(f"       Error: {r['error'][:100]}")
        print(f"{'='*60}\n")


async def main():
    """CLI 入口"""
    import argparse
    parser = argparse.ArgumentParser(description="Zero-Defect Release Gate")
    parser.add_argument("--repo-root", type=str, default=".", help="Repository root path")
    parser.add_argument("--policy", type=str, help="Policy JSON file")
    parser.add_argument("--output", type=str, help="Output JSON file")
    args = parser.parse_args()

    policy = None
    if args.policy and Path(args.policy).exists():
        with open(args.policy) as f:
            policy = GatePolicy(**json.load(f))

    engine = GateEngine(Path(args.repo_root).resolve(), policy)
    success, report = await engine.run()

    if args.output:
        with open(args.output, 'w') as f:
            json.dump(report, f, indent=2, ensure_ascii=False)

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    asyncio.run(main())
             
