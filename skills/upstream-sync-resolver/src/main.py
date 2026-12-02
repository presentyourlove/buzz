#!/usr/bin/env python3
"""
Upstream Sync Resolver - CLI 入口
sync/extract/resolve/version/status 子命令
"""
import sys
import os
import argparse
from pathlib import Path

# 動態加入當前目錄到 sys.path，確保模組導入正常
CURRENT_DIR = Path(__file__).parent
sys.path.insert(0, str(CURRENT_DIR))

from sync_orchestrator import UpstreamSyncOrchestrator as SyncOrchestrator, SyncConfig
from git_extractor import GitExtractor as GitHistoryExtractor
from conflict_resolver import ConflictResolver, MergeStrategy
from version_manager import VersionManager
from models import SyncStatus


def cmd_sync(args):
    """執行雙軌同步"""
    config = SyncConfig(
        upstream_repo=args.upstream,
        local_repo=args.local,
        sync_branches=args.branches.split(",") if args.branches else ["main"],
        conflict_strategy=args.strategy,
        version_policy=args.version_policy,
        auto_tag=args.auto_tag,
        backup_before_sync=args.backup,
    )
    
    orchestrator = SyncOrchestrator(config)
    result = orchestrator.sync()
    
    if result.status == SyncStatus.COMPLETED:
        print(f"✅ 同步完成: {result.message}")
        if result.version_plan:
            print(f"📦 版本升級: {result.version_plan.current_version.version} → {result.version_plan.target_version.version} ({result.version_plan.bump_type.value})")
        return 0
    else:
        print(f"❌ 同步失敗: {result.error_message}")
        return 1


def cmd_extract(args):
    """提取 Git 歷程"""
    config = SyncConfig(local_repo=args.repo)
    extractor = GitHistoryExtractor(config)
    commits = extractor.extract_commits(
        extractor.local_repo,
        branch=args.branch,
        since=args.since,
        until=args.until,
        max_count=args.max_count
    )
    
    print(f"📜 提取到 {len(commits)} 個提交")
    for c in commits[:10]:  # 只顯示前 10 個
        print(f"  {c.short_hash} | {c.author} | {c.date.strftime('%Y-%m-%d')} | {c.message[:60]}")
    if len(commits) > 10:
        print(f"  ... 還有 {len(commits) - 10} 個提交")
    return 0


def cmd_resolve(args):
    """解決衝突"""
    resolver = ConflictResolver(Path(args.repo))
    # 這裡需要先有衝突列表，簡化為演示
    print("🔧 衝突解決功能需在同步流程中調用")
    return 0


def cmd_version(args):
    """版本管理"""
    vm = VersionManager(Path(args.repo))
    
    if args.bump:
        # 獲取當前版本和提交歷史
        info = vm.get_current_version()
        config = SyncConfig(local_repo=args.repo)
        extractor = GitHistoryExtractor(config)
        commits = extractor.extract_commits(args.repo, max_count=50)
        plan = vm.calculate_bump(commits, info)
        print(f"📦 版本升級計劃: {plan.current_version.version} → {plan.target_version.version} ({plan.bump_type.value})")
        print(f"📝 原因: {plan.reason}")
    elif args.changelog:
        changelog = vm.generate_changelog()
        print(changelog)
    else:
        info = vm.get_current_version()
        print(f"📦 當前版本: {info.version}")
        print(f"   來源: {info.source or 'unknown'}")
        print(f"   最後提交: {info.commit_hash[:8] if info.commit_hash else 'unknown'}")
    return 0


def cmd_status(args):
    """查看同步狀態"""
    state_dir = Path("/opt/buzz/.upstream_sync")
    if not state_dir.exists():
        print("📭 無同步狀態記錄")
        return 0
    
    state_files = list(state_dir.glob("sync_state_*.json"))
    if not state_files:
        print("📭 無同步狀態記錄")
        return 0
    
    latest = max(state_files, key=lambda f: f.stat().st_mtime)
    import json
    with open(latest) as f:
        state = json.load(f)
    
    print(f"📊 最新同步狀態 ({latest.name})")
    print(f"   階段: {state.get('phase', 'unknown')}")
    print(f"   狀態: {state.get('status', 'unknown')}")
    print(f"   開始時間: {state.get('started_at', 'unknown')}")
    print(f"   更新時間: {state.get('updated_at', 'unknown')}")
    print(f"   本地提交: {len(state.get('local_commits', []))}")
    print(f"   上游提交: {len(state.get('upstream_commits', []))}")
    print(f"   衝突數: {len(state.get('conflicts', []))}")
    return 0


def main():
    parser = argparse.ArgumentParser(prog="upstream-sync-resolver", description="Buzz 官方雙軌無損同步與版本升級技能")
    subparsers = parser.add_subparsers(dest="command", required=True)
    
    # sync 子命令
    p_sync = subparsers.add_parser("sync", help="執行雙軌同步")
    p_sync.add_argument("--upstream", default="https://github.com/block/buzz.git", help="上游倉庫 URL")
    p_sync.add_argument("--local", default="/opt/buzz", help="本地倉庫路徑")
    p_sync.add_argument("--branches", default="main,release/*", help="同步分支 (逗號分隔)")
    p_sync.add_argument("--strategy", default="semantic_merge", choices=["semantic_merge", "manual", "upstream_wins", "local_wins"], help="衝突策略")
    p_sync.add_argument("--version-policy", default="semver", choices=["semver", "calver"], help="版本策略")
    p_sync.add_argument("--auto-tag", action="store_true", default=True, help="自動建立標籤")
    p_sync.add_argument("--backup", action="store_true", default=True, help="同步前備份")
    p_sync.set_defaults(func=cmd_sync)
    
    # extract 子命令
    p_extract = subparsers.add_parser("extract", help="提取 Git 歷程")
    p_extract.add_argument("repo", help="倉庫路徑")
    p_extract.add_argument("--branch", default="main", help="分支名稱")
    p_extract.add_argument("--since", help="起始時間 (ISO 格式)")
    p_extract.add_argument("--until", help="結束時間 (ISO 格式)")
    p_extract.add_argument("--max-count", type=int, help="最大提交數")
    p_extract.set_defaults(func=cmd_extract)
    
    # resolve 子命令
    p_resolve = subparsers.add_parser("resolve", help="解決衝突")
    p_resolve.add_argument("repo", help="倉庫路徑")
    p_resolve.set_defaults(func=cmd_resolve)
    
    # version 子命令
    p_version = subparsers.add_parser("version", help="版本管理")
    p_version.add_argument("repo", help="倉庫路徑")
    p_version.add_argument("--bump", choices=["major", "minor", "patch", "pre_release"], help="版本升級類型")
    p_version.add_argument("--changelog", action="store_true", help="生成變更日誌")
    p_version.set_defaults(func=cmd_version)
    
    # status 子命令
    p_status = subparsers.add_parser("status", help="查看同步狀態")
    p_status.set_defaults(func=cmd_status)
    
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
