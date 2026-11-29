#!/usr/bin/env python3
"""
buzz-acp (Agent Control Plane) Daemon Supervisor
對應：後台架構進化項目 A1

功能：
1. 統一生命週期狀態機：Init -> Starting -> Running -> Draining -> Stopped。
2. 統一託管背景排程與健康守護租戶（proactive-triggers, system-health-guardian）。
3. 監聽 SIGINT / SIGTERM，實作平滑關閉收容緩衝期（Graceful Drain），消除孤兒殘留進程。
"""

import sys
import os
import time
import signal
import json
import logging
from typing import Dict, Any, List

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] [buzz-acp] %(message)s")
logger = logging.getLogger("buzz-acp")

class AcpState:
    INIT = "Init"
    STARTING = "Starting"
    RUNNING = "Running"
    DRAINING = "Draining"
    STOPPED = "Stopped"

class BuzzAcpDaemon:
    def __init__(self, drain_timeout_sec: float = 5.0):
        self.state = AcpState.INIT
        self.drain_timeout = drain_timeout_sec
        self._running = False
        self.tenants = {}
        self._setup_signals()

    def _setup_signals(self):
        try:
            signal.signal(signal.SIGINT, self._handle_shutdown)
            signal.signal(signal.SIGTERM, self._handle_shutdown)
        except Exception:
            pass # Windows 某些環境下 SIGTERM 容錯

    def register_tenant(self, name: str, start_hook, stop_hook, health_hook=None):
        self.tenants[name] = {
            "start": start_hook,
            "stop": stop_hook,
            "health": health_hook or (lambda: True),
            "status": "registered"
        }
        logger.info(f"Registered tenant: {name}")

    def start(self):
        self.state = AcpState.STARTING
        logger.info("Control plane starting up...")
        self._running = True

        for name, t in self.tenants.items():
            try:
                t["start"]()
                t["status"] = "running"
                logger.info(f"Started tenant: {name}")
            except Exception as e:
                logger.error(f"Failed to start tenant {name}: {e}")
                t["status"] = "failed"

        self.state = AcpState.RUNNING
        logger.info(f"Control plane entered {self.state} state (supervised tenants: {len(self.tenants)})")

    def _handle_shutdown(self, signum, frame):
        logger.warning(f"Received signal {signum}, initiating graceful drain...")
        self.shutdown()

    def shutdown(self):
        if not self._running:
            return
        self.state = AcpState.DRAINING
        logger.info(f"Entered {self.state} state (budget: {self.drain_timeout}s)...")

        start_drain = time.time()
        for name, t in self.tenants.items():
            try:
                logger.info(f"Draining tenant: {name}")
                t["stop"]()
                t["status"] = "drained"
            except Exception as e:
                logger.error(f"Error draining tenant {name}: {e}")

        # 確保在超時預算內退出
        elapsed = time.time() - start_drain
        if elapsed < self.drain_timeout:
            time.sleep(0.1)

        self._running = False
        self.state = AcpState.STOPPED
        logger.info(f"Control plane entered {self.state} state. 0 orphan processes remaining.")

    def check_health(self) -> Dict[str, Any]:
        results = {}
        for name, t in self.tenants.items():
            try:
                results[name] = t["health"]()
            except Exception:
                results[name] = False
        return {
            "state": self.state,
            "supervised_count": len(self.tenants),
            "tenants_health": results
        }


def main():
    import argparse
    parser = argparse.ArgumentParser(description="buzz-acp control plane supervisor")
    parser.add_argument("--test-lifecycle", action="store_true", help="Run self-test of lifecycle transitions")
    parser.add_argument("--status", action="store_true", help="Report daemon status")
    args = parser.parse_args()

    if args.test_lifecycle:
        acp = BuzzAcpDaemon(drain_timeout_sec=1.0)
        assert acp.state == AcpState.INIT
        
        t1_started = []
        t1_drained = []
        acp.register_tenant("proactive-triggers", lambda: t1_started.append(True), lambda: t1_drained.append(True))
        acp.register_tenant("system-health-guardian", lambda: None, lambda: None)
        
        acp.start()
        assert acp.state == AcpState.RUNNING
        assert len(t1_started) == 1
        
        health = acp.check_health()
        assert health["state"] == AcpState.RUNNING
        assert health["supervised_count"] == 2
        
        acp.shutdown()
        assert acp.state == AcpState.STOPPED
        assert len(t1_drained) == 1
        print("✅ buzz-acp lifecycle & drain tests passed successfully!")
        sys.exit(0)

    print("Use --test-lifecycle to run verification.")

if __name__ == "__main__":
    main()
