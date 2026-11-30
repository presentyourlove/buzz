#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
buzz-llm-gateway 統一模型網關 (Unified Model Gateway)
提供企業級請求佇列 (Token Bucket)、指數退避重試 (Exponential Backoff) 與多級降級備援 (Fallback Chain)
"""

import os
import sys
import time
import json
import random
import logging
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
import urllib.request
import urllib.error

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("buzz-llm-gateway")

PORT = int(os.environ.get("BUZZ_GATEWAY_PORT", "18080"))
MAX_RPM = int(os.environ.get("BUZZ_GATEWAY_RPM", "30"))
MAX_RETRIES = int(os.environ.get("BUZZ_GATEWAY_MAX_RETRIES", "4"))

PRIMARY_ENDPOINT = os.environ.get("BUZZ_LLM_PRIMARY", "https://openrouter.ai/api/v1")
SECONDARY_ENDPOINT = os.environ.get("BUZZ_LLM_SECONDARY", "https://generativelanguage.googleapis.com/v1beta")
LOCAL_GGUF_ENDPOINT = os.environ.get("BUZZ_LLM_GGUF", "http://127.0.0.1:11434/v1")

class TokenBucket:
    def __init__(self, rpm: int):
        self.capacity = float(rpm)
        self.tokens = float(rpm)
        self.rate = float(rpm) / 60.0
        self.last_update = time.time()
        self.lock = threading.Lock()

    def acquire(self, timeout_sec: float = 30.0) -> bool:
        start_time = time.time()
        while time.time() - start_time < timeout_sec:
            with self.lock:
                now = time.time()
                elapsed = now - self.last_update
                self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
                self.last_update = now

                if self.tokens >= 1.0:
                    self.tokens -= 1.0
                    return True
            time.sleep(0.05)
        return False

rate_limiter = TokenBucket(MAX_RPM)
metrics = {
    "requests_total": 0,
    "success_total": 0,
    "retries_total": 0,
    "fallback_total": 0,
    "circuit_state": "CLOSED",
    "consecutive_failures": 0
}
metrics_lock = threading.Lock()

def calculate_backoff(attempt: int, base_sec: float = 0.5, max_sec: float = 8.0) -> float:
    delay = min(max_sec, base_sec * (2 ** (attempt - 1)))
    jitter = delay * random.uniform(-0.2, 0.2)
    return max(0.1, delay + jitter)

class GatewayHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # 覆寫預設日誌以保持乾淨
        return

    def do_GET(self):
        if self.path in ("/healthz", "/metrics", "/"):
            with metrics_lock:
                status_payload = {
                    "status": "healthy",
                    "service": "buzz-llm-gateway",
                    "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "rpm_limit": MAX_RPM,
                    "metrics": metrics
                }
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps(status_payload, ensure_ascii=False, indent=2).encode("utf-8"))
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        if not self.path.startswith("/v1/"):
            self.send_response(404)
            self.end_headers()
            return

        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length)

        with metrics_lock:
            metrics["requests_total"] += 1

        if not rate_limiter.acquire(timeout_sec=25.0):
            self.send_response(429)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"error": "Gateway rate limit: request queue timeout"}).encode("utf-8"))
            return

        # 嘗試發送請求，具備重試與降級備援
        response_data, status_code, content_type = self.forward_with_fallback(body)

        self.send_response(status_code)
        self.send_header("Content-Type", content_type or "application/json")
        self.end_headers()
        self.wfile.write(response_data)

    def forward_with_fallback(self, body: bytes):
        auth_header = self.headers.get("Authorization", "")
        endpoints = [
            ("Primary", PRIMARY_ENDPOINT),
            ("Secondary", SECONDARY_ENDPOINT),
            ("Local-GGUF", LOCAL_GGUF_ENDPOINT)
        ]

        attempt = 0
        for tier_name, base_url in endpoints:
            target_url = f"{base_url.rstrip('/')}{self.path}"

            for retry in range(MAX_RETRIES):
                attempt += 1
                try:
                    req = urllib.request.Request(
                        target_url,
                        data=body,
                        headers={
                            "Content-Type": "application/json",
                            "Authorization": auth_header,
                            "User-Agent": "buzz-llm-gateway/1.0"
                        },
                        method="POST"
                    )

                    with urllib.request.urlopen(req, timeout=30) as resp:
                        resp_bytes = resp.read()
                        with metrics_lock:
                            metrics["success_total"] += 1
                            metrics["consecutive_failures"] = 0
                            metrics["circuit_state"] = "CLOSED"
                        return resp_bytes, resp.status, resp.headers.get("Content-Type")

                except urllib.error.HTTPError as he:
                    status_code = he.code
                    if status_code == 429 or status_code >= 500:
                        with metrics_lock:
                            metrics["retries_total"] += 1
                            metrics["consecutive_failures"] += 1
                        delay = calculate_backoff(retry + 1)
                        logger.warning(f"[{tier_name}] HTTP {status_code} 觸發退避，等待 {delay:.2f}s (重試 {retry+1}/{MAX_RETRIES})")
                        time.sleep(delay)
                        continue
                    else:
                        # 4xx 客戶端錯誤（除 429 外）不重試，直接返回
                        return he.read(), he.code, he.headers.get("Content-Type")
                except Exception as e:
                    logger.warning(f"[{tier_name}] 連線異常: {e}，準備降級或重試")
                    time.sleep(0.5)

            # 當前 tier 全部失敗，切換下一級
            with metrics_lock:
                metrics["fallback_total"] += 1
                metrics["circuit_state"] = "HALF_OPEN"
            logger.info(f"切換至下一級降級節點: {tier_name} ➔ 下一端點")

        # 所有端點均失敗，啟動最後離線安全回退
        safe_fallback = {
            "id": f"offline-mock-{int(time.time())}",
            "choices": [{
                "message": {
                    "role": "assistant",
                    "content": "【buzz-llm-gateway 離線安全模式】外部與本地端點暫時無法連線，已保護特工狀態避免崩潰。"
                },
                "finish_reason": "stop"
            }],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        }
        return json.dumps(safe_fallback).encode("utf-8"), 200, "application/json"

def run_server():
    server = HTTPServer(("0.0.0.0", PORT), GatewayHandler)
    logger.info(f"buzz-llm-gateway 啟動於 0.0.0.0:{PORT} (RPM 上限: {MAX_RPM})")
    server.serve_forever()

if __name__ == "__main__":
    run_server()
