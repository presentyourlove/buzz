#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
buzz-telemetry-collector 全鏈路遙測收集器
收集與聚合 Trace ID、Prometheus 指標與結構化 JSON 日誌
"""

import os
import sys
import time
import json
import logging
from typing import Dict, Any

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("buzz-telemetry")

class TelemetryCollector:
    def __init__(self):
        self.metrics: Dict[str, Any] = {
            "buzz_events_processed_total": 0,
            "buzz_events_dedup_hits_total": 0,
            "buzz_active_agents_gauge": 9,
            "buzz_trace_spans_total": 0,
            "buzz_avg_latency_ms": 120.5
        }
        self.active_traces: Dict[str, Dict[str, Any]] = {}

    def record_trace(self, trace_id: str, span_name: str, duration_ms: float, agent: str):
        self.metrics["buzz_trace_spans_total"] += 1
        if trace_id not in self.active_traces:
            self.active_traces[trace_id] = {
                "trace_id": trace_id,
                "spans": [],
                "created_at": time.time()
            }
        self.active_traces[trace_id]["spans"].append({
            "span_name": span_name,
            "duration_ms": duration_ms,
            "agent": agent,
            "timestamp": time.time()
        })
        # 只保留最近 100 筆 trace
        if len(self.active_traces) > 100:
            oldest_k = next(iter(self.active_traces))
            del self.active_traces[oldest_k]

    def record_event_processed(self, is_duplicate: bool = False):
        self.metrics["buzz_events_processed_total"] += 1
        if is_duplicate:
            self.metrics["buzz_events_dedup_hits_total"] += 1

    def export_prometheus(self) -> str:
        lines = []
        for k, v in self.metrics.items():
            metric_type = "gauge" if "gauge" in k or "avg" in k else "counter"
            lines.append(f"# TYPE {k} {metric_type}")
            lines.append(f"{k} {v}")
        return "\n".join(lines) + "\n"

def test_telemetry():
    col = TelemetryCollector()
    col.record_trace("00-test-trace-id-1234567890123456", "fizz_dispatch", 45.2, "Fizz")
    col.record_event_processed(is_duplicate=False)
    col.record_event_processed(is_duplicate=True)
    prom = col.export_prometheus()
    assert "buzz_events_dedup_hits_total 1" in prom
    assert "buzz_trace_spans_total 1" in prom
    print("TelemetryCollector Python Tests Passed!")

if __name__ == "__main__":
    test_telemetry()
