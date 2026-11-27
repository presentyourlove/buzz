#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
本機出站 HTTP/CONNECT 代理伺服器 (scripts/gcp_egress_proxy_server.py)

用途：
搭配 GCP IAP 反向通道 (-R 8888:127.0.0.1:8888)，讓無外部 IP 的 GCP VM 特工群
透過此代理伺服器借用本機寬頻連線網際網路（包含 Gemini API 與 Nostr WSS Relay）。
零額外套件依賴，純 Python 標準函式庫實作。
"""

import socket
import select
import sys
import threading
import time

HOST = "127.0.0.1"
PORT = 18888
BUFFER_SIZE = 32768
SOCKET_TIMEOUT = 60


def forward_duplex(sock1: socket.socket, sock2: socket.socket):
    """使用 select 雙向管線全雙工轉發資料流"""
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
            # HTTPS / WSS 隧道請求: CONNECT host:port HTTP/1.1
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
            # 一般 HTTP 請求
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


def run_proxy_server(host: str = HOST, port: int = PORT):
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((host, port))
    server.listen(128)
    print(f"🚀 [Local-Egress-Proxy] 本機出站代理啟動於 {host}:{port}...", flush=True)

    while True:
        try:
            client_sock, client_addr = server.accept()
            client_thread = threading.Thread(target=handle_client, args=(client_sock, client_addr), daemon=True)
            client_thread.start()
        except KeyboardInterrupt:
            break
        except Exception:
            time.sleep(0.5)


if __name__ == "__main__":
    run_proxy_server()
