"""
Buzz 統一守護與啟動管理器 (Buzz Services Launcher)
用途：
1. 靜默拉起並守護特工核心服務：
   - Pollen (550B) 守護進程
   - Sentry (安全門禁) 守護進程
   - OpenRouter 金鑰輪換守護進程
   - Gemini Thought Proxy (:8888)
   - Wax Inbox 自動整理守護進程
   - Obsidian 記憶同步守護進程
   - Honey2 企劃官守護進程
   - Proactive Trigger Orchestrator 後台微服務 (:8080)
   - Dashboard 前端預覽服務 (:4173)
2. 提供單例排重防護與 Socket 連線探測，已運行的服務絕不重複雙開。
3. 支援 --with-gui 參數：同時喚起 Buzz Desktop 桌面客戶端。
4. 支援 --open-dashboard 參數：服務就緒後自動開啟瀏覽器至 http://localhost:4173。
5. 採用 .pyw 格式與 pythonw.exe，全程零終端黑窗彈出，靜默無感。
"""

import os
import sys
import subprocess
import time
import datetime
import shutil
import socket
import webbrowser

LOG_PATH = r"C:\私人\ai agent\buzz\tools\buzz_services_launcher.log"
TOOLS_DIR = r"C:\私人\ai agent\buzz\tools"
BUZZ_DIR = r"c:\私人\ai agent\buzz"
DASHBOARD_DIR = r"c:\私人\ai agent\buzz\dashboard"
BUZZ_DESKTOP_EXE = os.path.expandvars(r"%LOCALAPPDATA%\Buzz\buzz-desktop.exe")

ORCHESTRATOR_RELEASE = r"C:\Users\user\.cargo-targets\buzz\release\proactive-trigger-orchestrator.exe"
ORCHESTRATOR_DEBUG = r"C:\Users\user\.cargo-targets\buzz\debug\proactive-trigger-orchestrator.exe"

def log(msg):
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}\n"
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass

def is_port_listening(port, host="127.0.0.1"):
    """使用原生 Socket 毫秒級檢查通訊埠是否已處於監聽狀態"""
    try:
        with socket.create_connection((host, port), timeout=0.3):
            return True
    except Exception:
        return False

def hidden_startupinfo():
    if sys.platform != "win32":
        return None
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 0  # SW_HIDE
    return si

def get_running_services():
    services = {
        "pollen": False,
        "sentry": False,
        "openrouter": False,
        "thought_proxy": False,
        "wax_inbox": False,
        "sync_obsidian": False,
        "honey2": False,
        "buzz_gui": False,
        "orchestrator": False,
        "dashboard": False
    }

    # 先以極速 Socket 檢查通訊埠
    if is_port_listening(8080):
        services["orchestrator"] = True
    if is_port_listening(4173):
        services["dashboard"] = True
    if is_port_listening(8888):
        services["thought_proxy"] = True

    ps_script = """
Get-CimInstance Win32_Process | ForEach-Object {
    $cmd = $_.CommandLine
    if ($cmd) {
        Write-Output $cmd
    }
}
"""
    try:
        flags = 0
        if sys.platform == "win32":
            flags = subprocess.CREATE_NO_WINDOW
            
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True,
            text=True,
            errors="replace",
            creationflags=flags,
            startupinfo=hidden_startupinfo()
        )
        for line in proc.stdout.splitlines():
            l = line.lower()
            if "pollen_supervisor.py" in l:
                services["pollen"] = True
            if "sentry_supervisor.py" in l:
                services["sentry"] = True
            if "openrouter_key_manager.mjs" in l:
                services["openrouter"] = True
            if "gemini-thought-proxy.mjs" in l:
                services["thought_proxy"] = True
            if "wax_inbox_processor.mjs" in l:
                services["wax_inbox"] = True
            if "sync_obsidian" in l and "main.mjs" in l:
                services["sync_obsidian"] = True
            if "honey2_supervisor.py" in l:
                services["honey2"] = True
            if "buzz-desktop.exe" in l:
                services["buzz_gui"] = True
            if "proactive-trigger-orchestrator" in l:
                services["orchestrator"] = True
            if "vite.js" in l and "preview" in l:
                services["dashboard"] = True
    except Exception as e:
        log(f"進程檢查異常: {e}")
        
    return services

def launch_daemon(cmd, cwd=None, hide_window=True):
    flags = 0
    if sys.platform == "win32" and hide_window:
        flags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
    try:
        subprocess.Popen(
            cmd,
            cwd=cwd or TOOLS_DIR,
            creationflags=flags,
            startupinfo=hidden_startupinfo() if hide_window else None,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True
        )
        return True
    except Exception as e:
        log(f"啟動進程失敗 ({cmd}): {e}")
        return False

