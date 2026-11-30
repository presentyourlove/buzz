//! OpenTelemetry 遙測三柱核心模組 (Telemetry: Traces, Metrics, Logs)
//! 提供 W3C TraceContext 標準透傳、Prometheus 效能指標與結構化 Log 標註
#![allow(missing_docs)]

use std::collections::HashMap;
use std::time::Instant;

/// W3C TraceContext 規範封裝 (e.g. 00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01)
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct TraceContext {
    pub version: String,
    pub trace_id: String,
    pub parent_id: String,
    pub trace_flags: String,
}

impl TraceContext {
    /// 建立新的頂層 TraceContext (生成 32-hex Trace ID 與 16-hex Parent ID)
    pub fn new_root() -> Self {
        let u1 = uuid::Uuid::new_v4().as_simple().to_string();
        let u2 = uuid::Uuid::new_v4().as_simple().to_string();
        Self {
            version: "00".to_string(),
            trace_id: u1,
            parent_id: u2[..16].to_string(),
            trace_flags: "01".to_string(),
        }
    }

    /// 從 HTTP Header 或 Nostr Tag 解析 traceparent 字串
    pub fn parse_traceparent(raw: &str) -> Option<Self> {
        let parts: Vec<&str> = raw.trim().split('-').collect();
        if parts.len() != 4 {
            return None;
        }

        if parts[1].len() != 32 || parts[2].len() != 16 {
            return None;
        }

        Some(Self {
            version: parts[0].to_string(),
            trace_id: parts[1].to_string(),
            parent_id: parts[2].to_string(),
            trace_flags: parts[3].to_string(),
        })
    }

    /// 輸出為標準 W3C `traceparent` 字串
    pub fn to_traceparent(&self) -> String {
        format!("{}-{}-{}-{}", self.version, self.trace_id, self.parent_id, self.trace_flags)
    }

    /// 衍生子 Span TraceContext (維持相同 trace_id，生成全新 parent_id)
    pub fn spawn_child(&self) -> Self {
        let u = uuid::Uuid::new_v4().as_simple().to_string();
        Self {
            version: self.version.clone(),
            trace_id: self.trace_id.clone(),
            parent_id: u[..16].to_string(),
            trace_flags: self.trace_flags.clone(),
        }
    }
}

/// 簡單高效的指標收集器 (Prometheus In-Memory Collector)
#[derive(Debug, Default, Clone)]
pub struct MetricsRegistry {
    counters: HashMap<String, u64>,
    gauges: HashMap<String, f64>,
}

impl MetricsRegistry {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn inc_counter(&mut self, name: &str, delta: u64) {
        let val = self.counters.entry(name.to_string()).or_insert(0);
        *val += delta;
    }

    pub fn set_gauge(&mut self, name: &str, value: f64) {
        self.gauges.insert(name.to_string(), value);
    }

    pub fn get_counter(&self, name: &str) -> u64 {
        self.counters.get(name).copied().unwrap_or(0)
    }

    pub fn get_gauge(&self, name: &str) -> f64 {
        self.gauges.get(name).copied().unwrap_or(0.0)
    }

    /// 匯出為標準 Prometheus 文字格式
    pub fn export_prometheus_text(&self) -> String {
        let mut out = String::new();
        for (k, v) in &self.counters {
            out.push_str(&format!("# TYPE {k} counter\n{k} {v}\n"));
        }
        for (k, v) in &self.gauges {
            out.push_str(&format!("# TYPE {k} gauge\n{k} {v}\n"));
        }
        out
    }
}

/// 輕量 Span 耗時計時器
#[allow(dead_code)]
pub struct ScopedTimer {
    start: Instant,
    name: String,
}

impl ScopedTimer {
    pub fn start(name: &str) -> Self {
        Self {
            start: Instant::now(),
            name: name.to_string(),
        }
    }

    pub fn elapsed_ms(&self) -> u128 {
        self.start.elapsed().as_millis()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_traceparent_roundtrip() {
        let root = TraceContext::new_root();
        let serialized = root.to_traceparent();
        let parsed = TraceContext::parse_traceparent(&serialized).expect("parse traceparent");

        assert_eq!(root, parsed);

        let child = root.spawn_child();
        assert_eq!(child.trace_id, root.trace_id);
        assert_ne!(child.parent_id, root.parent_id);
    }

    #[test]
    fn test_metrics_registry_prometheus_export() {
        let mut reg = MetricsRegistry::new();
        reg.inc_counter("buzz_events_total", 5);
        reg.set_gauge("buzz_active_agents", 9.0);

        let exported = reg.export_prometheus_text();
        assert!(exported.contains("buzz_events_total 5"));
        assert!(exported.contains("buzz_active_agents 9"));
    }
}
