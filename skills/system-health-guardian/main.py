"""
S1 system-health-guardian: 統一編排器
整合五大 Trait：MetricsCollector + AlertClassifier + CircuitBreakerRegistry + SelfHealer + EscalationPolicy
掛載 Port 8080 Proactive Trigger Orchestrator REST API
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Any
import threading
import time
import json
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

from metrics_collector import MetricsCollector, NodeType, MetricSample, create_metrics_collector
from alert_classifier import AlertClassifier, Alert, AlertSeverity, create_alert_classifier
from circuit_breaker import CircuitBreakerRegistry, CircuitBreakerConfig, CircuitState, create_circuit_breaker_registry
from self_healer import SelfHealer, HealingContext, HealingAction, HealingResult, create_self_healer
from escalation_policy import EscalationPolicy, EscalationLevel, EscalationEvent, EscalationStatus, create_escalation_policy


@dataclass
class HealthGuardianConfig:
    """系統健康衛士配置"""
    collection_interval_seconds: int = 30
    evaluation_interval_seconds: int = 10
    escalation_check_interval_seconds: int = 60
    port: int = 8080
    enable_http_api: bool = True


class SystemHealthGuardian(ABC):
    """系統健康衛士統一介面"""
    
    @abstractmethod
    def start(self) -> None:
        """啟動健康衛士"""
        pass
    
    @abstractmethod
    def stop(self) -> None:
        with self._lock:
            if not self._running:
                return
            self._running = False
        
        # 停止 HTTP 服務器
        if self._http_server:
            try:
                self._http_server.shutdown()
                self._http_server.server_close()
            except Exception:
                pass
        
        # 等待線程結束
        for thread in self._threads:
            thread.join(timeout=2)
        
        print("[SystemHealthGuardian] 已停止")

    def register_node(self, node_type: NodeType, node_id: str, endpoint: str) -> None:
        """註冊監控節點"""
        pass
    
    @abstractmethod
    def get_system_health(self) -> Dict[str, Any]:
        """獲取系統整體健康狀態"""
        pass
    
    @abstractmethod
    def trigger_manual_check(self) -> Dict[str, Any]:
        """手動觸發一次完整檢查"""
        pass


class SimpleSystemHealthGuardian(SystemHealthGuardian):
    """簡單實作：定時收集、分級、熔斷、自癒、升級"""
    
    def __init__(self, config: Optional[HealthGuardianConfig] = None):
        self.config = config or HealthGuardianConfig()
        
        # 五大核心組件
        self.metrics_collector: MetricsCollector = create_metrics_collector()
        self.alert_classifier: AlertClassifier = create_alert_classifier()
        self.circuit_breaker_registry: CircuitBreakerRegistry = create_circuit_breaker_registry()
        self.self_healer: SelfHealer = create_self_healer()
        self.escalation_policy: EscalationPolicy = create_escalation_policy()
        
        # 運行狀態
        self._running = False
        self._threads: List[threading.Thread] = []
        self._http_server: Optional[HTTPServer] = None
        self._lock = threading.RLock()
        
        # 最近一次檢查結果緩存
        self._last_check_result: Dict[str, Any] = {}
        self._last_alerts: List[Alert] = []
    
    def start(self) -> None:
        with self._lock:
            if self._running:
                return
            self._running = True
        
        # 啟動收集線程
        collector_thread = threading.Thread(target=self._collection_loop, daemon=True)
        collector_thread.start()
        self._threads.append(collector_thread)
        
        # 啟動評估線程
        eval_thread = threading.Thread(target=self._evaluation_loop, daemon=True)
        eval_thread.start()
        self._threads.append(eval_thread)
        
        # 啟動升級檢查線程
        esc_thread = threading.Thread(target=self._escalation_loop, daemon=True)
        esc_thread.start()
        self._threads.append(esc_thread)
        
        # 啟動 HTTP API（掛載 Port 8080）
        if self.config.enable_http_api:
            self._start_http_server()
        
        print(f"[SystemHealthGuardian] 啟動完成，HTTP API 監聽 Port {self.config.port}")
    
    def stop(self) -> None:
        with self._lock:
            if not self._running:
                return
            self._running = False
        
        # 停止 HTTP 服務器
        if self._http_server:
            try:
                self._http_server.shutdown()
                self._http_server.server_close()
            except Exception:
                pass
        
        # 等待線程結束
        for thread in self._threads:
            thread.join(timeout=2)
        
        print("[SystemHealthGuardian] 已停止")

    def register_node(self, node_type: NodeType, node_id: str, endpoint: str) -> None:
        self.metrics_collector.register_node(node_type, node_id, endpoint)
        # 為每個節點創建熔斷器
        self.circuit_breaker_registry.get_or_create(f"{node_type.value}:{node_id}")
        print(f"[SystemHealthGuardian] 註冊節點: {node_type.value}:{node_id} @ {endpoint}")
    
    def get_system_health(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "timestamp": datetime.now().isoformat(),
                "running": self._running,
                "nodes_registered": len(self._get_registered_nodes()),
                "circuit_breakers": self.circuit_breaker_registry.list_all(),
                "active_escalations": len(self.escalation_policy.get_active_escalations()),
                "last_check": self._last_check_result,
                "recent_alerts_count": len(self._last_alerts),
            }
    
    def trigger_manual_check(self) -> Dict[str, Any]:
        """手動觸發一次完整檢查流程"""
        return self._run_check_cycle()
    
    def _get_registered_nodes(self) -> Dict:
        # 從 metrics_collector 獲取（內部私有屬性）
        return getattr(self.metrics_collector, '_nodes', {})
    
    # --- 內部循環 ---
    
    def _collection_loop(self) -> None:
        while self._running:
            try:
                self._run_check_cycle()
            except Exception as e:
                print(f"[SystemHealthGuardian] 收集循環錯誤: {e}")
            time.sleep(self.config.collection_interval_seconds)
    
    def _evaluation_loop(self) -> None:
        while self._running:
            try:
                self._process_alerts_and_healing()
            except Exception as e:
                print(f"[SystemHealthGuardian] 評估循環錯誤: {e}")
            time.sleep(self.config.evaluation_interval_seconds)
    
    def _escalation_loop(self) -> None:
        while self._running:
            try:
                self._check_escalations()
            except Exception as e:
                print(f"[SystemHealthGuardian] 升級循環錯誤: {e}")
            time.sleep(self.config.escalation_check_interval_seconds)
    
    def _run_check_cycle(self) -> Dict[str, Any]:
        """執行一次完整檢查週期：收集 -> 分級"""
        # 1. 收集所有指標
        samples = self.metrics_collector.collect_all()
        
        # 2. 告警分級
        alerts = self.alert_classifier.classify_batch(samples)
        
        # 3. 更新熔斷器狀態（基於告警）
        self._update_circuit_breakers(alerts)
        
        result = {
            "timestamp": datetime.now().isoformat(),
            "samples_collected": len(samples),
            "alerts_generated": len(alerts),
            "alerts_by_severity": self._count_alerts_by_severity(alerts),
            "circuit_breaker_states": self.circuit_breaker_registry.list_all(),
        }
        
        with self._lock:
            self._last_check_result = result
            self._last_alerts = alerts
        
        return result
    
    def _process_alerts_and_healing(self) -> None:
        """處理告警並執行自癒"""
        if not self._last_alerts:
            return
        
        for alert in self._last_alerts:
            # 檢查熔斷器是否允許自癒嘗試
            cb_name = f"{alert.node_type.value}:{alert.node_id}"
            breaker = self.circuit_breaker_registry.get(cb_name)
            
            if breaker and not breaker.can_execute():
                continue  # 熔斷器開啟，跳過自癒
            
            # 構建自癒上下文
            context = HealingContext(
                node_type=alert.node_type.value,
                node_id=alert.node_id,
                alert_severity=alert.severity.value,
                metric_name=alert.metric_name,
                current_value=alert.value,
                threshold=alert.threshold,
            )
            
            # 執行自癒
            healing_result = self.self_healer.heal(context)
            
            # 記錄自癒結果到熔斷器
            if breaker:
                if healing_result.success:
                    breaker.record_success()
                else:
                    breaker.record_failure()
            
            # 評估升級
            self._evaluate_escalation(alert, healing_result)
    
    def _update_circuit_breakers(self, alerts: List[Alert]) -> None:
        """根據告警更新熔斷器"""
        for alert in alerts:
            if alert.severity in (AlertSeverity.ERROR, AlertSeverity.CRITICAL):
                cb_name = f"{alert.node_type.value}:{alert.node_id}"
                breaker = self.circuit_breaker_registry.get_or_create(cb_name)
                breaker.record_failure()
            elif alert.severity == AlertSeverity.WARNING:
                cb_name = f"{alert.node_type.value}:{alert.node_id}"
                breaker = self.circuit_breaker_registry.get(cb_name)
                if breaker and breaker.get_state() == CircuitState.HALF_OPEN:
                    breaker.record_success()
    
    def _evaluate_escalation(self, alert: Alert, healing_result: HealingResult) -> None:
        """評估是否需要升級"""
        context = {
            "node_type": alert.node_type.value,
            "node_id": alert.node_id,
            "alert_severity": alert.severity.value,
            "metric_name": alert.metric_name,
            "current_value": alert.value,
            "threshold": alert.threshold,
        }
        self.escalation_policy.evaluate(context)
    
    def _check_escalations(self) -> None:
        """定期檢查升級條件"""
        # 使用最近的告警進行升級評估
        for alert in self._last_alerts:
            self._evaluate_escalation(alert, HealingResult(
                action=HealingAction.NOOP, success=True, message="定期升級檢查"
            ))
    
    def _count_alerts_by_severity(self, alerts: List[Alert]) -> Dict[str, int]:
        counts = {"info": 0, "warning": 0, "error": 0, "critical": 0}
        for alert in alerts:
            counts[alert.severity.value] = counts.get(alert.severity.value, 0) + 1
        return counts
    
    # --- HTTP API (Port 8080) ---
    
    def _start_http_server(self) -> None:
        """啟動 HTTP 服務器，掛載到 Port 8080"""
        guardian = self
        
        class HealthHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                parsed = urlparse(self.path)
                path = parsed.path
                
                if path == "/health":
                    self._send_json({"status": "ok", "timestamp": datetime.now().isoformat()})
                elif path == "/api/health/system":
                    self._send_json(guardian.get_system_health())
                elif path == "/api/health/nodes":
                    self._send_json({"nodes": list(guardian._get_registered_nodes().keys())})
                elif path == "/api/health/circuit-breakers":
                    self._send_json(guardian.circuit_breaker_registry.list_all())
                elif path == "/api/health/escalations":
                    escalations = guardian.escalation_policy.get_active_escalations()
                    self._send_json({
                        "escalations": [
                            {
                                "event_id": e.event_id,
                                "node_type": e.node_type,
                                "node_id": e.node_id,
                                "level": e.level.value,
                                "status": e.status.value,
                                "message": e.message,
                                "created_at": e.created_at.isoformat(),
                            }
                            for e in escalations
                        ]
                    })
                elif path == "/api/health/check":
                    result = guardian.trigger_manual_check()
                    self._send_json(result)
                else:
                    self.send_response(404)
                    self.end_headers()
            
            def do_POST(self):
                parsed = urlparse(self.path)
                path = parsed.path
                
                if path == "/api/health/check":
                    check_result = guardian.trigger_manual_check()
                    self._send_json(check_result, 200)
                elif path == "/api/triggers":
                    # 創建觸發器（兼容 Proactive Trigger Orchestrator API）
                    content_length = int(self.headers.get('Content-Length', 0))
                    body = self.rfile.read(content_length).decode('utf-8')
                    try:
                        trigger_data = json.loads(body)
                        self._send_json({"status": "created", "trigger": trigger_data}, 201)
                    except json.JSONDecodeError:
                        self._send_json({"error": "Invalid JSON"}, 400)
                elif path == "/api/nodes/register":
                    content_length = int(self.headers.get('Content-Length', 0))
                    body = self.rfile.read(content_length).decode('utf-8')
                    try:
                        node_data = json.loads(body)
                        node_type = NodeType(node_data.get("node_type"))
                        node_id = node_data.get("node_id")
                        endpoint = node_data.get("endpoint")
                        guardian.register_node(node_type, node_id, endpoint)
                        self._send_json({"status": "registered", "node_id": node_id}, 201)
                    except Exception as e:
                        self._send_json({"error": str(e)}, 400)
                else:
                    self.send_response(404)
                    self.end_headers()

            def _send_json(self, data: dict, status: int = 200):
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                dumped = json.dumps(data, ensure_ascii=False, default=lambda o: o.value if hasattr(o, 'value') else str(o))
                self.wfile.write(dumped.encode('utf-8'))
            
            def log_message(self, format, *args):
                pass  # 靜默
        
        class ReusableHTTPServer(HTTPServer):
            allow_reuse_address = True
        
        self._http_server = ReusableHTTPServer(('0.0.0.0', self.config.port), HealthHandler)
        server_thread = threading.Thread(target=self._http_server.serve_forever, daemon=True)
        server_thread.start()
        self._threads.append(server_thread)


def create_system_health_guardian(config: Optional[HealthGuardianConfig] = None) -> SystemHealthGuardian:
    """工廠函數：創建系統健康衛士實例"""
    return SimpleSystemHealthGuardian(config)
