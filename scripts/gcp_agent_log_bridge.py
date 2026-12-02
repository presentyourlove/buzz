#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GCP 特工日誌本機同步橋接器 (scripts/gcp_agent_log_bridge.py)

用途：
當遷移 Buzz 特工至 GCP 雲端後，為讓 Buzz Desktop UI 能即時查看特工日誌，
本腳本透過批次 SSH 從 GCP `/home/ubuntu/.config/buzz-agents/agents/logs/` 抓取日誌，
並依 Buzz Desktop 規格寫入本機：
  `<APPDATA>/xyz.block.buzz.app/agents/logs/<pubkey>__<sha256(relay_url)>.log`

用法：
  python scripts/gcp_agent_log_bridge.py --once
  python scripts/gcp_agent_log_bridge.py --daemon --interval 15
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

DEFAULT_GCP_HOST = os.environ.get("BUZZ_GCP_SSH_TARGET", "ubuntu@127.0.0.1")
DEFAULT_GCP_PORT = os.environ.get("BUZZ_GCP_SSH_PORT", "2222")
DEFAULT_SSH_KEY = os.environ.get("BUZZ_GCP_SSH_KEY", str(Path.home() / ".ssh" / "gcp_buzz_ed25519"))
DEFAULT_REMOTE_LOG_DIR = os.environ.get("BUZZ_GCP_LOG_DIR", "/home/ubuntu/.config/buzz-agents/agents/logs")
DEFAULT_RELAY_URL = "wss://presentyourlove.communities.buzz.xyz"
DEFAULT_TAIL_BYTES = 131072
DEFAULT_POLL_INTERVAL_SECS = 15
SW_HIDE = 0


def _windows_hidden_subprocess_kwargs() -> dict:
    """回傳 Windows 子進程無黑窗隱藏參數，避免定期 SSH 輪詢閃出主控台視窗。"""
    if sys.platform != "win32":
        return {}
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = SW_HIDE
    return {
        "creationflags": subprocess.CREATE_NO_WINDOW,
        "startupinfo": startupinfo,
    }


def resolve_local_agents_dir() -> Path:
    """跨平台解析 Buzz Desktop agents 資料夾"""
    override = os.environ.get("BUZZ_APPDATA_DIR")
    if override:
        return Path(override) / "agents"
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(appdata) / "xyz.block.buzz.app" / "agents"
    return Path.home() / ".config" / "buzz-agents" / "agents"


def compute_relay_hash(relay_url: str) -> str:
    """計算與 Buzz Desktop 一致的 Relay URL SHA-256 雜湊檔名後綴"""
    return hashlib.sha256(relay_url.strip().encode("utf-8")).hexdigest()


def load_local_agent_log_map(agents_dir: Path) -> dict[str, list[str]]:
    """讀取 managed-agents.json，建立 pubkey -> [本機 log 檔名清單] 映射"""
    managed_path = agents_dir / "managed-agents.json"
    mapping: dict[str, list[str]] = {}
    if not managed_path.is_file():
        return mapping
    try:
        records = json.loads(managed_path.read_text(encoding="utf-8"))
    except Exception:
        return mapping

    for rec in records:
        pubkey = (rec.get("pubkey") or "").strip()
        if not pubkey:
            continue
        relay_url = (rec.get("relay_url") or "").strip() or DEFAULT_RELAY_URL
        relay_hash = compute_relay_hash(relay_url)
        targets = [f"{pubkey}__{relay_hash}.log", f"{pubkey}__gcp.log"]
        mapping[pubkey] = targets
    return mapping


def parse_remote_bundle(raw_output: str) -> dict[str, str]:
    """解析遠端單次 SSH 回傳的打包日誌文字流"""
    files: dict[str, str] = {}
    current_name: Optional[str] = None
    buf: list[str] = []
    marker_prefix = "===BUZZ_LOG_FILE:"
    marker_suffix = "==="

    for line in raw_output.splitlines(keepends=True):
        stripped = line.strip()
        if stripped.startswith(marker_prefix) and stripped.endswith(marker_suffix):
            if current_name is not None:
                files[current_name] = "".join(buf)
            current_name = stripped[len(marker_prefix):-len(marker_suffix)].strip()
            buf = []
        elif current_name is not None:
            buf.append(line)

    if current_name is not None:
        files[current_name] = "".join(buf)
    return files


