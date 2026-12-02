#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Windows 開機自動靜默同步 GCP 特工日誌啟動器 (scripts/gcp_log_sync_autostart.pyw)

用途：
1. 檢查並單例靜默啟動 `gcp_zero_cost_gateway.py`（維持 127.0.0.1:2222 IAP SSH 隧道）。
2. 等待 IAP 隧道就緒後，單例靜默啟動 `gcp_agent_log_bridge.py --daemon --interval 15`。
3. 全程採用 CREATE_NO_WINDOW + DETACHED_PROCESS，無黑窗彈出。
"""

import datetime
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
GATEWAY_SCRIPT = SCRIPTS_DIR / "gcp_zero_cost_gateway.py"
BRIDGE_SCRIPT = SCRIPTS_DIR / "gcp_agent_log_bridge.py"
LOG_PATH = SCRIPTS_DIR / "gcp_log_sync_autostart.log"

IAP_HOST = "127.0.0.1"
IAP_PORT = 2222
IAP_WAIT_TIMEOUT_SECS = 20
IAP_POLL_INTERVAL_SECS = 0.5
SOCKET_PROBE_TIMEOUT_SECS = 0.5
BRIDGE_INTERVAL_SECS = "15"


def write_log(message: str) -> None:
    """將帶時間戳記的啟動紀錄附加寫入日誌檔。"""
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as log_file:
            log_file.write(f"[{timestamp}] {message}\n")
    except Exception:
        # 日誌寫入失敗不應阻斷背景守護進程啟動流程
        pass


def resolve_pythonw_executable() -> str:
    """解析無黑窗 pythonw.exe 執行檔路徑。"""
    sibling_pythonw = Path(sys.executable).with_name("pythonw.exe")
    if sibling_pythonw.is_file():
        return str(sibling_pythonw)
    which_pythonw = shutil.which("pythonw")
    if which_pythonw:
        return which_pythonw
    return sys.executable


def is_port_listening(host: str, port: int) -> bool:
    """以原生 Socket 檢測本機埠口是否已處於監聽狀態。"""
    try:
        with socket.create_connection((host, port), timeout=SOCKET_PROBE_TIMEOUT_SECS):
            return True
    except OSError:
        return False


def get_running_python_cmdlines() -> list[str]:
    """取得目前所有運行中的 Python / Pythonw 進程命令列清單。"""
    ps_command = (
        "Get-CimInstance Win32_Process "
        "-Filter \"Name='python.exe' OR Name='pythonw.exe'\" "
        "| Select-Object -ExpandProperty CommandLine"
    )
    creation_flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_command],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=creation_flags,
        )
        return [line.strip() for line in result.stdout.splitlines() if line.strip()]
    except Exception as exc:
        write_log(f"查詢 Python 進程清單失敗: {exc}")
        return []


def is_script_running(cmdlines: list[str], script_name: str) -> bool:
    """檢查指定腳本名稱是否已存在於運行中的進程命令列。"""
    target = script_name.lower()
    return any(target in cmdline.lower() for cmdline in cmdlines)


def spawn_silent_python(script_path: Path, extra_args: list[str]) -> None:
    """以無黑窗脫離模式背景啟動目標 Python 腳本。"""
    python_bin = resolve_pythonw_executable()
    creation_flags = 0
    if sys.platform == "win32":
        creation_flags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS

    subprocess.Popen(
        [python_bin, str(script_path), *extra_args],
        cwd=str(REPO_ROOT),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creation_flags,
        close_fds=True,
    )


def wait_for_port(host: str, port: int, timeout_secs: int) -> bool:
    """輪詢等待目標連接埠進入監聽狀態，逾時則回傳 False。"""
    deadline = time.monotonic() + timeout_secs
    while time.monotonic() < deadline:
        if is_port_listening(host, port):
            return True
        time.sleep(IAP_POLL_INTERVAL_SECS)
    return is_port_listening(host, port)


def main() -> None:
    """主流程：單例確認並啟動 IAP Gateway 與 GCP Agent Log Bridge。"""
    write_log("開始執行 GCP 特工日誌開機自動同步檢查...")
    cmdlines = get_running_python_cmdlines()

    if is_script_running(cmdlines, GATEWAY_SCRIPT.name):
        write_log(f"{GATEWAY_SCRIPT.name} 已在運行中，跳過重複啟動。")
    else:
        if not GATEWAY_SCRIPT.is_file():
            write_log(f"錯誤：找不到網關腳本 {GATEWAY_SCRIPT}")
            return
        spawn_silent_python(GATEWAY_SCRIPT, [])
        write_log(f"已靜默啟動 {GATEWAY_SCRIPT.name}，等待 {IAP_HOST}:{IAP_PORT} 就緒...")

    if wait_for_port(IAP_HOST, IAP_PORT, IAP_WAIT_TIMEOUT_SECS):
        write_log(f"{IAP_HOST}:{IAP_PORT} IAP 隧道監聽已就緒。")
    else:
        write_log(f"警告：等待 {IAP_HOST}:{IAP_PORT} 逾時 ({IAP_WAIT_TIMEOUT_SECS}s)，仍繼續確認 Log Bridge。")

    # 重新整理一次進程清單，避免啟動期間產生競爭條件
    cmdlines = get_running_python_cmdlines()
    if is_script_running(cmdlines, BRIDGE_SCRIPT.name):
        write_log(f"{BRIDGE_SCRIPT.name} 已在運行中，跳過重複啟動。")
    else:
        if not BRIDGE_SCRIPT.is_file():
            write_log(f"錯誤：找不到日誌橋接腳本 {BRIDGE_SCRIPT}")
            return
        spawn_silent_python(BRIDGE_SCRIPT, ["--daemon", "--interval", BRIDGE_INTERVAL_SECS])
        write_log(f"已靜默啟動 {BRIDGE_SCRIPT.name} (--daemon --interval {BRIDGE_INTERVAL_SECS})。")


if __name__ == "__main__":
    main()
