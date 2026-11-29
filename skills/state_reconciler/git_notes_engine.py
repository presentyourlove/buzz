"""
Git Notes Engine for State Reconciliation
封裝 refs/buzz/state/* 命名空間之 Git Notes 讀寫操作
"""

import subprocess
import json
import os
import time
import threading
from typing import Dict, Any, Optional, List

NOTES_REF = "refs/buzz/state"
_GIT_LOCK = threading.Lock()

class GitNotesStateEngine:
    def __init__(self, repo_root: Optional[str] = None):
        self.repo_root = repo_root or self._find_repo_root()
        self._head_commit_cache = None
        self._head_commit_cache_time = 0
        self._states_cache = None

    def _find_repo_root(self) -> str:
        cur = os.path.abspath(os.path.dirname(__file__))
        while cur and cur != os.path.dirname(cur):
            if os.path.exists(os.path.join(cur, ".git")):
                return cur
            cur = os.path.dirname(cur)
        return os.getcwd()

    def _get_head_commit(self) -> str:
        now = time.time()
        if self._head_commit_cache and (now - self._head_commit_cache_time < 5.0):
            return self._head_commit_cache
        cmd = ["git", "rev-parse", "HEAD"]
        res = subprocess.run(cmd, cwd=self.repo_root, capture_output=True, text=True, check=True)
        self._head_commit_cache = res.stdout.strip()
        self._head_commit_cache_time = now
        return self._head_commit_cache

    def set_task_state(self, task_id: str, status: str, assignee: str, title: str, evidence: str = "", priority: str = "P1") -> Dict[str, Any]:
        """原子寫入任務狀態元資料至 Git Notes（具備鎖防護、快取加速與退避重試）"""
        state_record = {
            "task_id": str(task_id).strip(),
            "title": title.strip(),
            "status": status.strip(),
            "assignee": assignee.strip(),
            "evidence": evidence.strip(),
            "priority": priority.strip(),
            "updated_at": int(time.time()),
        }

        with _GIT_LOCK:
            # 讀取現有狀態表（優先讀取記憶體快取）
            if self._states_cache is None:
                self._states_cache = self.get_all_states()
            self._states_cache[str(task_id).strip()] = state_record

            payload = json.dumps(self._states_cache, indent=2, ensure_ascii=False)
            head_commit = self._get_head_commit()

            # 帶重試寫入
            for attempt in range(5):
                cmd = ["git", f"--git-dir={os.path.join(self.repo_root, '.git')}", "notes", f"--ref={NOTES_REF}", "add", "-f", "-m", payload, head_commit]
                res = subprocess.run(cmd, cwd=self.repo_root, capture_output=True, text=True)
                if res.returncode == 0:
                    break
                time.sleep(0.05 * (attempt + 1))

        return state_record

    def get_all_states(self) -> Dict[str, Dict[str, Any]]:
        """從 Git Notes 讀取所有任務權威狀態"""
        try:
            head_commit = self._get_head_commit()
            cmd = ["git", f"--git-dir={os.path.join(self.repo_root, '.git')}", "notes", f"--ref={NOTES_REF}", "show", head_commit]
            res = subprocess.run(cmd, cwd=self.repo_root, capture_output=True, text=True)
            if res.returncode == 0 and res.stdout.strip():
                return json.loads(res.stdout)
        except Exception:
            pass

        # 若目前 commit 尚未附加 Notes，嘗試向前回溯尋找最近的 Note
        try:
            cmd = ["git", f"--git-dir={os.path.join(self.repo_root, '.git')}", "log", "-n", "20", "--format=%H"]
            res = subprocess.run(cmd, cwd=self.repo_root, capture_output=True, text=True)
            for c in res.stdout.splitlines():
                c = c.strip()
                if not c:
                    continue
                cmd_show = ["git", f"--git-dir={os.path.join(self.repo_root, '.git')}", "notes", f"--ref={NOTES_REF}", "show", c]
                res_show = subprocess.run(cmd_show, cwd=self.repo_root, capture_output=True, text=True)
                if res_show.returncode == 0 and res_show.stdout.strip():
                    return json.loads(res_show.stdout)
        except Exception:
            pass

        return {}
