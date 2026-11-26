#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
後台架構升級 (A1 / A2 / A3) 單元測試套件

涵蓋：
- A1：gcp_buzz_fleet_supervisor 結構化 JSON Lines 日誌、/healthz 200 (healthy) 與 503 (degraded) 判定與 HTTP 端點實測
- A2：git_dual_track_guard 驗證 Conventional Commits、衝突標記攔截、私鑰憑證攔截與 Windows 路徑警告
- A3：skills_lock 產生、驗證通過、內容篡改偵測與跨平台雜湊一致性
"""

import json
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = REPO_ROOT / "scripts"
GCP_DEPLOY_DIR = REPO_ROOT / "deploy" / "gcp-e2-micro"

for p in (str(SCRIPTS_DIR), str(GCP_DEPLOY_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import gcp_buzz_fleet_supervisor as supervisor  # noqa: E402
import git_dual_track_guard as git_guard  # noqa: E402
import skills_lock  # noqa: E402
import context_injector  # noqa: E402
import workflow_cron_scheduler as wf_sched  # noqa: E402
import gcp_agent_log_bridge as log_bridge  # noqa: E402


class _FakeProc:
    def __init__(self, pid: int, returncode=None):
        self.pid = pid
        self._rc = returncode

    def poll(self):
        return self._rc


def test_a1_structured_log_json_lines(capsys):
    line = supervisor.log("測試訊息", level="WARN", component="healthz", agent="agent-fizz", pid=1234)
    captured = capsys.readouterr().out.strip()
    parsed = json.loads(captured)
    assert parsed == json.loads(line)
    assert parsed["level"] == "WARN"
    assert parsed["component"] == "healthz"
    assert parsed["agent"] == "agent-fizz"
    assert parsed["pid"] == 1234
    assert parsed["msg"] == "測試訊息"
    assert parsed["ts"].endswith("Z")


def test_a1_healthz_payload_and_http_probe():
    healthy_procs = {
        "unified-daemons": {"proc": _FakeProc(101, None), "restarts": 0, "last_start": 100.0},
        "agent-fizz": {"proc": _FakeProc(102, None), "restarts": 1, "last_start": 100.0},
    }
    code_ok, body_ok = supervisor.build_health_payload(
        procs_map=healthy_procs,
        lock_status={"status": "ok", "valid": True, "total_skills": 10},
    )
    assert code_ok == 200
    assert body_ok["status"] == "healthy"
    assert body_ok["alive_count"] == 2
    assert body_ok["skills_lock"]["valid"] is True

    degraded_procs = {
        "unified-daemons": {"proc": _FakeProc(101, None), "restarts": 0, "last_start": 100.0},
        "agent-pollen": {"proc": _FakeProc(103, 137), "restarts": 2, "last_start": 100.0},
    }
    code_bad, body_bad = supervisor.build_health_payload(procs_map=degraded_procs)
    assert code_bad == 503
    assert body_bad["status"] == "degraded"
    assert body_bad["processes"]["agent-pollen"]["alive"] is False

    # 實測 loopback HTTP Server (port=0 自動分配空閒埠)
    old_procs = supervisor._running_procs
    supervisor._running_procs = healthy_procs
    server = supervisor.start_healthz_server(host="127.0.0.1", port=0)
    assert server is not None
    try:
        port = server.server_address[1]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=3) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert data["status"] == "healthy"
            assert data["alive_count"] == 2
    finally:
        supervisor._running_procs = old_procs
        server.shutdown()
        server.server_close()


def test_a2_git_dual_track_guard():
    assert git_guard.validate_commit_message("chore(gcp-sync): 自動同步 [2026-11-26 15:00]")[0] is True
    assert git_guard.validate_commit_message("bad commit message")[0] is False

    clean_diff = "\n".join([
        "+++ b/scripts/helper.py",
        "+def hello():",
        "+    return 'ok'",
    ])
    assert git_guard.scan_diff_for_violations(clean_diff)["ok"] is True

    conflict_diff = "\n".join([
        "+++ b/skills/demo/main.py",
        "+<<<<<<< HEAD",
        "+x = 1",
    ])
    res_conflict = git_guard.scan_diff_for_violations(conflict_diff)
    assert res_conflict["ok"] is False
    assert res_conflict["blocking"][0]["type"] == "conflict_marker"

    fake_nsec = "nsec1" + "a" * 58
    secret_diff = "\n".join([
        "+++ b/PLANS/notes.md",
        f"+KEY={fake_nsec}",
    ])
    res_secret = git_guard.scan_diff_for_violations(secret_diff)
    assert res_secret["ok"] is False
    assert res_secret["blocking"][0]["type"] == "secret_leak"

    win_path_diff = "\n".join([
        "+++ b/skills/demo/runner.py",
        "+CFG = 'C:\\\\Users\\\\user\\\\.buzz'",
    ])
    res_win = git_guard.scan_diff_for_violations(win_path_diff)
    assert res_win["ok"] is True
    assert len(res_win["warnings"]) == 1
    assert res_win["warnings"][0]["type"] == "windows_path"


def test_a3_skills_lock_generate_verify_and_drift():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        skill_dir = root / "skills" / "demo-skill"
        skill_dir.mkdir(parents=True)
        (skill_dir / "manifest.json").write_text(json.dumps({"version": "1.2.3"}), encoding="utf-8")
        (skill_dir / "main.py").write_bytes(b"print('hello')\r\n")

        lock_data = skills_lock.generate_lock(root)
        assert "demo-skill" in lock_data["skills"]
        assert lock_data["skills"]["demo-skill"]["version"] == "1.2.3"
        assert lock_data["skills"]["demo-skill"]["runtime"] == "python"

        ok_res = skills_lock.verify_lock(root)
        assert ok_res["valid"] is True
        assert ok_res["status"] == "ok"

        # 改為 LF 應維持雜湊一致（跨平台保護）
        (skill_dir / "main.py").write_bytes(b"print('hello')\n")
        assert skills_lock.verify_lock(root)["valid"] is True

        # 修改實質內容應偵測到漂移
        (skill_dir / "main.py").write_bytes(b"print('tampered')\n")
        drift_res = skills_lock.verify_lock(root)
        assert drift_res["valid"] is False
        assert drift_res["status"] == "drifted"
        assert drift_res["drifted"][0]["name"] == "demo-skill"

        # 新增未鎖定技能
        new_skill = root / "skills" / "new-skill"
        new_skill.mkdir()
        (new_skill / "index.mjs").write_text("console.log(1)\n", encoding="utf-8")
        untracked_res = skills_lock.verify_lock(root)
        assert "new-skill" in untracked_res["untracked"]


def test_b3_context_injector_and_dedup():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        obs = root / "obs"
        (obs / "wiki" / "00-Core-Memory").mkdir(parents=True)
        (obs / "wiki" / "01-Cold-Memory").mkdir(parents=True)
        (root / "PLANS" / "_TEMPLATES").mkdir(parents=True)

        (obs / "wiki" / "00-Core-Memory" / "core-memory.md").write_text("繁體中文鐵律", encoding="utf-8")
        (obs / "wiki" / "01-Cold-Memory" / "INDEX.md").write_text("- [[doc1]]", encoding="utf-8")
        (obs / "wiki" / "_INDEX_GAP_REPORT.md").write_text("GAP-01", encoding="utf-8")
        (root / "PLANS" / "_TEMPLATES" / "ACCEPTANCE_ENGINEERING.md").write_text("單元測試全綠", encoding="utf-8")

        enriched, meta = context_injector.inject_system_prompt("我是 Pollen", "Pollen", root, obs, root / ".buzz")
        assert meta["role"] == "Engineer"
        assert meta["core_memory_loaded"] is True
        assert meta["wiki_index_loaded"] is True
        assert meta["gap_report_loaded"] is True
        assert "繁體中文鐵律" in enriched
        assert "[[doc1]]" in enriched
        assert "GAP-01" in enriched
        assert "單元測試全綠" in enriched

        # 冪等去重驗證
        again, meta2 = context_injector.inject_system_prompt(enriched, "Pollen", root, obs, root / ".buzz")
        assert meta2.get("dedup_skipped") is True
        assert again == enriched


def test_workflow_cron_scheduler_catchup():
    with tempfile.TemporaryDirectory() as tmp:
        state_path = Path(tmp) / "wf_state.json"
        s1 = wf_sched.RuntimeWorkflowScheduler(state_path, started_at=1000.0)
        s1.register_job("hourly-sync", "0 36 * * * *", "h=5ca019f6", interval_secs=300, now_ts=1000.0)
        assert s1.evaluate_due(now_ts=1200.0) == []

        # 模擬重啟於 1750s（漏跑了 1300s 排程），10 秒內執行追趕
        s2 = wf_sched.RuntimeWorkflowScheduler(state_path, started_at=1750.0)
        caught = s2.evaluate_due(now_ts=1760.0, is_catchup=True)
        assert len(caught) == 1
        assert caught[0]["missed_catchup"] is True
        assert caught[0]["event_kind"] == wf_sched.KIND_WORKFLOW_CRON_TRIGGER
        assert caught[0]["next_run_ts"] == 1900.0


def test_gcp_log_bridge_and_http_logs_endpoint():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        agents_dir = root / "agents"
        logs_dir = agents_dir / "logs"
        logs_dir.mkdir(parents=True)

        fake_pubkey = "5ef9a934c33b784684cded5768e9bdd6dc7ff7274db79870aef6a9c846bf2d4a"
        (agents_dir / "managed-agents.json").write_text(
            json.dumps([{"name": "Fizz", "pubkey": fake_pubkey, "relay_url": log_bridge.DEFAULT_RELAY_URL}]),
            encoding="utf-8",
        )
        (logs_dir / f"{fake_pubkey}__gcp.log").write_text("line1\nline2\nline3\n", encoding="utf-8")

        # 測試 parse_remote_bundle 與 relay hash
        bundle = f"===BUZZ_LOG_FILE:{fake_pubkey}__gcp.log===\nhello\nworld\n"
        parsed = log_bridge.parse_remote_bundle(bundle)
        assert parsed[f"{fake_pubkey}__gcp.log"] == "hello\nworld\n"
        relay_hash = log_bridge.compute_relay_hash(log_bridge.DEFAULT_RELAY_URL)
        assert relay_hash.startswith("085cb2247d513260")

        # 測試 supervisor HTTP /logs 與 /logs/<target>
        old_log_dir = supervisor.LOG_DIR
        old_procs = supervisor._running_procs
        supervisor.LOG_DIR = logs_dir
        supervisor._running_procs = {
            "agent-fizz": {"proc": _FakeProc(999, None), "restarts": 0, "last_start": 100.0, "log_path": logs_dir / f"{fake_pubkey}__gcp.log"}
        }
        server = supervisor.start_healthz_server(host="127.0.0.1", port=0)
        assert server is not None
        try:
            port = server.server_address[1]
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/logs", timeout=3) as r1:
                assert r1.status == 200
                list_data = json.loads(r1.read().decode("utf-8"))
                assert any(f["name"] == f"{fake_pubkey}__gcp.log" for f in list_data["files"])
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/logs/fizz?lines=2", timeout=3) as r2:
                assert r2.status == 200
                tail_data = json.loads(r2.read().decode("utf-8"))
                assert tail_data["lines"] == ["line2", "line3"]
        finally:
            supervisor.LOG_DIR = old_log_dir
            supervisor._running_procs = old_procs
            server.shutdown()
            server.server_close()
