#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GCP Buzz 雲端倉庫 (buzz.mine) 每小時雙軌自動同步至 GitHub 守護腳本

功能：
1. 彙整 GCP 特工產出之每日進化提案、GitHub 研究報告與候選技能（~/.buzz/PLANS -> /opt/buzz/PLANS）。
2. 強制維護 .git/info/exclude，確保 .env、金鑰、日誌與執行期 SQLite 不會誤推至 GitHub。
3. 實施 A2 雙軌分支隔離：雲端自動提交固定寫入 origin/sync/auto，推送前經 git_dual_track_guard 安檢，
   並嘗試安全合流 origin/feature/custom-local-core 最新進度，避免直接衝突或汙染開發主線。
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
DEFAULT_SYNC_BRANCH = "sync/auto"
DEFAULT_DEV_BRANCH = "feature/custom-local-core"
BRANCH_NAME = os.environ.get("BUZZ_MINE_BRANCH", DEFAULT_SYNC_BRANCH)
DEV_BRANCH_NAME = os.environ.get("BUZZ_DEV_BRANCH", DEFAULT_DEV_BRANCH)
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


def _ensure_sync_branch() -> bool:
    """確保雲端工作區位於雙軌同步專用分支 (預設 sync/auto)，絕不直接污染開發分支"""
    head_res = _run_git(["rev-parse", "--abbrev-ref", "HEAD"], check=False)
    current = head_res.stdout.strip() if head_res.returncode == 0 else ""
    if current == BRANCH_NAME:
        return True
    checkout_res = _run_git(["checkout", "-B", BRANCH_NAME], check=False)
    if checkout_res.returncode != 0:
        print(f"❌ [buzz-mine-sync] 無法切換至同步分支 {BRANCH_NAME}: {checkout_res.stderr.strip()}")
        return False
    print(f"🔀 [buzz-mine-sync] 已切換至雙軌同步專用分支: {BRANCH_NAME}")
    return True


def _run_dual_track_guard(commit_msg: str) -> bool:
    """呼叫 git_dual_track_guard 檢查暫存區內容與 Commit 格式"""
    scripts_dir = str(BUZZ_ROOT / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    try:
        from git_dual_track_guard import check_staged  # type: ignore

        guard_res = check_staged(BUZZ_ROOT, commit_msg)
        for warn in guard_res.get("warnings", []):
            print(f"⚠️ [buzz-mine-sync] 安檢警告 [{warn['type']}] {warn['file']}: {warn['detail']}")
        if not guard_res.get("ok", True):
            print("❌ [buzz-mine-sync] git_dual_track_guard 阻擋本次提交：")
            for err in guard_res.get("blocking", []):
                print(f"   - [{err['type']}] {err['file']}: {err['detail']}")
            return False
    except Exception as exc:
        print(f"⚠️ [buzz-mine-sync] 無法載入 git_dual_track_guard，降級放行: {exc}")
    return True


def _merge_remote_branch(remote_ref: str) -> bool:
    """嘗試快轉或無衝突合入遠端分支，失敗即安全中止避免污染工作區"""
    exists = _run_git(["rev-parse", "--verify", remote_ref], check=False)
    if exists.returncode != 0:
        return True

    ff_res = _run_git(["merge", "--ff-only", remote_ref], check=False)
    if ff_res.returncode == 0:
        return True

    merge_res = _run_git(["merge", "--no-edit", remote_ref], check=False)
    if merge_res.returncode != 0:
        print(f"⚠️ [buzz-mine-sync] 合併 {remote_ref} 發生衝突，已安全中止等待人工/後台處置: {merge_res.stderr.strip()}")
        _run_git(["merge", "--abort"], check=False)
        return False
    return True


def sync_buzz_mine() -> int:
    if not (BUZZ_ROOT / ".git").exists():
        print(f"⚠️ [buzz-mine-sync] {BUZZ_ROOT} 尚未初始化 Git 倉庫，跳過本次同步。")
        return 0

    _ensure_git_exclude()
    if not _ensure_sync_branch():
        return 1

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
        if not _run_dual_track_guard(msg):
            _run_git(["reset", "HEAD"], check=False)
            return 1
        _run_git(["commit", "-m", msg], check=True)
        has_new_commit = True
        print(f"📝 [buzz-mine-sync] 已建立雲端自動提交 ({BRANCH_NAME}): {msg}")

    # 拉取遠端並依序安全合入 sync/auto 與開發分支最新進度
    fetch_res = _run_git(["fetch", REMOTE_NAME], check=False)
    if fetch_res.returncode != 0:
        print(f"⚠️ [buzz-mine-sync] fetch {REMOTE_NAME} 異常: {fetch_res.stderr.strip()}")
        return 1

    if not _merge_remote_branch(f"{REMOTE_NAME}/{BRANCH_NAME}"):
        return 1
    if DEV_BRANCH_NAME and DEV_BRANCH_NAME != BRANCH_NAME:
        if not _merge_remote_branch(f"{REMOTE_NAME}/{DEV_BRANCH_NAME}"):
            return 1

    # 檢查是否有領先遠端（尚未推送）的本地提交
    remote_sync_exists = _run_git(["rev-parse", "--verify", f"{REMOTE_NAME}/{BRANCH_NAME}"], check=False).returncode == 0
    if remote_sync_exists:
        ahead_res = _run_git(["rev-list", "--count", f"{REMOTE_NAME}/{BRANCH_NAME}..HEAD"], check=False)
        ahead_count = int(ahead_res.stdout.strip()) if ahead_res.returncode == 0 and ahead_res.stdout.strip().isdigit() else (1 if has_new_commit else 0)
    else:
        ahead_count = 1

    if ahead_count > 0:
        push_res = _run_git(["push", REMOTE_NAME, f"HEAD:refs/heads/{BRANCH_NAME}"], check=False)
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
