#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GCP Buzz 雲端倉庫 (buzz.mine) 每小時自動同步至 GitHub 守護腳本

功能：
1. 彙整 GCP 特工產出之每日進化提案、GitHub 研究報告與候選技能（~/.buzz/PLANS -> /opt/buzz/PLANS）。
2. 強制維護 .git/info/exclude，確保 .env、金鑰、日誌與執行期 SQLite 不會誤推至 GitHub。
3. 自動偵測 PLANS/ skills/ scripts/ docs/ deploy/ 變更並 Commit、Pull Rebase 與 Push 至 origin feature/custom-local-core。
"""

import os
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

BUZZ_ROOT = Path(os.environ.get("BUZZ_ROOT", "/opt/buzz"))
DOT_BUZZ_HOME = Path(os.environ.get("BUZZ_HOME", str(Path.home() / ".buzz")))
REMOTE_NAME = os.environ.get("BUZZ_MINE_REMOTE", "origin")
BRANCH_NAME = os.environ.get("BUZZ_MINE_BRANCH", "feature/custom-local-core")
TAIPEI_TZ = timezone(timedelta(hours=8))

EXCLUDE_PATTERNS = [
    "# GCP runtime & secrets exclusions",
    "gcp_deploy/",
    "data/triggers/",
    "data/logs/",
    "data/disabled_startup_shortcuts/",
    "*.log",
    "*.err.log",
    "*.db",
    "*.db-wal",
    "*.db-shm",
    ".env",
    ".env.*",
    "tools/provider_credentials.json",
    "tools/gcp_remote_helper.py",
    "tools/pack_cloud_migration.py",
]


def _run_git(args: list[str], check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=str(BUZZ_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=check,
    )


def _ensure_git_exclude() -> None:
    exclude_path = BUZZ_ROOT / ".git" / "info" / "exclude"
    if not exclude_path.parent.exists():
        return
    existing = exclude_path.read_text(encoding="utf-8", errors="ignore") if exclude_path.exists() else ""
    lines = [line.rstrip("\r\n") for line in existing.splitlines()]
    added = False
    for pattern in EXCLUDE_PATTERNS:
        if pattern not in lines:
            lines.append(pattern)
            added = True
    if added or not exclude_path.exists():
        exclude_path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def _sync_agent_outputs_into_repo() -> int:
    """將 ~/.buzz/PLANS 內雲端新產出的報告與候選技能同步進 /opt/buzz/PLANS"""
    src_plans = DOT_BUZZ_HOME / "PLANS"
    dst_plans = BUZZ_ROOT / "PLANS"
    if not src_plans.exists() or not dst_plans.exists():
        return 0

    copied = 0
    for proposal in src_plans.glob("DAILY_EVOLUTION_PROPOSAL_*.md"):
        target = dst_plans / proposal.name
        if not target.exists() or proposal.stat().st_mtime > target.stat().st_mtime:
            shutil.copy2(proposal, target)
            copied += 1

    for subdir_name in ("REPORTS", "SKILL_CANDIDATES"):
        src_sub = src_plans / subdir_name
        dst_sub = dst_plans / subdir_name
        if not src_sub.exists():
            continue
        for item in src_sub.rglob("*"):
            if not item.is_file():
                continue
            if item.suffix in (".log", ".pyc", ".db"):
                continue
            rel = item.relative_to(src_sub)
            target = dst_sub / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists() or item.stat().st_mtime > target.stat().st_mtime:
                shutil.copy2(item, target)
                copied += 1

    # 同步特工自主激活的新技能 (.buzz/.agents/skills -> /opt/buzz/.agents/skills)
    src_agent_skills = DOT_BUZZ_HOME / ".agents" / "skills"
    dst_agent_skills = BUZZ_ROOT / ".agents" / "skills"
    if src_agent_skills.exists():
        for item in src_agent_skills.rglob("*"):
            if not item.is_file():
                continue
            if item.suffix in (".log", ".pyc", ".db") or "target" in item.parts:
                continue
            rel = item.relative_to(src_agent_skills)
            target = dst_agent_skills / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists() or item.stat().st_mtime > target.stat().st_mtime:
                shutil.copy2(item, target)
                copied += 1

    return copied


def sync_buzz_mine() -> int:
    if not (BUZZ_ROOT / ".git").exists():
        print(f"⚠️ [buzz-mine-sync] {BUZZ_ROOT} 尚未初始化 Git 倉庫，跳過本次同步。")
        return 0

    _ensure_git_exclude()
    copied = _sync_agent_outputs_into_repo()
    if copied > 0:
        print(f"📥 [buzz-mine-sync] 已從 ~/.buzz/ 彙整 {copied} 份雲端特工產出或新激活技能。")

    # 僅暫存專案安全路徑，避免誤觸 .env 或執行期資料
    stage_targets = [
        d for d in ("PLANS", "skills", ".agents/skills", "scripts", "docs", "deploy")
        if (BUZZ_ROOT / d).exists()
    ]
    if stage_targets:
        _run_git(["add", "-A", *stage_targets], check=True)

    diff_res = _run_git(["diff", "--cached", "--quiet"], check=False)
    has_new_commit = False
    if diff_res.returncode != 0:
        ts = datetime.now(TAIPEI_TZ).strftime("%Y-%m-%d %H:%M")
        msg = f"chore(gcp-sync): 自動同步雲端特工產出與代碼變更 [{ts}]"
        _run_git(["commit", "-m", msg], check=True)
        has_new_commit = True
        print(f"📝 [buzz-mine-sync] 已建立雲端自動提交: {msg}")

    # 先拉取遠端最新進度並 Rebase，確保與本機代工分支線性無衝突合流
    pull_res = _run_git(["pull", "--rebase", "--autostash", REMOTE_NAME, BRANCH_NAME], check=False)
    if pull_res.returncode != 0:
        print(f"⚠️ [buzz-mine-sync] pull --rebase 發生異常: {pull_res.stderr.strip()}")
        _run_git(["rebase", "--abort"], check=False)
        return 1

    # 檢查是否有領先遠端（尚未推送）的本地提交
    ahead_res = _run_git(["rev-list", "--count", f"{REMOTE_NAME}/{BRANCH_NAME}..HEAD"], check=False)
    ahead_count = int(ahead_res.stdout.strip()) if ahead_res.returncode == 0 and ahead_res.stdout.strip().isdigit() else (1 if has_new_commit else 0)

    if ahead_count > 0:
        push_res = _run_git(["push", REMOTE_NAME, BRANCH_NAME], check=False)
        if push_res.returncode != 0:
            print(f"❌ [buzz-mine-sync] 推送至 {REMOTE_NAME}/{BRANCH_NAME} 失敗: {push_res.stderr.strip()}")
            return 1
        print(f"🚀 [buzz-mine-sync] 已成功將 {ahead_count} 筆雲端更新推送至 GitHub {REMOTE_NAME}/{BRANCH_NAME}！")
    else:
        print(f"🟢 [buzz-mine-sync] 雲端倉庫已與 GitHub {REMOTE_NAME}/{BRANCH_NAME} 保持最新一致（無新變更）。")

    return 0


if __name__ == "__main__":
    try:
        sys.exit(sync_buzz_mine())
    except Exception as exc:
        print(f"❌ [buzz-mine-sync] 未預期異常: {exc}", file=sys.stderr)
        sys.exit(1)
