#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GCP e2-micro (1GB RAM) Buzz 9 特工蜂群與統一守護總管
功能：
1. 在單一總管進程下啟動並守護 gcp_unified_daemons.mjs (:8888 Proxy / KeyMgr / Wax / ObsidianSync)。
2. 讀取 ~/.config/buzz-agents/agents/managed-agents.json 啟動全部 9 位現役特工。
3. 針對 1GB RAM 極限優化：
   - 強制 --agents 1 (Lazy Pool 按需喚醒單一 Worker，取代 10 併發池，省下 ~3GB RAM)
   - 設定 BUZZ_DISABLE_BROWSER_POOL=1 避免 Chromium 爆記憶體
   - 設定 BUZZ_ACP_IDLE_TIMEOUT=120 閒置 2 分鐘即回收記憶體
4. 啟動 :8080 proactive-trigger-orchestrator (若執行檔存在)。
5. 支援崩潰自動拉起與檔案鎖單例保護。
"""

try:
    import fcntl
except ImportError:
    fcntl = None  # Windows 開發與單元測試環境容錯

import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.parse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional

BUZZ_ROOT = Path(os.environ.get("BUZZ_ROOT", "/opt/buzz"))
OBSIDIAN_ROOT = Path(os.environ.get("OBSIDIAN_ROOT", "/opt/buzz-obsidian"))
AGENTS_BASE_DIR = Path(os.environ.get("BUZZ_APPDATA_DIR", str(Path.home() / ".config/buzz-agents")))
AGENTS_DIR = AGENTS_BASE_DIR / "agents"
MANAGED_AGENTS_PATH = AGENTS_DIR / "managed-agents.json"
GLOBAL_CONFIG_PATH = AGENTS_DIR / "global-agent-config.json"
LOG_DIR = AGENTS_DIR / "logs"
DOT_BUZZ_DIR = Path.home() / ".buzz"
LOCK_FILE = Path("/tmp/buzz_gcp_fleet.lock")
RELAY_URL = os.environ.get("BUZZ_RELAY_URL", "wss://presentyourlove.communities.buzz.xyz")

DEFAULT_HEALTHZ_HOST = "127.0.0.1"
DEFAULT_HEALTHZ_PORT = 8099
DEFAULT_LOG_TAIL_LINES = 200
MAX_LOG_TAIL_LINES = 1000
HEALTHZ_HOST = os.environ.get("BUZZ_HEALTHZ_HOST", DEFAULT_HEALTHZ_HOST)
HEALTHZ_PORT = int(os.environ.get("BUZZ_HEALTHZ_PORT", str(DEFAULT_HEALTHZ_PORT)))
SKILLS_LOCK_CHECK_INTERVAL_SECS = 300
WORKFLOW_SCHEDULER_STATE_PATH = BUZZ_ROOT / "data/triggers/workflow_cron_state.json"
MCP_HEALTH_CACHE_PATH = Path(os.environ.get("BUZZ_MCP_HEALTH_PATH", "/tmp/buzz_mcp_health.json"))
MCP_DEV_BIN = shutil.which("buzz-dev-mcp") or "/usr/local/bin/buzz-dev-mcp"
SUPERVISOR_START_TIME = time.time()

BIN_ACP = shutil.which("buzz-acp") or "/usr/local/bin/buzz-acp"
BIN_AGENT = shutil.which("buzz-agent") or "/usr/local/bin/buzz-agent"
BIN_ORCHESTRATOR = shutil.which("proactive-trigger-orchestrator") or "/usr/local/bin/proactive-trigger-orchestrator"
NODE_BIN = shutil.which("node") or "/usr/bin/node"
UNIFIED_DAEMONS_JS = BUZZ_ROOT / "deploy/gcp-e2-micro/gcp_unified_daemons.mjs"
COMPOSITE_MCP_SH = BUZZ_ROOT / "tools/buzz-composite-mcp.sh"

_running_procs: dict[str, dict] = {}
_stopping = False
_skills_lock_status: dict = {"status": "unchecked", "valid": True, "total_skills": 0}
_context_injection_status: dict[str, dict] = {}
_workflow_scheduler = None
_healthz_server: Optional[ThreadingHTTPServer] = None
_mcp_probe_cache: dict = {"ts": 0.0, "result": None}
_last_restart_times: dict[str, float] = {}
MIN_RESTART_INTERVAL_SECS = 180  # 特工熱重啟冷卻防抖時間 (3 分鐘)


def _get_file_sha256(p: Path) -> str:
    """計算檔案 SHA-256 雜湊，確保只有內容真正改變時才觸發配置熱重載"""
    try:
        if p.exists():
            return hashlib.sha256(p.read_bytes()).hexdigest()
    except Exception:
        pass
    return ""


def _is_agent_turn_in_flight(log_path: Path) -> bool:
    """檢查特工日誌，判斷目前是否正在執行 Prompt 回合或工具任務 (In-Flight)"""
    try:
        if not log_path.exists():
            return False
        with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - 8192))
            lines = f.readlines()[-30:]
        in_turn = False
        for line in lines:
            if any(marker in line for marker in ["turn starting", "tool_call", "in_progress"]):
                in_turn = True
            elif any(marker in line for marker in ["turn complete", "turn completed", "prompt turn completed", "shutting down", "agent_pool_ready"]):
                in_turn = False
        return in_turn
    except Exception:
        return False


def log(
    msg: str,
    level: str = "INFO",
    component: str = "supervisor",
    agent: Optional[str] = None,
    pid: Optional[int] = None,
    extra: Optional[dict] = None,
) -> str:
    """輸出 JSON Lines 格式結構化日誌至 stdout 供 journald 收集"""
    payload: dict = {
        "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "level": level,
        "component": component,
        "msg": msg,
    }
    if agent is not None:
        payload["agent"] = agent
    if pid is not None:
        payload["pid"] = pid
    if extra is not None:
        payload["extra"] = extra
    line = json.dumps(payload, ensure_ascii=False)
    print(line, flush=True)
    return line


def refresh_skills_lock_status(repo_root: Path = BUZZ_ROOT) -> dict:
    """以非阻斷警告模式驗證 skills/skills.lock 並回傳摘要"""
    global _skills_lock_status
    scripts_dir = str(repo_root / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    try:
        from skills_lock import verify_lock  # type: ignore

        res = verify_lock(repo_root)
        _skills_lock_status = {
            "status": res.get("status", "unknown"),
            "valid": bool(res.get("valid", False)),
            "total_skills": int(res.get("total_skills", 0)),
            "drifted_count": len(res.get("drifted", [])),
            "missing_count": len(res.get("missing", [])),
            "untracked_count": len(res.get("untracked", [])),
            "checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        if not _skills_lock_status["valid"]:
            log(
                f"⚠️ skills.lock 偵測到技能變更或未鎖定（警告模式不阻斷載入）",
                level="WARN",
                component="skills_lock",
                extra=_skills_lock_status,
            )
    except Exception as exc:
        _skills_lock_status = {"status": "error", "valid": False, "error": str(exc)}
    return _skills_lock_status


def _probe_buzz_dev_mcp_handshake(mcp_bin: str = MCP_DEV_BIN) -> tuple[bool, str]:
    """對 buzz-dev-mcp 執行輕量級 MCP initialize 握手探針"""
    if not Path(mcp_bin).exists():
        return False, f"binary_not_found:{mcp_bin}"
    try:
        init_req = json.dumps({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "buzz-healthz-probe", "version": "1.0.0"},
            },
        }) + "\n"
        res = subprocess.run(
            [mcp_bin],
            input=init_req,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        for line in res.stdout.splitlines():
            if '"result"' in line and '"serverInfo"' in line:
                return True, "handshake_ok"
        return False, f"unexpected_output(rc={res.returncode})"
    except Exception as exc:
        return False, f"probe_error:{exc}"


def check_mcp_health(
    cache_path: Path = MCP_HEALTH_CACHE_PATH,
    mcp_bin: str = MCP_DEV_BIN,
    composite_script: Path = BUZZ_ROOT / "tools/buzz-composite-mcp.mjs",
) -> dict:
    """讀取 MCP 韌性層健康探針快取，並在無快取時執行輕量握手探針"""
    now = time.time()
    snapshot: Optional[dict] = None
    if cache_path.is_file():
        try:
            age_secs = now - cache_path.stat().st_mtime
            data = json.loads(cache_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and age_secs < 300:
                snap_pid = data.get("pid")
                pid_alive = True
                if snap_pid:
                    try:
                        os.kill(int(snap_pid), 0)
                    except OSError:
                        pid_alive = False
                elif not data.get("mcp_connected"):
                    pid_alive = False
                if pid_alive:
                    snapshot = data
        except Exception:
            snapshot = None

    if snapshot is not None:
        connected = bool(snapshot.get("mcp_connected", False)) and snapshot.get("circuit_state") != "open"
        return {
            "mcp_connected": connected,
            "source": "live_cache",
            "circuit_state": snapshot.get("circuit_state", "closed"),
            "respawn_count": int(snapshot.get("respawn_count", 0)),
            "consecutive_failures": int(snapshot.get("consecutive_failures", 0)),
            "cached_tools_count": int(snapshot.get("cached_tools_count", 0)),
            "last_handshake_at": snapshot.get("last_handshake_at"),
            "updated_at": snapshot.get("updated_at"),
        }

    # 若尚無即時快取（例如剛開機尚未喚醒任何特工），每 60 秒執行一次輕量級探針
    cached_ts = float(_mcp_probe_cache.get("ts") or 0.0)
    if _mcp_probe_cache.get("result") is not None and (now - cached_ts) < 60.0:
        return _mcp_probe_cache["result"]

    composite_ready = composite_script.is_file()
    ok, detail = _probe_buzz_dev_mcp_handshake(mcp_bin)
    result = {
        "mcp_connected": bool(ok and composite_ready),
        "source": "startup_probe",
        "circuit_state": "closed" if ok else "open",
        "detail": detail,
        "composite_script_ready": composite_ready,
        "checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    _mcp_probe_cache["ts"] = now
    _mcp_probe_cache["result"] = result
    return result


def build_health_payload(
    procs_map: Optional[dict[str, dict]] = None,
    lock_status: Optional[dict] = None,
    mcp_health: Optional[dict] = None,
) -> tuple[int, dict]:
    """建構 /healthz JSON 回應主體與 HTTP 狀態碼 (200 healthy / 503 degraded)"""
    procs = _running_procs if procs_map is None else procs_map
    lock_info = _skills_lock_status if lock_status is None else lock_status
    mcp_info = check_mcp_health() if mcp_health is None else mcp_health
    now = time.time()

    proc_details: dict[str, dict] = {}
    all_alive = True
    for name, info in sorted(procs.items()):
        proc = info.get("proc")
        alive = proc is not None and proc.poll() is None
        if not alive:
            all_alive = False
        proc_details[name] = {
            "pid": getattr(proc, "pid", None),
            "alive": alive,
            "restarts": int(info.get("restarts", 0)),
            "uptime_secs": round(max(0.0, now - float(info.get("last_start", now))), 1),
        }

    scheduler_summary = (
        _workflow_scheduler.get_summary()
        if _workflow_scheduler is not None
        else {"event_kind": 40098, "registered_jobs": 0, "total_catchups": 0}
    )

    mcp_connected = bool(mcp_info.get("mcp_connected", False))
    status_code = 200 if (all_alive and mcp_connected) else 503
    payload = {
        "status": "healthy" if (all_alive and mcp_connected) else "degraded",
        "service": "buzz-gcp-fleet",
        "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "supervisor_uptime_secs": round(max(0.0, now - SUPERVISOR_START_TIME), 1),
        "managed_count": len(proc_details),
        "alive_count": sum(1 for v in proc_details.values() if v["alive"]),
        "mcp_connected": mcp_connected,
        "mcp_resilience": mcp_info,
        "skills_lock": lock_info,
        "context_injection": {
            "enabled": True,
            "injected_agents": len(_context_injection_status),
        },
        "scheduler": scheduler_summary,
        "processes": proc_details,
    }
    return status_code, payload


def list_log_files(log_dir: Path = LOG_DIR) -> list[dict]:
    """列出受管日誌目錄內的 *.log 檔案摘要"""
    if not log_dir.is_dir():
        return []
    items: list[dict] = []
    for p in sorted(log_dir.glob("*.log"), key=lambda x: x.name):
        if p.is_symlink():
            continue
        try:
            st = p.stat()
            items.append({
                "name": p.name,
                "size_bytes": st.st_size,
                "updated_at": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            })
        except OSError:
            continue
    return items


def read_agent_log_tail(target: str, lines: int = DEFAULT_LOG_TAIL_LINES, log_dir: Path = LOG_DIR) -> Optional[dict]:
    """依據檔案名稱、pubkey 或特工名稱安全讀取日誌尾端（防路徑穿越）"""
    safe_target = Path(target).name
    if not safe_target or safe_target in (".", ".."):
        return None
    line_limit = max(1, min(int(lines), MAX_LOG_TAIL_LINES))

    candidates = [
        log_dir / safe_target,
        log_dir / f"{safe_target}.log",
        log_dir / f"{safe_target}__gcp.log",
    ]
    # 也支援以 agent-<name> 或 <name> 查詢對應進程的 log_path
    norm = safe_target.lower().removeprefix("agent-")
    for proc_key, info in _running_procs.items():
        if proc_key.lower().removeprefix("agent-") == norm and info.get("log_path"):
            candidates.insert(0, Path(info["log_path"]))

    chosen = next((c for c in candidates if c.is_file()), None)
    if chosen is None:
        return None

    content_lines = chosen.read_text(encoding="utf-8", errors="replace").splitlines()
    tail_lines = content_lines[-line_limit:]
    return {
        "file": chosen.name,
        "total_lines": len(content_lines),
        "returned_lines": len(tail_lines),
        "lines": tail_lines,
    }


def ensure_desktop_log_alias(pubkey: str, relay_url: str, gcp_log_path: Path, log_dir: Path = LOG_DIR) -> Optional[Path]:
    """建立 <pubkey>__<sha256(relay_url)>.log 符號連結，對齊 Buzz Desktop storage.rs"""
    relay_hash = hashlib.sha256((relay_url or RELAY_URL).strip().encode("utf-8")).hexdigest()
    alias_path = log_dir / f"{pubkey}__{relay_hash}.log"
    if alias_path.exists() or alias_path.is_symlink():
        return alias_path
    try:
        alias_path.symlink_to(gcp_log_path.name)
        return alias_path
    except Exception:
        return None


class _ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def _make_healthz_handler():
    class HealthzHandler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, payload: dict):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path in ("/healthz", "/health"):
                code, payload = build_health_payload()
                self._send_json(code, payload)
                return
            if parsed.path == "/logs":
                self._send_json(200, {"log_dir": str(LOG_DIR), "files": list_log_files(LOG_DIR)})
                return
            if parsed.path.startswith("/logs/"):
                target = urllib.parse.unquote(parsed.path[len("/logs/"):])
                qs = urllib.parse.parse_qs(parsed.query)
                try:
                    lines = int((qs.get("lines") or [str(DEFAULT_LOG_TAIL_LINES)])[0])
                except ValueError:
                    lines = DEFAULT_LOG_TAIL_LINES
                tail = read_agent_log_tail(target, lines=lines, log_dir=LOG_DIR)
                if tail is None:
                    self._send_json(404, {"error": f"找不到日誌: {target}"})
                else:
                    self._send_json(200, tail)
                return
            self.send_response(404)
            self.end_headers()

        def log_message(self, format: str, *args):  # noqa: A002
            # 關閉 BaseHTTPRequestHandler 預設純文字 stderr 輸出，維持 journald JSON Lines 純淨
            return

    return HealthzHandler


def start_healthz_server(host: str = HEALTHZ_HOST, port: int = HEALTHZ_PORT) -> Optional[ThreadingHTTPServer]:
    """於背景執行緒啟動僅限本機 loopback 的 /healthz HTTP 探針"""
    global _healthz_server
    try:
        server = _ReusableThreadingHTTPServer((host, port), _make_healthz_handler())
        thread = threading.Thread(target=server.serve_forever, name="buzz-healthz-http", daemon=True)
        thread.start()
        _healthz_server = server
        log(f"🌐 /healthz 健康探針已綁定 http://{host}:{port}/healthz", component="healthz")
        return server
    except Exception as exc:
        log(f"⚠️ 無法啟動 /healthz 探針 ({host}:{port}): {exc}", level="WARN", component="healthz")
        return None


def load_dotenv(env_file: Path, target_env: dict):
    if not env_file.exists():
        return
    try:
        for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            trimmed = line.strip()
            if not trimmed or trimmed.startswith("#") or "=" not in trimmed:
                continue
            k, v = trimmed.split("=", 1)
            k = k.strip()
            v = v.strip().strip("'\"")
            if k and k not in target_env:
                target_env[k] = v
    except Exception as e:
        log(f"⚠️ 讀取 {env_file} 失敗: {e}")


def load_global_env() -> dict:
    env = os.environ.copy()
    load_dotenv(BUZZ_ROOT / ".env", env)
    load_dotenv(DOT_BUZZ_DIR / ".env", env)

    if GLOBAL_CONFIG_PATH.exists():
        try:
            gcfg = json.loads(GLOBAL_CONFIG_PATH.read_text(encoding="utf-8"))
            for k, v in (gcfg.get("env_vars") or {}).items():
                env[str(k)] = str(v)
        except Exception as e:
            log(f"⚠️ 讀取 global-agent-config.json 失敗: {e}")

    env["BUZZ_ROOT"] = str(BUZZ_ROOT)
    env["OBSIDIAN_ROOT"] = str(OBSIDIAN_ROOT)
    env["BUZZ_APPDATA_DIR"] = str(AGENTS_BASE_DIR)
    env["BUZZ_DISABLE_BROWSER_POOL"] = "1"
    env["PLAYWRIGHT_DRIVER_PATH"] = "/tmp/disabled_playwright_driver"
    env["CARGO_BUILD_JOBS"] = "1"
    env["NODE_OPTIONS"] = "--max-old-space-size=96"
    return env


def resolve_mcp_command() -> str:
    if COMPOSITE_MCP_SH.exists():
        os.chmod(COMPOSITE_MCP_SH, 0o755)
        return str(COMPOSITE_MCP_SH)
    return shutil.which("buzz-dev-mcp") or "/usr/local/bin/buzz-dev-mcp"


def build_agent_specs() -> list[dict]:
    if not MANAGED_AGENTS_PATH.exists():
        log(f"❌ 找不到 {MANAGED_AGENTS_PATH}，僅啟動守護引擎。")
        return []

    records = json.loads(MANAGED_AGENTS_PATH.read_text(encoding="utf-8"))
    defs_by_slug = {r.get("slug"): r for r in records if not r.get("pubkey") and r.get("slug")}

    specs = []
    for rec in records:
        pubkey = rec.get("pubkey")
        priv_nsec = rec.get("private_key_nsec") or rec.get("private_key")
        if not pubkey or not priv_nsec or not rec.get("is_active", True):
            continue

        persona_def = defs_by_slug.get(rec.get("persona_id"), {})
        merged_env = {}
        for k, v in (persona_def.get("env_vars") or {}).items():
            merged_env[str(k)] = str(v)
        for k, v in (rec.get("env_vars") or {}).items():
            merged_env[str(k)] = str(v)

        raw_provider = (rec.get("provider") or "openrouter").lower()
        provider = "openai" if raw_provider in ("openai-compat", "openai") else raw_provider
        model = rec.get("model") or persona_def.get("model") or ""

        merged_env["BUZZ_AGENT_PROVIDER"] = provider
        if model:
            merged_env["BUZZ_AGENT_MODEL"] = model
            if provider == "openai":
                merged_env.setdefault("OPENAI_COMPAT_MODEL", model)

        # e2-micro (1GB RAM) 極致省記憶體覆寫設定
        agent_name = rec.get("name") or rec.get("display_name") or pubkey[:8]
        merged_env["BUZZ_PRIVATE_KEY"] = priv_nsec
        merged_env["BUZZ_RELAY_URL"] = rec.get("relay_url") or RELAY_URL
        if rec.get("auth_tag"):
            merged_env["BUZZ_AUTH_TAG"] = rec["auth_tag"]

        base_prompt = rec.get("system_prompt") or ""
        scripts_dir = str(BUZZ_ROOT / "scripts")
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        try:
            from context_injector import inject_system_prompt  # type: ignore

            enriched_prompt, ctx_meta = inject_system_prompt(
                base_prompt, agent_name, BUZZ_ROOT, OBSIDIAN_ROOT, DOT_BUZZ_DIR
            )
            _context_injection_status[agent_name] = ctx_meta
            if enriched_prompt:
                merged_env["BUZZ_ACP_SYSTEM_PROMPT"] = enriched_prompt
        except Exception:
            if base_prompt:
                merged_env["BUZZ_ACP_SYSTEM_PROMPT"] = base_prompt

        merged_env["BUZZ_ACP_TURN_LIVENESS_SECS"] = "15"
        merged_env["BUZZ_ACP_IDLE_TIMEOUT"] = "120"
        merged_env["BUZZ_ACP_MAX_TURN_DURATION"] = "1800"
        merged_env["BUZZ_ACP_RELAY_OBSERVER"] = "true"
        merged_env["BUZZ_DISABLE_BROWSER_POOL"] = "1"
        merged_env["PLAYWRIGHT_DRIVER_PATH"] = "/tmp/disabled_playwright_driver"
        merged_env["CARGO_BUILD_JOBS"] = "1"

        specs.append({
            "name": agent_name,
            "pubkey": pubkey,
            "priv_nsec": priv_nsec,
            "model": model,
            "respond_to": rec.get("respond_to") or "anyone",
            "env": merged_env,
        })
    return specs


def _spec_signature(spec: dict) -> tuple:
    env = spec.get("env", {})
    return (
        spec.get("model", ""),
        env.get("BUZZ_AGENT_PROVIDER", ""),
        env.get("OPENROUTER_API_KEY", ""),
        env.get("OPENAI_COMPAT_API_KEY", ""),
        env.get("OPENAI_API_KEY", ""),
    )


def spawn_managed(name: str, cmd: list[str], env: dict, cwd: Path, log_path: Path, spec_sig: tuple = ()):
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_f = open(log_path, "a", encoding="utf-8", buffering=1)
    proc = subprocess.Popen(
        cmd,
        cwd=str(cwd),
        env=env,
        stdout=log_f,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    _running_procs[name] = {
        "proc": proc,
        "cmd": cmd,
        "env": env,
        "cwd": cwd,
        "log_path": log_path,
        "log_file": log_f,
        "restarts": 0,
        "last_start": time.time(),
        "spec_sig": spec_sig,
    }
    log(f"✅ 已啟動 [{name}]", agent=name, pid=proc.pid)


def handle_signal(signum, _frame):
    global _stopping
    log(f"⚠️ 收到系統信號 {signum}，正在優雅終止所有守護與特工進程...", level="WARN")
    _stopping = True
    if _healthz_server is not None:
        try:
            _healthz_server.shutdown()
            _healthz_server.server_close()
        except Exception:
            pass
    for name, info in list(_running_procs.items()):
        proc = info.get("proc")
        if proc and proc.poll() is None:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            except Exception:
                proc.terminate()
    time.sleep(2)
    for name, info in list(_running_procs.items()):
        proc = info.get("proc")
        if proc and proc.poll() is None:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except Exception:
                proc.kill()
        if info.get("log_file"):
            info["log_file"].close()
    sys.exit(0)


def main():
    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    lock_fp = open(LOCK_FILE, "w")
    if fcntl is not None:
        try:
            fcntl.flock(lock_fp, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            log("❌ 已有另一個 gcp_buzz_fleet_supervisor 實例正在運行，退出。", level="ERROR")
            sys.exit(1)

    base_env = load_global_env()
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    refresh_skills_lock_status(BUZZ_ROOT)

    global _workflow_scheduler
    scripts_dir = str(BUZZ_ROOT / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    try:
        from workflow_cron_scheduler import RuntimeWorkflowScheduler  # type: ignore

        _workflow_scheduler = RuntimeWorkflowScheduler(WORKFLOW_SCHEDULER_STATE_PATH)
        _workflow_scheduler.register_job(
            "gcp-fleet-hourly-sync",
            "0 36 * * * *",
            "h=5ca019f6-1a27-592a-b015-4baf0eb33572",
            interval_secs=3600,
        )
        caught = _workflow_scheduler.evaluate_due(is_catchup=True)
        if caught:
            log(f"⏰ 重啟 30s 視窗追趕 {len(caught)} 個漏跑排程", component="scheduler", extra={"caught": caught})
    except Exception as exc:
        log(f"⚠️ 初始化執行期排程追趕器異常: {exc}", level="WARN", component="scheduler")

    start_healthz_server(HEALTHZ_HOST, HEALTHZ_PORT)
    last_skills_check = time.time()

    # 1. 優先啟動四合一 Node.js 守護進程 (:8888 Proxy 必須先就緒)
    if UNIFIED_DAEMONS_JS.exists():
        spawn_managed(
            "unified-daemons",
            [NODE_BIN, "--max-old-space-size=96", str(UNIFIED_DAEMONS_JS)],
            base_env,
            BUZZ_ROOT,
            LOG_DIR / "unified_daemons.log",
        )
        time.sleep(2)
    else:
        log(f"⚠️ 找不到 {UNIFIED_DAEMONS_JS}")

    # 2. 若編譯了 Trigger Orchestrator，啟動 :8080 微服務
    if Path(BIN_ORCHESTRATOR).exists():
        (BUZZ_ROOT / "data/triggers").mkdir(parents=True, exist_ok=True)
        spawn_managed(
            "orchestrator",
            [BIN_ORCHESTRATOR, "--port", "8080", "--storage-dir", str(BUZZ_ROOT / "data/triggers")],
            base_env,
            BUZZ_ROOT,
            LOG_DIR / "orchestrator.log",
        )

    # 3. 逐一啟動 9 位特工（錯開 1.5 秒避免開機 CPU 瞬時搶佔）
    def build_agent_cmd(spec: dict, mcp_cmd: str) -> tuple[list[str], dict]:
        agent_env = base_env.copy()
        agent_env.update(spec["env"])
        cmd = [
            BIN_ACP,
            "--relay-url", agent_env["BUZZ_RELAY_URL"],
            "--private-key", spec["priv_nsec"],
            "--agent-command", BIN_AGENT,
            "--agent-args", "",
            "--mcp-command", mcp_cmd,
            "--agents", "1",
            "--subscribe", "mentions",
            "--dedup", "queue",
            "--session-policy", "thread",
            "--multiple-event-handling", "steer",
            "--permission-mode", "bypassPermissions",
            "--respond-to", spec["respond_to"],
            "--relay-observer",
        ]
        if spec["model"]:
            cmd.extend(["--model", spec["model"]])
        return cmd, agent_env

    mcp_cmd = resolve_mcp_command()
    if not Path(BIN_ACP).exists() or not Path(BIN_AGENT).exists():
        log(f"⚠️ 尚未安裝 Linux 版執行檔 ({BIN_ACP} / {BIN_AGENT})，目前僅維持守護引擎運行。")
    else:
        specs = build_agent_specs()
        log(f"準備啟動 {len(specs)} 位特工 (單例按需喚醒模式 --agents 1)...")
        for spec in specs:
            cmd, agent_env = build_agent_cmd(spec, mcp_cmd)
            gcp_log = LOG_DIR / f"{spec['pubkey']}__gcp.log"
            spawn_managed(
                f"agent-{spec['name'].lower()}",
                cmd,
                agent_env,
                BUZZ_ROOT,
                gcp_log,
                spec_sig=_spec_signature(spec),
            )
            ensure_desktop_log_alias(spec["pubkey"], agent_env["BUZZ_RELAY_URL"], gcp_log, LOG_DIR)
            time.sleep(1.5)

    last_cfg_mtime = MANAGED_AGENTS_PATH.stat().st_mtime if MANAGED_AGENTS_PATH.exists() else 0.0
    last_cfg_sha256 = _get_file_sha256(MANAGED_AGENTS_PATH)

    # 4. 常駐監控與自癒迴圈（含自動轉 Key / 模型變更熱重載閉環）
    log("🛡️ GCP e2-micro 蜂群總管已進入 24/7 常駐守護迴圈。")
    while not _stopping:
        time.sleep(10)
        if _workflow_scheduler is not None:
            _workflow_scheduler.evaluate_due(is_catchup=False)
        if time.time() - last_skills_check >= SKILLS_LOCK_CHECK_INTERVAL_SECS:
            refresh_skills_lock_status(BUZZ_ROOT)
            last_skills_check = time.time()
        # 4a. 檢查 managed-agents.json 是否被 KeyManager 改寫（雙重校驗：mtime + SHA256 內容雜湊）
        if Path(BIN_ACP).exists() and Path(BIN_AGENT).exists() and MANAGED_AGENTS_PATH.exists():
            try:
                cur_mtime = MANAGED_AGENTS_PATH.stat().st_mtime
                if cur_mtime != last_cfg_mtime:
                    last_cfg_mtime = cur_mtime
                    cur_sha256 = _get_file_sha256(MANAGED_AGENTS_PATH)
                    if cur_sha256 != last_cfg_sha256:
                        last_cfg_sha256 = cur_sha256
                        new_specs = build_agent_specs()
                        for spec in new_specs:
                            agent_name = f"agent-{spec['name'].lower()}"
                            info = _running_procs.get(agent_name)
                            new_sig = _spec_signature(spec)
                            if info and info.get("spec_sig") != new_sig:
                                now = time.time()
                                last_restart = _last_restart_times.get(agent_name, 0.0)
                                if now - last_restart < MIN_RESTART_INTERVAL_SECS:
                                    log(
                                        f"⏳ [{agent_name}] 處於熱重啟冷卻期內 ({int(now - last_restart)}s < {MIN_RESTART_INTERVAL_SECS}s)，暫緩重啟以防震盪。",
                                        level="WARN",
                                    )
                                    continue

                                # 優雅平滑停機 (Graceful Drain)：檢查特工是否正在執行任務
                                gcp_log_path = LOG_DIR / f"{spec['pubkey']}__gcp.log"
                                if _is_agent_turn_in_flight(gcp_log_path):
                                    log(f"⏳ 偵測到 [{agent_name}] 正在執行任務，進入優雅等待窗口 (至多 120 秒)...")
                                    for _ in range(120):
                                        time.sleep(1)
                                        if not _is_agent_turn_in_flight(gcp_log_path):
                                            break
                                    if _is_agent_turn_in_flight(gcp_log_path):
                                        log(f"🛡️ [{agent_name}] 120 秒後仍在執行任務 (In-Flight)，為保護資料與推理事實完整性，本次安全放棄熱重啟，延後至任務結束。", level="WARN")
                                        continue

                                log(f"🔄 偵測到 [{agent_name}] 金鑰或模型配置變更，正在平滑熱重啟套用...")
                                old_proc = info.get("proc")
                                if old_proc and old_proc.poll() is None:
                                    try:
                                        # 優先發送 SIGINT 讓 ACP 協議平滑完成當前任務
                                        os.killpg(os.getpgid(old_proc.pid), signal.SIGINT)
                                    except Exception:
                                        old_proc.terminate()
                                    try:
                                        old_proc.wait(timeout=4)
                                    except Exception:
                                        try:
                                            os.killpg(os.getpgid(old_proc.pid), signal.SIGTERM)
                                            old_proc.wait(timeout=2)
                                        except Exception:
                                            old_proc.kill()
                                if info.get("log_file"):
                                    try:
                                        info["log_file"].close()
                                    except Exception:
                                        pass
                                cmd, agent_env = build_agent_cmd(spec, mcp_cmd)
                                spawn_managed(
                                    agent_name,
                                    cmd,
                                    agent_env,
                                    BUZZ_ROOT,
                                    gcp_log_path,
                                    spec_sig=new_sig,
                                )
                                _last_restart_times[agent_name] = time.time()
                                time.sleep(1.0)
            except Exception as e:
                log(f"⚠️ 檢查配置熱重載異常: {e}")

        # 4b. 崩潰自動拉起
        for name, info in list(_running_procs.items()):
            proc = info["proc"]
            rc = proc.poll()
            if rc is not None:
                uptime = time.time() - info["last_start"]
                info["restarts"] = 0 if uptime > 300 else info["restarts"] + 1
                delay = min(5 * (2 ** min(info["restarts"], 4)), 60)
                log(f"⚠️ [{name}] 異常退出 (exit={rc})，將在 {delay} 秒後自動重啟...")
                try:
                    info["log_file"].close()
                except Exception:
                    pass
                time.sleep(delay)
                if not _stopping:
                    spawn_managed(
                        name,
                        info["cmd"],
                        info["env"],
                        info["cwd"],
                        info["log_path"],
                        spec_sig=info.get("spec_sig", ()),
                    )


if __name__ == "__main__":
    main()
