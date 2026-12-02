# A8 & A9 代碼庫 17 項核心模組 AST 符號完整性驗證表

> **驗證時間**：2026-12-02 15:51:51 UTC+08:00  
> **總體結果**：**17 / 17 PASS**

| # | 進化項目 | 檔案路徑 | 驗證核心符號 | 狀態 |
|---|---|---|---|---|
| 1 | A1 統一網關入口 | `crates/buzz-agent/src/gateway/mod.rs` | `LlmGateway` | ✅ PASS |
| 2 | A1 請求佇列 | `crates/buzz-agent/src/gateway/queue.rs` | `QueueConfig`, `TokenBucketQueue`, `QueuePermit` | ✅ PASS |
| 3 | A1 指數退避 | `crates/buzz-agent/src/gateway/backoff.rs` | `BackoffConfig`, `ExponentialBackoff` | ✅ PASS |
| 4 | A1 熔斷降級 | `crates/buzz-agent/src/gateway/fallback.rs` | `ModelTier`, `FallbackNode`, `FallbackEngine` | ✅ PASS |
| 5 | A1 Python 網關守護 | `scripts/buzz_llm_gateway.py` | `TokenBucket`, `calculate_backoff`, `GatewayHandler`, `run_server` | ✅ PASS |
| 6 | A2 Rust 健康守護 | `crates/buzz-agent/src/health_guardian.rs` | `RemediationType`, `RemediationAction`, `run_health_check_once`, `run_remediation` | ✅ PASS |
| 7 | A2 四維度指標收集 | `skills/system-health-guardian/metrics_collector.py` | `NodeType`, `MetricSample`, `MetricsCollector`, `SimpleMetricsCollector` | ✅ PASS |
| 8 | A2 自動熔斷器 | `skills/system-health-guardian/circuit_breaker.py` | `CircuitState`, `CircuitBreakerConfig`, `SimpleCircuitBreaker`, `SimpleCircuitBreakerRegistry` | ✅ PASS |
| 9 | A3 觸發器運行時 | `crates/buzz-agent/src/triggers/runtime.rs` | `TriggerRuntime` | ✅ PASS |
| 10 | A3 Cron 排程器 | `crates/buzz-agent/src/triggers/scheduler.rs` | `SchedulerConfig`, `Scheduler`, `preview_cron`, `parse_interval` | ✅ PASS |
| 11 | A4 Rust 全域語義路由 | `crates/buzz-agent/src/semantic_router.rs` | `RouterInput`, `RouteDecision`, `SemanticRouter`, `GlobalSemanticRouter` + `30300` | ✅ PASS |
| 12 | A4 Python 語義路由 | `skills/semantic-router/router.py` | `SemanticRouter`, `KeywordTagRouter` | ✅ PASS |
| 13 | A5 Rust 合規哨兵 | `crates/buzz-agent/src/compliance_sentinel.rs` | `AuditInput`, `ComplianceDecision`, `ComplianceSentinel`, `AutomatedComplianceSentinel` | ✅ PASS |
| 14 | A5 Python 合規哨兵 | `skills/compliance-audit-sentinel/sentinel.py` | `ComplianceSentinel` | ✅ PASS |
| 15 | A6 異步同步解析器 | `skills/upstream-sync-resolver/src/sync_orchestrator.py` | `SyncPhase`, `SyncState`, `UpstreamSyncOrchestrator`, `main` | ✅ PASS |
| 16 | A7 移交協議驗證器 | `scripts/antigravity_handoff_validator.py` | `HandoffBlock`, `parse_handoff_block`, `validate_handoff_block`, `run_self_tests` | ✅ PASS |
| 17 | A9 NIP-ER kind:30300 分發 | `crates/buzz-agent/src/daemon_dispatch.rs` | `EventDispatcher`, `dispatch` + `Kind::Custom(30300)` | ✅ PASS |
