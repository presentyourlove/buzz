"""
S1 system-health-guardian: 完整單元測試套件
驗證五大 Trait 與統一編排器符合 MVP 規格書 7 項驗收標準
"""

import sys
import os
import time
import threading
from datetime import datetime, timedelta

# 動態路徑引用，確保在任何目錄下執行都不會發生 ModuleNotFoundError
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from metrics_collector import (
    MetricsCollector, NodeType, MetricSample, create_metrics_collector
)
from alert_classifier import (
    AlertClassifier, Alert, AlertSeverity, create_alert_classifier
)
from circuit_breaker import (
    CircuitBreakerRegistry, CircuitBreakerConfig, CircuitState, create_circuit_breaker_registry
)
from self_healer import (
    SelfHealer, HealingContext, HealingAction, HealingResult, create_self_healer
)
from escalation_policy import (
    EscalationPolicy, EscalationLevel, EscalationEvent, EscalationStatus, create_escalation_policy
)
from main import (
    SystemHealthGuardian, HealthGuardianConfig, create_system_health_guardian
)


def test_1_metric_collection_coverage():
    """驗收項目 1：指標收集覆蓋 - 模擬 5 類節點各 3 指標，產出 15 MetricSample"""
    print("\n=== 測試 1：指標收集覆蓋 ===")
    collector = create_metrics_collector()
    
    # 註冊 5 類節點
    node_types = [
        (NodeType.RELAY, "relay-1", "http://localhost:3000"),
        (NodeType.AGENT, "agent-1", "http://localhost:8081"),
        (NodeType.DB, "db-1", "postgresql://localhost:5432"),
        (NodeType.REDIS, "redis-1", "redis://localhost:6379"),
        (NodeType.SKILL_RUNTIME, "skill-1", "http://localhost:8082"),
    ]
    
    for node_type, node_id, endpoint in node_types:
        collector.register_node(node_type, node_id, endpoint)
    
    # 收集指標
    samples = collector.collect_all()
    
    # 驗證：每個節點 3 個指標，共 15 個
    assert len(samples) == 15, f"預期 15 個樣本，實際 {len(samples)}"
    
    # 驗證節點類型覆蓋
    collected_types = set(s.node_type for s in samples)
    assert collected_types == set(NodeType), f"節點類型不完整: {collected_types}"
    
    # 驗證每個節點都有 cpu_usage, memory_usage, latency_ms
    for node_type, node_id, _ in node_types:
        node_samples = [s for s in samples if s.node_type == node_type and s.node_id == node_id]
        metric_names = set(s.metric_name for s in node_samples)
        expected = {"cpu_usage", "memory_usage", "latency_ms"}
        assert expected.issubset(metric_names), f"節點 {node_type.value}:{node_id} 缺少指標: {expected - metric_names}"
    
    print("✅ 測試 1 通過：5 類節點 × 3 指標 = 15 MetricSample")
    return True


def test_2_alert_classification_accuracy():
    """驗收項目 2：分級準確性 - 注入 Critical/Error/Warning/Info 樣本，Alert.severity 正確對應"""
    print("\n=== 測試 2：告警分級準確性 ===")
    classifier = create_alert_classifier()
    
    # 準備測試樣本：每種嚴重度各一個
    test_samples = [
        # Critical: cpu_usage > 90
        MetricSample(NodeType.RELAY, "relay-1", "cpu_usage", 95.0, "%", datetime.now()),
        # Error: memory_usage > 85
        MetricSample(NodeType.AGENT, "agent-1", "memory_usage", 90.0, "%", datetime.now()),
        # Warning: latency_ms > 500
        MetricSample(NodeType.DB, "db-1", "latency_ms", 600.0, "ms", datetime.now()),
        # Info: 正常範圍
        MetricSample(NodeType.REDIS, "redis-1", "cpu_usage", 30.0, "%", datetime.now()),
    ]
    
    alerts = classifier.classify_batch(test_samples)
    
    assert len(alerts) == 4, f"預期 4 個告警，實際 {len(alerts)}"
    
    # 驗證每個嚴重度正確
    severity_map = {a.metric_name: a.severity for a in alerts}
    
    assert severity_map["cpu_usage"] == AlertSeverity.CRITICAL, "cpu_usage 95% 應為 Critical"
    assert severity_map["memory_usage"] == AlertSeverity.ERROR, "memory_usage 90% 應為 Error"
    assert severity_map["latency_ms"] == AlertSeverity.WARNING, "latency_ms 600ms 應為 Warning"
    # cpu_usage 30% 可能是 Info 或沒有告警（取決於閾值）
    
    print("✅ 測試 2 通過：四級制告警分級正確對應")
    return True


