#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GCP 零成本反向代理閘道器 (scripts/gcp_zero_cost_gateway.py)

用途：
本腳本為本地常駐守護程式，實現 GCP VM 永久 $0 成本運作：
1. 啟動本機出站 HTTP/CONNECT 代理伺服器 (127.0.0.1:18888)
2. 啟動並監控 Google Cloud IAP TCP 隧道 (localhost:2222 -> buzz-agent:22)
3. 建立並維持 SSH 反向代理連線 (-R 18888:127.0.0.1:18888)，讓雲端特工借用本機寬頻上網
4. 內建自動重連與健康心跳檢測

用法：
  python scripts/gcp_zero_cost_gateway.py
  python scripts/gcp_zero_cost_gateway.py --daemon
"""

import argparse
import os
import select
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Optional

PROXY_HOST = "127.0.0.1"
PROXY_PORT = 18888
IAP_LOCAL_PORT = 2222
BUFFER_SIZE = 32768
SOCKET_TIMEOUT = 60

PROJECT_ID = os.environ.get("BUZZ_GCP_PROJECT", "buzz-515710")
INSTANCE_NAME = os.environ.get("BUZZ_GCP_INSTANCE", "buzz-agent")
INSTANCE_ZONE = os.environ.get("BUZZ_GCP_ZONE", "us-central1-a")
DEFAULT_SSH_KEY = os.environ.get("BUZZ_GCP_SSH_KEY", str(Path.home() / ".ssh" / "gcp_buzz_ed25519"))
SW_HIDE = 0


def _windows_hidden_subprocess_kwargs() -> dict:
    """回傳 Windows 子進程無黑窗隱藏參數，避免啟動 gcloud 或 ssh 時彈出主控台視窗。"""
    if sys.platform != "win32":
        return {}
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = SW_HIDE
    return {
        "creationflags": subprocess.CREATE_NO_WINDOW,
        "startupinfo": startupinfo,
    }


def forward_duplex(sock1: socket.socket, sock2: socket.socket):
    """雙向管線全雙工轉發資料流"""
    socks = [sock1, sock2]
    try:
        while True:
            r, _, _ = select.select(socks, [], [], SOCKET_TIMEOUT)
            if not r:
                break
            for s in r:
                data = s.recv(BUFFER_SIZE)
                if not data:
                    return
                other = sock2 if s is sock1 else sock1
                other.sendall(data)
    except Exception:
        pass
    finally:
        try:
            sock1.close()
        except Exception:
            pass
        try:
            sock2.close()
        except Exception:
            pass


def handle_client(client_socket: socket.socket, client_addr):
    """處理單一客戶端 HTTP / CONNECT 代理請求"""
    try:
        client_socket.settimeout(SOCKET_TIMEOUT)
        req_bytes = b""
        while b"\r\n\r\n" not in req_bytes:
            chunk = client_socket.recv(4096)
            if not chunk:
                break
            req_bytes += chunk

        if not req_bytes:
            client_socket.close()
            return

        header_text = req_bytes.decode("latin1", errors="replace")
        lines = header_text.splitlines()
        if not lines:
            client_socket.close()
            return

        first_line = lines[0]
        parts = first_line.split()
        if len(parts) < 2:
            client_socket.close()
            return

        method = parts[0].upper()
        target = parts[1]

        if method == "CONNECT":
            if ":" in target:
                host, port_str = target.split(":", 1)
                port = int(port_str)
            else:
                host = target
                port = 443

            remote_socket = socket.create_connection((host, port), timeout=SOCKET_TIMEOUT)
            client_socket.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            forward_duplex(client_socket, remote_socket)

        elif method in ("GET", "POST", "PUT", "DELETE", "HEAD", "OPTIONS", "PATCH"):
            if target.startswith("http://"):
                url_without_scheme = target[7:]
                host_part = url_without_scheme.split("/", 1)[0]
                if ":" in host_part:
                    host, port_str = host_part.split(":", 1)
                    port = int(port_str)
                else:
                    host = host_part
                    port = 80
            else:
                host = "127.0.0.1"
                port = 80

            remote_socket = socket.create_connection((host, port), timeout=SOCKET_TIMEOUT)
            remote_socket.sendall(req_bytes)
            forward_duplex(client_socket, remote_socket)
        else:
            client_socket.close()

    except Exception:
        try:
            client_socket.close()
        except Exception:
            pass


def start_proxy_thread():
    """在背景執行緒啟動本機出站 HTTP/CONNECT 代理"""
    def _run():
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            server.bind((PROXY_HOST, PROXY_PORT))
            server.listen(128)
            print(f"🚀 [1/3] 本機出站代理伺服器已啟動於 {PROXY_HOST}:{PROXY_PORT}", flush=True)
            while True:
                client_sock, client_addr = server.accept()
                t = threading.Thread(target=handle_client, args=(client_sock, client_addr), daemon=True)
                t.start()
        except Exception as e:
            print(f"⚠️ [Proxy] 代理伺服器異常或埠口已被監聽: {e}", flush=True)

    t = threading.Thread(target=_run, daemon=True)
    t.start()


def find_gcloud_path() -> str:
    """尋找本機 gcloud 可執行檔路徑"""
    direct = shutil.which("gcloud")
    if direct:
        return direct
    candidate = Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Cloud SDK" / "google-cloud-sdk" / "bin" / "gcloud.cmd"
    if candidate.exists():
        return str(candidate)
    return "gcloud"


def is_port_listening(port: int, host: str = "127.0.0.1") -> bool:
    """檢查本地連接埠是否處於監聽狀態"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1.0)
        return s.connect_ex((host, port)) == 0