def fetch_remote_logs(
    ssh_target: str = DEFAULT_GCP_HOST,
    ssh_port: str = DEFAULT_GCP_PORT,
    ssh_key: str = DEFAULT_SSH_KEY,
    remote_dir: str = DEFAULT_REMOTE_LOG_DIR,
    tail_bytes: int = DEFAULT_TAIL_BYTES,
) -> dict[str, str]:
    """透過單次 SSH 抓取 GCP 端所有 *.log 檔尾內容"""
    remote_script = (
        f"for f in {remote_dir}/*.log; do "
        f"[ -f \"$f\" ] || continue; "
        f"echo \"===BUZZ_LOG_FILE:$(basename \"$f\")===\"; "
        f"tail -c {int(tail_bytes)} \"$f\"; "
        f"done"
    )
    cmd = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10"]
    if ssh_port:
        cmd.extend(["-p", str(ssh_port)])
    if ssh_key and Path(ssh_key).exists():
        cmd.extend(["-i", ssh_key])
    cmd.extend([ssh_target, remote_script])

    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=25,
        **_windows_hidden_subprocess_kwargs(),
    )
    if res.returncode != 0:
        raise RuntimeError(f"SSH 同步失敗 (exit={res.returncode}): {res.stderr.strip()}")
    return parse_remote_bundle(res.stdout)


def sync_logs_once(
    agents_dir: Optional[Path] = None,
    ssh_target: str = DEFAULT_GCP_HOST,
    ssh_key: str = DEFAULT_SSH_KEY,
    remote_dir: str = DEFAULT_REMOTE_LOG_DIR,
) -> dict:
    """執行一次 GCP -> 本機 Desktop UI 的日誌同步"""
    target_agents_dir = agents_dir or resolve_local_agents_dir()
    logs_dir = target_agents_dir / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)

    agent_map = load_local_agent_log_map(target_agents_dir)
    remote_files = fetch_remote_logs(ssh_target=ssh_target, ssh_key=ssh_key, remote_dir=remote_dir)

    written_files: list[str] = []
    for fname, content in remote_files.items():
        (logs_dir / fname).write_text(content, encoding="utf-8")
        written_files.append(fname)

        if fname.endswith("__gcp.log"):
            pubkey = fname[:-len("__gcp.log")]
            targets = agent_map.get(pubkey) or [f"{pubkey}__{compute_relay_hash(DEFAULT_RELAY_URL)}.log"]
            for target_name in targets:
                if target_name != fname:
                    (logs_dir / target_name).write_text(content, encoding="utf-8")
                    written_files.append(target_name)

    return {
        "logs_dir": str(logs_dir),
        "remote_count": len(remote_files),
        "written_count": len(written_files),
        "agents_mapped": len(agent_map),
    }


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="GCP 特工日誌同步至本機 Buzz Desktop UI 橋接工具")
    parser.add_argument("--once", action="store_true", help="執行單次同步後離開")
    parser.add_argument("--daemon", action="store_true", help="啟動背景輪詢同步")
    parser.add_argument("--interval", type=int, default=DEFAULT_POLL_INTERVAL_SECS, help="輪詢間隔秒數 (預設 15)")
    args = parser.parse_args(argv)

    if args.daemon:
        print(f"🚀 [GCP-LogBridge] 啟動背景定期同步（每 {args.interval} 秒）...")
        while True:
            try:
                summary = sync_logs_once()
                print(
                    f"[{time.strftime('%H:%M:%S')}] 已同步 {summary['remote_count']} 個遠端日誌檔 -> {summary['logs_dir']}",
                    flush=True,
                )
            except Exception as exc:
                print(f"[{time.strftime('%H:%M:%S')}] ⚠️ 同步異常: {exc}", file=sys.stderr, flush=True)
            time.sleep(max(3, args.interval))

    summary = sync_logs_once()
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
