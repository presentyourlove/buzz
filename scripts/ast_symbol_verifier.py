#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
A8 & A9: 代碼庫 17 項核心模組 AST 符號完整性驗證器 (scripts/ast_symbol_verifier.py)

用途：
1. 使用 Python 標準庫 `ast` 與結構化 Rust 符號解析器，自動掃描並驗證 17 項核心架構模組。
2. 涵蓋 A1~A7 核心元件及 A9 (`crates/buzz-agent/src/daemon_dispatch.rs` NIP-ER kind:30300 排程分發)。
3. 產出結構化驗證表至 `PLANS/AST_SYMBOL_INTEGRITY_REPORT.md`，若有缺漏則返回非零結束碼。
"""

import ast
import datetime
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
REPORT_PATH = REPO_ROOT / "PLANS" / "AST_SYMBOL_INTEGRITY_REPORT.md"

RUST_SYMBOL_PATTERN = re.compile(
    r"\b(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:struct|enum|trait|fn|const)\s+([A-Za-z_][A-Za-z0-9_]*)"
)


@dataclass(frozen=True)
class ModuleSpec:
    """單一核心模組之 AST 符號驗證規格。"""

    index: int
    domain: str
    rel_path: str
    language: str  # "rust" | "python"
    required_symbols: tuple[str, ...]
    required_literals: tuple[str, ...] = ()


CORE_MODULE_SPECS: tuple[ModuleSpec, ...] = (
    ModuleSpec(1, "A1 統一網關入口", "crates/buzz-agent/src/gateway/mod.rs", "rust", ("LlmGateway",)),
    ModuleSpec(2, "A1 請求佇列", "crates/buzz-agent/src/gateway/queue.rs", "rust", ("QueueConfig", "TokenBucketQueue", "QueuePermit")),
    ModuleSpec(3, "A1 指數退避", "crates/buzz-agent/src/gateway/backoff.rs", "rust", ("BackoffConfig", "ExponentialBackoff")),
    ModuleSpec(4, "A1 熔斷降級", "crates/buzz-agent/src/gateway/fallback.rs", "rust", ("ModelTier", "FallbackNode", "FallbackEngine")),
    ModuleSpec(5, "A1 Python 網關守護", "scripts/buzz_llm_gateway.py", "python", ("TokenBucket", "calculate_backoff", "GatewayHandler", "run_server")),
    ModuleSpec(6, "A2 Rust 健康守護", "crates/buzz-agent/src/health_guardian.rs", "rust", ("RemediationType", "RemediationAction", "run_health_check_once", "run_remediation")),
    ModuleSpec(7, "A2 四維度指標收集", "skills/system-health-guardian/metrics_collector.py", "python", ("NodeType", "MetricSample", "MetricsCollector", "SimpleMetricsCollector")),
    ModuleSpec(8, "A2 自動熔斷器", "skills/system-health-guardian/circuit_breaker.py", "python", ("CircuitState", "CircuitBreakerConfig", "SimpleCircuitBreaker", "SimpleCircuitBreakerRegistry")),
    ModuleSpec(9, "A3 觸發器運行時", "crates/buzz-agent/src/triggers/runtime.rs", "rust", ("TriggerRuntime",)),
    ModuleSpec(10, "A3 Cron 排程器", "crates/buzz-agent/src/triggers/scheduler.rs", "rust", ("SchedulerConfig", "Scheduler", "preview_cron", "parse_interval")),
    ModuleSpec(11, "A4 Rust 全域語義路由", "crates/buzz-agent/src/semantic_router.rs", "rust", ("RouterInput", "RouteDecision", "SemanticRouter", "GlobalSemanticRouter"), ("30300",)),
    ModuleSpec(12, "A4 Python 語義路由", "skills/semantic-router/router.py", "python", ("SemanticRouter", "KeywordTagRouter")),
    ModuleSpec(13, "A5 Rust 合規哨兵", "crates/buzz-agent/src/compliance_sentinel.rs", "rust", ("AuditInput", "ComplianceDecision", "ComplianceSentinel", "AutomatedComplianceSentinel")),
    ModuleSpec(14, "A5 Python 合規哨兵", "skills/compliance-audit-sentinel/sentinel.py", "python", ("ComplianceSentinel",)),
    ModuleSpec(15, "A6 異步同步解析器", "skills/upstream-sync-resolver/src/sync_orchestrator.py", "python", ("SyncPhase", "SyncState", "UpstreamSyncOrchestrator", "main")),
    ModuleSpec(16, "A7 移交協議驗證器", "scripts/antigravity_handoff_validator.py", "python", ("HandoffBlock", "parse_handoff_block", "validate_handoff_block", "run_self_tests")),
    ModuleSpec(17, "A9 NIP-ER kind:30300 分發", "crates/buzz-agent/src/daemon_dispatch.rs", "rust", ("EventDispatcher", "dispatch"), ("Kind::Custom(30300)",)),
)


@dataclass
class VerificationRow:
    """單一模組驗證結果紀錄。"""

    spec: ModuleSpec
    passed: bool
    found_symbols: list[str]
    missing_symbols: list[str]
    missing_literals: list[str]
    error: Optional[str] = None


def extract_python_symbols(source: str) -> set[str]:
    """透過標準庫 ast.parse 精準提取 Python 類別、函式與非同步函式符號。"""
    tree = ast.parse(source)
    symbols: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            symbols.add(node.name)
    return symbols


def extract_rust_symbols(source: str) -> set[str]:
    """提取 Rust 結構體、列舉、特徵、函式與常數宣告符號。"""
    return set(RUST_SYMBOL_PATTERN.findall(source))


def verify_module(spec: ModuleSpec, root: Path = REPO_ROOT) -> VerificationRow:
    """驗證單一模組檔案是否存在且具備全部規定之符號與關鍵字面量。"""
    file_path = root / spec.rel_path
    if not file_path.is_file():
        return VerificationRow(
            spec=spec,
            passed=False,
            found_symbols=[],
            missing_symbols=list(spec.required_symbols),
            missing_literals=list(spec.required_literals),
            error="檔案不存在",
        )

    source = file_path.read_text(encoding="utf-8", errors="replace")
    try:
        if spec.language == "python":
            declared = extract_python_symbols(source)
        elif spec.language == "rust":
            declared = extract_rust_symbols(source)
        else:
            return VerificationRow(
                spec=spec,
                passed=False,
                found_symbols=[],
                missing_symbols=list(spec.required_symbols),
                missing_literals=list(spec.required_literals),
                error=f"不支援的語言類型: {spec.language}",
            )
    except SyntaxError as exc:
        return VerificationRow(
            spec=spec,
            passed=False,
            found_symbols=[],
            missing_symbols=list(spec.required_symbols),
            missing_literals=list(spec.required_literals),
            error=f"AST 語法解析錯誤: {exc}",
        )

    found = [s for s in spec.required_symbols if s in declared]
    missing_syms = [s for s in spec.required_symbols if s not in declared]
    missing_lits = [lit for lit in spec.required_literals if lit not in source]
    passed = (not missing_syms) and (not missing_lits)

    return VerificationRow(
        spec=spec,
        passed=passed,
        found_symbols=found,
        missing_symbols=missing_syms,
        missing_literals=missing_lits,
    )


def render_markdown_report(rows: list[VerificationRow]) -> str:
    """將 17 項驗證結果渲染為標準 Markdown 完整性驗證表。"""
    passed_count = sum(1 for r in rows if r.passed)
    total = len(rows)
    now_str = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S %Z")

    lines = [
        "# A8 & A9 代碼庫 17 項核心模組 AST 符號完整性驗證表",
        "",
        f"> **驗證時間**：{now_str}  ",
        f"> **總體結果**：**{passed_count} / {total} PASS**",
        "",
        "| # | 進化項目 | 檔案路徑 | 驗證核心符號 | 狀態 |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        status = "✅ PASS" if r.passed else f"❌ FAIL ({r.error or '缺漏'})"
        syms = ", ".join(f"`{s}`" for s in r.spec.required_symbols)
        if r.spec.required_literals:
            lits = ", ".join(f"`{l}`" for l in r.spec.required_literals)
            syms = f"{syms} + {lits}"
        lines.append(f"| {r.spec.index} | {r.spec.domain} | `{r.spec.rel_path}` | {syms} | {status} |")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    rows = [verify_module(spec) for spec in CORE_MODULE_SPECS]
    report_md = render_markdown_report(rows)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report_md, encoding="utf-8")

    passed_count = sum(1 for r in rows if r.passed)
    total = len(rows)
    for r in rows:
        flag = "PASS" if r.passed else "FAIL"
        print(f"[{flag}] #{r.spec.index:02d} {r.spec.domain} -> {r.spec.rel_path}")
        if not r.passed:
            print(f"       error={r.error}, missing_symbols={r.missing_symbols}, missing_literals={r.missing_literals}")

    print(f"\n[SUMMARY] AST 符號完整性驗證：{passed_count}/{total} PASS (報告已產出至 {REPORT_PATH.relative_to(REPO_ROOT)})")
    return 0 if passed_count == total else 1


if __name__ == "__main__":
    sys.exit(main())