def run_gateway():
    """主守護迴圈：維持 IAP 隧道與 SSH 反向代理"""
    print("=" * 65)
    print("🌐 Buzz GCP 零成本反向代理閘道器 (Zero-Cost Gateway)")
    print(f"   專案: {PROJECT_ID} | 主機: {INSTANCE_NAME} | 區域: {INSTANCE_ZONE}")
    print(f"   本地 IAP 埠: {IAP_LOCAL_PORT} | 本地出站代理埠: {PROXY_PORT}")
    print("=" * 65)

    # 1. 啟動本機出站 HTTP 代理
    start_proxy_thread()
    time.sleep(1)

    gcloud_bin = find_gcloud_path()
    iap_proc: Optional[subprocess.Popen] = None
    reverse_ssh_proc: Optional[subprocess.Popen] = None

    while True:
        try:
            # 2. 確保 IAP 隧道執行
            if not is_port_listening(IAP_LOCAL_PORT):
                if iap_proc and iap_proc.poll() is None:
                    iap_proc.terminate()
                print(f"🔄 [2/3] 正在建立 Google IAP TCP 隧道至 {INSTANCE_NAME}:22 (本機埠 {IAP_LOCAL_PORT})...", flush=True)
                iap_cmd = [
                    gcloud_bin,
                    "compute", "start-iap-tunnel",
                    INSTANCE_NAME, "22",
                    f"--zone={INSTANCE_ZONE}",
                    f"--project={PROJECT_ID}",
                    f"--local-host-port=localhost:{IAP_LOCAL_PORT}",
                ]
                iap_proc = subprocess.Popen(
                    iap_cmd,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    **_windows_hidden_subprocess_kwargs(),
                )
                time.sleep(4)

            # 3. 確保 SSH 反向代理通道運作
            if is_port_listening(IAP_LOCAL_PORT):
                if reverse_ssh_proc is None or reverse_ssh_proc.poll() is not None:
                    print(f"🔄 [3/3] 正在建立 SSH 反向代理通道 (-R {PROXY_PORT}:127.0.0.1:{PROXY_PORT})...", flush=True)
                    ssh_cmd = [
                        "ssh",
                        "-p", str(IAP_LOCAL_PORT),
                        "-o", "BatchMode=yes",
                        "-o", "StrictHostKeyChecking=no",
                        "-o", "ServerAliveInterval=15",
                        "-o", "ServerAliveCountMax=3",
                        "-o", "ExitOnForwardFailure=yes",
                    ]
                    if DEFAULT_SSH_KEY and Path(DEFAULT_SSH_KEY).exists():
                        ssh_cmd.extend(["-i", DEFAULT_SSH_KEY])
                    ssh_cmd.extend([
                        "-N",
                        "-R", f"{PROXY_PORT}:127.0.0.1:{PROXY_PORT}",
                        "ubuntu@127.0.0.1",
                    ])
                    reverse_ssh_proc = subprocess.Popen(
                        ssh_cmd,
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        **_windows_hidden_subprocess_kwargs(),
                    )
                    time.sleep(3)
                    print(f"✅ [Ready] 零成本通道已連通！GCP 特工正借用本機寬頻連線外網。", flush=True)

            time.sleep(10)

        except KeyboardInterrupt:
            print("\n🛑 正在關閉反向代理閘道器...")
            if reverse_ssh_proc and reverse_ssh_proc.poll() is None:
                reverse_ssh_proc.terminate()
            if iap_proc and iap_proc.poll() is None:
                iap_proc.terminate()
            break
        except Exception as exc:
            print(f"⚠️ [Gateway 異常] {exc}", flush=True)
            time.sleep(5)


if __name__ == "__main__":
    run_gateway()
