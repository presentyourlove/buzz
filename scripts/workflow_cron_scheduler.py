#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Workflow Cron Scheduler 執行期追趕守護器 (scripts/workflow_cron_scheduler.py)

對齊 `PLANS/buzz-kind-40099-scheduler.md` 與 `crates/buzz-agent/src/triggers/workflow_scheduler.rs`：
1. 採用安全事件 Kind `40098`（避開 `kind.rs` 已定義的 `KIND_SYSTEM_MESSAGE = 40099`）。
2. 維護執行期排程持久化狀態檔，在 GCP 服務重啟 30 秒內偵測並追趕漏跑排程。
3. 提供狀態摘要給 `/healthz` 探針顯示。
"""

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

KIND_WORKFLOW_CRON_TRIGGER = 40098
DEFAULT_CATCHUP_WINDOW_SECS = 30
DEFAULT_INTERVAL_SECS = 3600


class RuntimeWorkflowScheduler:
    """輕量持久化 Workflow 排程狀態機與漏跑追趕器"""

    def __init__(self, state_path: Path, started_at: Optional[float] = None):
        self.state_path = Path(state_path)
        self.started_at = started_at if started_at is not None else time.time()
        self.jobs: dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        if not self.state_path.is_file():
            return
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("jobs"), dict):
                self.jobs = data["jobs"]
        except Exception:
            self.jobs = {}

    def save(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "event_kind": KIND_WORKFLOW_CRON_TRIGGER,
            "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "jobs": self.jobs,
        }
        self.state_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def register_job(
        self,
        job_id: str,
        cron_expr: str,
        channel_filter: str,
        interval_secs: int = DEFAULT_INTERVAL_SECS,
        now_ts: Optional[float] = None,
    ) -> dict:
        now = float(now_ts if now_ts is not None else time.time())
        interval = max(1, int(interval_secs))
        if job_id not in self.jobs:
            self.jobs[job_id] = {
                "job_id": job_id,
                "cron_expr": cron_expr,
                "channel_filter": channel_filter,
                "interval_secs": interval,
                "last_run_ts": now,
                "next_run_ts": now + interval,
                "catchup_count": 0,
            }
            self.save()
        return self.jobs[job_id]

    def evaluate_due(self, now_ts: Optional[float] = None, is_catchup: bool = False) -> list[dict]:
        """評估所有已到期（或重啟漏跑）的排程，並推進至下一週期"""
        now = float(now_ts if now_ts is not None else time.time())
        due: list[dict] = []
        changed = False

        for job_id, job in sorted(self.jobs.items()):
            next_ts = float(job.get("next_run_ts", 0))
            interval = max(1, int(job.get("interval_secs", DEFAULT_INTERVAL_SECS)))
            if next_ts <= now:
                missed = bool(is_catchup and next_ts < now)
                steps = int((now - next_ts) // interval) + 1
                new_next = next_ts + steps * interval
                job["last_run_ts"] = now
                job["next_run_ts"] = new_next
                if missed:
                    job["catchup_count"] = int(job.get("catchup_count", 0)) + 1
                changed = True
                due.append({
                    "job_id": job_id,
                    "cron_expr": job.get("cron_expr", ""),
                    "channel_filter": job.get("channel_filter", ""),
                    "scheduled_ts": next_ts,
                    "next_run_ts": new_next,
                    "missed_catchup": missed,
                    "event_kind": KIND_WORKFLOW_CRON_TRIGGER,
                })

        if changed:
            self.save()
        return due

    def get_summary(self, now_ts: Optional[float] = None) -> dict:
        now = float(now_ts if now_ts is not None else time.time())
        return {
            "event_kind": KIND_WORKFLOW_CRON_TRIGGER,
            "registered_jobs": len(self.jobs),
            "startup_elapsed_secs": round(max(0.0, now - self.started_at), 1),
            "total_catchups": sum(int(j.get("catchup_count", 0)) for j in self.jobs.values()),
        }