def check_and_recover_buzz_gui():
    """
    檢查 buzz-desktop 是否正常運行。
    若發現未回應或異常的殭屍進程，則予以強制清理以確保能重新啟動。
    """
    try:
        ps_check = """
Get-Process -Name 'buzz-desktop' -ErrorAction SilentlyContinue | ForEach-Object {
    [PSCustomObject]@{
        Id = $_.Id
        Responding = $_.Responding
        HasWindow = ($_.MainWindowHandle -ne 0)
    } | ConvertTo-Json -Compress
}
"""
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_check],
            capture_output=True,
            text=True,
            errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
            startupinfo=hidden_startupinfo()
        )
        lines = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
        if not lines:
            return False

        import json
        for l in lines:
            try:
                data = json.loads(l)
                pid = data.get("Id")
                responding = data.get("Responding", True)
                if not responding:
                    log(f"⚠️ 偵測到 Buzz Desktop PID {pid} 未回應，強制清理")
                    subprocess.run(["taskkill", "/F", "/PID", str(pid)], creationflags=subprocess.CREATE_NO_WINDOW)
            except Exception:
                pass
        return True
    except Exception as e:
        log(f"檢查 buzz-desktop 狀態異常: {e}")
        return False

def launch_gui(exe_path):
    """啟動或拉起 Buzz Desktop 桌面視窗"""
    if not os.path.exists(exe_path):
        log(f"⚠️ 找不到 Buzz Desktop 執行檔: {exe_path}")
        return False
    try:
        cwd = os.path.dirname(exe_path)
        subprocess.Popen(
            [exe_path],
            cwd=cwd,
            close_fds=True
        )
        return True
    except Exception as e:
        log(f"啟動 Buzz Desktop 失敗: {e}")
        return False

def open_dashboard_in_browser():
    """等待 Port 4173 前端儀表板就緒後，在預設瀏覽器中開啟 http://localhost:4173"""
    url = "http://localhost:4173"
    # 最多等待 5 秒確認 4173 埠上線
    for _ in range(25):
        if is_port_listening(4173):
            break
        time.sleep(0.2)

    try:
        os.startfile(url)
        log("🌐 已在預設瀏覽器中開啟 http://localhost:4173")
    except Exception as e:
        try:
            webbrowser.open(url)
            log("🌐 已透過 webbrowser 模組開啟 http://localhost:4173")
        except Exception as err:
            log(f"⚠️ 開啟儀表板網頁失敗: {err}")

def sync_floorplan_cognitive_map():
    """開機或重啟時靜默自動同步 Floorplan 認知地圖至 Obsidian"""
    try:
        cmd = [sys.executable, r"C:\私人\ai agent\buzz\tools\buzz_floorplan\cli.py", "scan"]
        creationflags = 0x08000000  # CREATE_NO_WINDOW
        subprocess.run(cmd, creationflags=creationflags, startupinfo=hidden_startupinfo(), timeout=30)
        log("[Floorplan] 認知地圖開機靜態掃描與同步完成。")
    except Exception as e:
        log(f"[Floorplan] 認知地圖掃描略過: {e}")

def sync_agent_runtime_status(status):
    """將特工運行實況同步寫入 data/agents_runtime.json 供 Web UI 雙軌讀取"""
    runtime_file = r"c:\私人\ai agent\buzz\data\agents_runtime.json"
    if not os.path.exists(runtime_file):
        return
    try:
        import json
        with open(runtime_file, "r", encoding="utf-8") as f:
            agents = json.load(f)
        now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
        changed = False
        service_map = {
            "pollen": "pollen",
            "sentry": "sentry",
            "honey2": "honey2",
            "wax": "wax_inbox",
            "fizz": "thought_proxy"
        }
        for agent in agents:
            aid = agent.get("id")
            skey = service_map.get(aid)
            if skey and status.get(skey):
                agent["lastActiveAt"] = now_str
                changed = True
        if changed:
            with open(runtime_file, "w", encoding="utf-8") as f:
                json.dump(agents, f, ensure_ascii=False, indent=2)
            log("📡 已同步特工即時心跳至 data/agents_runtime.json")
    except Exception as e:
        log(f"⚠️ 同步特工心跳失敗: {e}")