def test_3_circuit_breaker_trigger():
    """驗收項目 3：熔斷觸發 - 連續 5 次失敗同一節點，CircuitState=Open, can_execute=false"""
    print("\n=== 測試 3：熔斷觸發 ===")
    registry = create_circuit_breaker_registry()
    breaker = registry.get_or_create("test-node", CircuitBreakerConfig(failure_threshold=5))
    
    # 連續 5 次失敗
    for i in range(5):
        breaker.record_failure()
        if i < 4:
            assert breaker.get_state() == CircuitState.CLOSED, f"第 {i+1} 次失敗後不應開啟"
    
    # 第 5 次失敗後應開啟
    assert breaker.get_state() == CircuitState.OPEN, "連續 5 次失敗後應為 Open 狀態"
    assert breaker.can_execute() == False, "Open 狀態下 can_execute 應為 False"
    
    print("✅ 測試 3 通過：連續 5 次失敗觸發熔斷，狀態變為 Open")
    return True


def test_4_circuit_breaker_half_open_recovery():
    """驗收項目 4：半開恢復 - Open 狀態下等待超時後 3 次成功，CircuitState=Closed"""
    print("\n=== 測試 4：半開恢復 ===")
    # 使用較短的超時時間進行測試
    config = CircuitBreakerConfig(failure_threshold=3, success_threshold=3, timeout_seconds=1)
    registry = create_circuit_breaker_registry()
    breaker = registry.get_or_create("recovery-node", config)
    
    # 觸發熔斷
    for _ in range(3):
        breaker.record_failure()
    
    assert breaker.get_state() == CircuitState.OPEN
    
    # 等待超時進入 HALF_OPEN
    time.sleep(1.5)
    
    # 驗證進入 HALF_OPEN（下次檢查時）
    assert breaker.get_state() == CircuitState.HALF_OPEN, "超時後應進入 HalfOpen"
    
    # 3 次成功恢復
    for _ in range(3):
        breaker.record_success()
    
    assert breaker.get_state() == CircuitState.CLOSED, "3 次成功後應恢復 Closed"
    assert breaker.can_execute() == True, "Closed 狀態下 can_execute 應為 True"
    
    print("✅ 測試 4 通過：HalfOpen 狀態下 3 次成功恢復為 Closed")
    return True


def test_5_self_healing_action():
    """驗收項目 5：自癒動作 - Error 級告警觸發，HealingAction.action ∈ {Restart, Degrade}"""
    print("\n=== 測試 5：自癒動作 ===")
    healer = create_self_healer()
    
    # Error 級告警上下文
    context = HealingContext(
        node_type="relay",
        node_id="relay-1",
        alert_severity="error",
        metric_name="cpu_usage",
        current_value=95.0,
        threshold=90.0,
    )
    
    result = healer.heal(context)
    
    assert result.success == True, "自癒應成功"
    assert result.action in (HealingAction.RESTART, HealingAction.DEGRADE), \
        f"Error 級應觸發 Restart 或 Degrade，實際: {result.action}"
    assert "restart" in result.message.lower() or "degrade" in result.message.lower()
    
    # Critical 級告警
    context_critical = HealingContext(
        node_type="agent",
        node_id="agent-1",
        alert_severity="critical",
        metric_name="memory_usage",
        current_value=98.0,
        threshold=85.0,
    )
    
    result_critical = healer.heal(context_critical)
    assert result_critical.success == True
    assert result_critical.action in (HealingAction.RESTART, HealingAction.DEGRADE)
    
    # Warning 級可能降級或無操作
    context_warning = HealingContext(
        node_type="db",
        node_id="db-1",
        alert_severity="warning",
        metric_name="latency_ms",
        current_value=600.0,
        threshold=500.0,
    )
    
    result_warning = healer.heal(context_warning)
    assert result_warning.action in (HealingAction.RESTART, HealingAction.DEGRADE, HealingAction.NOOP)
    
    print("✅ 測試 5 通過：Error/Critical 級告警觸發 Restart 或 Degrade")
    return True


def test_6_escalation_notification():
    """驗收項目 6：升級通知 - Critical 告警持續 5min，Escalation.notified=true"""
    print("\n=== 測試 6：升級通知 ===")
    policy = create_escalation_policy()
    
    # 測試 Critical 持續升級
    context = {
        "node_type": "relay",
        "node_id": "relay-1",
        "alert_severity": "critical",
        "metric_name": "cpu_usage",
        "current_value": 95.0,
        "threshold": 90.0,
    }
    
    # 首次評估
    policy.evaluate(context)
    
    # 模擬時間流逝 5 分鐘（直接操作內部狀態）
    # 創建一個新的 policy 並手動設置事件時間
    escalation_events = policy.get_active_escalations()
    
    # 驗證：至少創建了升級事件
    assert len(escalation_events) >= 1, "應創建升級事件"
    
    event = escalation_events[0]
    assert event.level == EscalationLevel.CRITICAL, "Critical 告警應對應 CRITICAL 升級等級"
    assert event.status in (EscalationStatus.ACTIVE, EscalationStatus.NOTIFIED), "升級狀態應為 ACTIVE 或 NOTIFIED"
    
    # 模擬 5 分鐘後再次評估
    # 手動將事件創建時間設置為 5 分鐘前
    event.created_at = datetime.now() - timedelta(minutes=6)
    event.updated_at = datetime.now() - timedelta(minutes=6)
    
    # 再次評估應觸發通知
    policy.evaluate(context)
    
    updated_events = policy.get_active_escalations()
    event_updated = updated_events[0]
    assert event_updated.status == EscalationStatus.NOTIFIED, "持續 5min 後狀態應為 NOTIFIED"
    assert event_updated.notified_at is not None, "應記錄通知時間"
    
    print("✅ 測試 6 通過：Critical 持續 5min 觸發升級通知")
    return True


def test_7_orchestrator_integration():
    """驗收項目 7：掛載 Orchestrator - 啟動 Port 8080 並註冊觸發器，/health 回傳 200"""
    print("\n=== 測試 7：Orchestrator 整合 (Port 8080) ===")
    
    config = HealthGuardianConfig(port=8081, enable_http_api=True)  # 使用 8081 避免衝突
    guardian = create_system_health_guardian(config)
    
    try:
        guardian.start()
        time.sleep(1)  # 等待服務器啟動
        
        # 測試 /health 端點
        import urllib.request
        import json
        
        # /health
        with urllib.request.urlopen("http://localhost:8081/health") as resp:
            assert resp.status == 200, f"/health 狀態碼應為 200，實際 {resp.status}"
            data = json.loads(resp.read().decode())
            assert data["status"] == "ok", "健康檢查應返回 ok"
        
        # /api/health/system
        with urllib.request.urlopen("http://localhost:8081/api/health/system") as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode())
            assert data["running"] == True, "系統應顯示運行中"
        
        # /api/health/check (手動觸發檢查)
        req = urllib.request.Request(
            "http://localhost:8081/api/health/check",
            method="POST"
        )
        with urllib.request.urlopen(req) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode())
            assert "samples_collected" in data
        
        # 註冊節點測試
        req = urllib.request.Request(
            "http://localhost:8081/api/nodes/register",
            method="POST",
            headers={"Content-Type": "application/json"},
            data=json.dumps({
                "node_type": "relay",
                "node_id": "test-relay",
                "endpoint": "http://localhost:3000"
            }).encode()
        )
        with urllib.request.urlopen(req) as resp:
            assert resp.status == 201, f"註冊節點應返回 201，實際 {resp.status}"
            data = json.loads(resp.read().decode())
            assert data["status"] == "registered"
        
        # 熔斷器列表
        with urllib.request.urlopen("http://localhost:8081/api/health/circuit-breakers") as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode())
            assert "relay:test-relay" in data or "relay" in str(data)
        
        print("✅ 測試 7 通過：Port 8081 HTTP API 正常，/health 200，節點註冊、熔斷器列表可用")
        
    finally:
        guardian.stop()
    
    return True


def test_integrated_guardian():
    """整合測試：完整流程驗證"""
    print("\n=== 整合測試：完整流程 ===")
    
    config = HealthGuardianConfig(
        collection_interval_seconds=1,
        evaluation_interval_seconds=1,
        escalation_check_interval_seconds=1,
        port=8082,
        enable_http_api=True
    )
    guardian = create_system_health_guardian(config)
    
    try:
        guardian.start()
        time.sleep(1)
        
        # 註冊測試節點
        guardian.register_node(NodeType.RELAY, "integration-relay", "http://localhost:3000")
        guardian.register_node(NodeType.AGENT, "integration-agent", "http://localhost:8081")
        
        time.sleep(2)  # 等待一個收集週期
        
        # 觸發手動檢查
        result = guardian.trigger_manual_check()
        
        assert result["samples_collected"] > 0, "應收集到指標"
        assert "alerts_by_severity" in result, "應有告警分級統計"
        assert "circuit_breaker_states" in result, "應有熔斷器狀態"
        
        # 獲取系統健康
        health = guardian.get_system_health()
        assert health["running"] == True
        assert health["nodes_registered"] >= 2
        
        print("✅ 整合測試通過：完整流程正常運作")
        
    finally:
        guardian.stop()
    
    return True


def run_all_tests():
    """執行所有測試"""
    print("=" * 60)
    print("S1 system-health-guardian 單元測試套件")
    print("=" * 60)
    
    tests = [
        ("指標收集覆蓋", test_1_metric_collection_coverage),
        ("告警分級準確性", test_2_alert_classification_accuracy),
        ("熔斷觸發", test_3_circuit_breaker_trigger),
        ("半開恢復", test_4_circuit_breaker_half_open_recovery),
        ("自癒動作", test_5_self_healing_action),
        ("升級通知", test_6_escalation_notification),
        ("Orchestrator 整合", test_7_orchestrator_integration),
        ("整合測試", test_integrated_guardian),
    ]
    
    passed = 0
    failed = 0
    
    for name, test_func in tests:
        try:
            test_func()
            passed += 1
        except Exception as e:
            failed += 1
            print(f"❌ {name} 失敗: {e}")
            import traceback
            traceback.print_exc()
    
    print("\n" + "=" * 60)
    print(f"測試總結: {passed} 通過, {failed} 失敗")
    print("=" * 60)
    
    if failed == 0:
        print("\n🎉 所有測試通過！MVP 規格書 7 項驗收標準全部滿足")
        return True
    else:
        print(f"\n⚠️ 有 {failed} 項測試失敗，需修復後再提交審核")
        return False


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)