def main():
    with_gui = "--with-gui" in sys.argv
    open_dashboard = "--open-dashboard" in sys.argv

    log(f"🚀 Buzz Services Launcher 啟動 (with_gui={with_gui}, open_dashboard={open_dashboard})")
    sync_floorplan_cognitive_map()
    
    # 決定 pythonw 路徑
    python_dir = os.path.dirname(sys.executable)
    pythonw_exe = os.path.join(python_dir, "pythonw.exe")
    if not os.path.exists(pythonw_exe):
        pythonw_exe = sys.executable

    node_exe = shutil.which("node") or r"C:\Program Files\nodejs\node.exe"

    status = get_running_services()
    log(f"當前運行狀態偵測: {status}")
    sync_agent_runtime_status(status)

    # 1. 特工進程生命週期 (方案 A：由 Buzz Desktop 原生唯一管理，杜絕雙胞胎衝突)
    # Pollen, Sentry, Honey2 進程由 buzz-desktop.exe 原生統一拉起並綁定原生日誌管道
    log("ℹ️ 特工生命週期 (Pollen, Sentry, Honey2) 遵循方案 A 統一由 Buzz Desktop 原生管轄，跳過外部重複拉起")

    # 3. 啟動 OpenRouter Key 輪換守護進程
    if not status["openrouter"]:
        key_mgr_script = os.path.join(TOOLS_DIR, "openrouter_key_manager.mjs")
        if os.path.exists(key_mgr_script) and os.path.exists(node_exe):
            launch_daemon([node_exe, key_mgr_script, "--daemon"])
            log("✅ 已在背景靜默拉起 OpenRouter Key 管理器")
    else:
        log("ℹ️ OpenRouter Key 管理器已在運行中，跳過重複啟動")

    # 4. 啟動 Gemini Thought Proxy (監聽 :8888)
    if not status["thought_proxy"]:
        proxy_script = os.path.join(TOOLS_DIR, "gemini-thought-proxy.mjs")
        if os.path.exists(proxy_script) and os.path.exists(node_exe):
            launch_daemon([node_exe, proxy_script])
            log("✅ 已在背景靜默拉起 Gemini Thought Proxy (:8888)")
    else:
        log("ℹ️ Gemini Thought Proxy 已在運行中，跳過重複啟動")

    # 5. 啟動 Wax Inbox 自動整理守護進程 (--watch 監控 inbox/)
    if not status["wax_inbox"]:
        wax_script = os.path.join(TOOLS_DIR, "wax_inbox_processor.mjs")
        if os.path.exists(wax_script) and os.path.exists(node_exe):
            launch_daemon([node_exe, wax_script, "--watch"])
            log("✅ 已在背景靜默拉起 Wax Inbox 自動整理守護進程 (--watch)")
    else:
        log("ℹ️ Wax Inbox 守護進程已在運行中，跳過重複啟動")

    # 6. 啟動 Obsidian 記憶同步守護進程 (--daemon 每 5 分鐘自動 Commit & Push)
    if not status["sync_obsidian"]:
        obsidian_script = r"C:\Users\user\.buzz\PLANS\sync_obsidian\main.mjs"
        obsidian_dir = r"C:\Users\user\.buzz\PLANS\sync_obsidian"
        if os.path.exists(obsidian_script) and os.path.exists(node_exe):
            launch_daemon([node_exe, obsidian_script, "--daemon"], cwd=obsidian_dir)
            log("✅ 已在背景靜默拉起 Obsidian 記憶同步守護進程 (--daemon)")
    else:
        log("ℹ️ Obsidian 記憶同步守護進程已在運行中，跳過重複啟動")

    # 7. Honey2 企劃官進程同樣遵循方案 A 統一由 Buzz Desktop 原生管轄，不從外部重複拉起
    log("ℹ️ Honey2 遵循方案 A 統一由 Buzz Desktop 原生管轄，跳過外部重複拉起")

    # 8. 啟動 Proactive Trigger Orchestrator 後台微服務 (:8080)
    if not status["orchestrator"]:
        orchestrator_bin = ORCHESTRATOR_RELEASE if os.path.exists(ORCHESTRATOR_RELEASE) else ORCHESTRATOR_DEBUG
        if os.path.exists(orchestrator_bin):
            launch_daemon(
                [orchestrator_bin, "--port", "8080", "--storage-dir", "./data/triggers"],
                cwd=BUZZ_DIR
            )
            log(f"✅ 已在背景靜默拉起 Proactive Trigger Orchestrator (:8080) [{os.path.basename(orchestrator_bin)}]")
        else:
            log("⚠️ 未找到 proactive-trigger-orchestrator.exe 執行檔")
    else:
        log("ℹ️ Proactive Trigger Orchestrator (:8080) 已在運行中，跳過重複啟動")

    # 9. 啟動 Dashboard 前端預覽服務 (:4173)
    if not status["dashboard"]:
        vite_bin = os.path.join(DASHBOARD_DIR, "node_modules", "vite", "bin", "vite.js")
        if os.path.exists(vite_bin) and os.path.exists(node_exe):
            launch_daemon(
                [node_exe, vite_bin, "preview", "--port", "4173", "--host"],
                cwd=DASHBOARD_DIR
            )
            log("✅ 已在背景靜默拉起 Dashboard 前端預覽服務 (:4173)")
        else:
            log(f"⚠️ 未找到 vite.js 執行腳本: {vite_bin}")
    else:
        log("ℹ️ Dashboard 前端預覽服務 (:4173) 已在運行中，跳過重複啟動")

    # 10. 若需要開啟 Buzz Desktop 視窗
    if with_gui:
        check_and_recover_buzz_gui()
        if launch_gui(BUZZ_DESKTOP_EXE):
            log("🖥️ 已喚起 / 啟動 Buzz Desktop 桌面客戶端視窗")
        else:
            log(f"⚠️ 無法喚起 Buzz Desktop: {BUZZ_DESKTOP_EXE}")

    # 11. 若指定開啟儀表板網頁
    if open_dashboard:
        open_dashboard_in_browser()

    log("🏁 啟動程序排查完成。\n")

if __name__ == "__main__":
    main()
