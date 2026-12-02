#!/usr/bin/env python3
"""
Upstream Sync Resolver - 單元測試套件
"""
import sys
import os
import tempfile
import shutil
from pathlib import Path
from datetime import datetime

# 動態加入測試目錄上層的 src 到 sys.path
TEST_DIR = Path(__file__).parent
SRC_DIR = TEST_DIR.parent / "src"
sys.path.insert(0, str(SRC_DIR))

from models import (
    ConflictType, ConflictSeverity, SyncStatus, VersionBump,
    GitCommit, Conflict, SyncConfig, VersionInfo,
)
from version_manager import VersionBumpPlan as VersionPlan, ChangelogEntry
from conflict_resolver import MergeResult, MergeStrategy
from git_extractor import GitExtractor as GitHistoryExtractor
from conflict_resolver import ConflictResolver, MergeStrategy
from version_manager import VersionManager
from sync_orchestrator import UpstreamSyncOrchestrator as SyncOrchestrator, SyncPhase, SyncState


def test_models_serialization():
    """測試模型序列化"""
    print("📦 測試模型序列化...")
    
    # GitCommit
    commit = GitCommit(
        hash="a" * 40,
        short_hash="a" * 8,
        author="Test Author",
        email="test@example.com",
        date=datetime.now(),
        message="Test commit",
        parents=["b" * 40],
        files_changed=["file1.py", "file2.py"],
        insertions=10,
        deletions=5
    )
    data = commit.to_dict()
    assert data["hash"] == "a" * 40
    assert data["author"] == "Test Author"
    print("  ✅ GitCommit 序列化正常")
    
    # Conflict
    conflict = Conflict(
        id="test-conflict-1",
        type=ConflictType.TEXTUAL,
        severity=ConflictSeverity.MEDIUM,
        file_path="test.py",
        upstream_content="print('upstream')",
        local_content="print('local')",
        base_content="print('base')",
        line_start=10,
        line_end=15
    )
    data = conflict.to_dict()
    assert data["type"] == "textual"
    assert data["severity"] == "medium"
    print("  ✅ Conflict 序列化正常")
    
    # SyncConfig
    config = SyncConfig(
        upstream_repo="https://github.com/test/repo.git",
        local_repo="/tmp/test",
        sync_branches=["main", "dev"],
        conflict_strategy="semantic_merge",
        version_policy="semver",
        auto_tag=True,
        backup_before_sync=True
    )
    data = config.to_dict()
    assert data["upstream_repo"] == "https://github.com/test/repo.git"
    print("  ✅ SyncConfig 序列化正常")
    
    # VersionInfo
    version = VersionInfo(
        version="1.2.3",
        major=1,
        minor=2,
        patch=3,
        pre_release=None,
        build_metadata=None
    )
    data = version.to_dict()
    assert data["version"] == "1.2.3"
    assert data["major"] == 1
    assert data["minor"] == 2
    assert data["patch"] == 3
    print("  ✅ VersionInfo 序列化正常")
    
    print("  ✅ 所有模型序列化測試通過")


def test_git_extractor():
    """測試 Git 歷程提煉器"""
    print("🔍 測試 GitHistoryExtractor...")
    
    # 使用當前倉庫測試
    config = SyncConfig(local_repo="/opt/buzz")
    extractor = GitHistoryExtractor(config)
    
    # 測試提取提交
    commits = extractor.extract_commits(extractor.local_repo, branch="sync/auto", max_count=5)
    assert len(commits) > 0
    assert all(isinstance(c, GitCommit) for c in commits)
    print(f"  ✅ 提取到 {len(commits)} 個提交")
    
    # 測試分支列表
    branches = extractor.extract_branches(extractor.local_repo)
    branch_names = [b.name for b in branches]
    assert "sync/auto" in branch_names
    print(f"  ✅ 分支列表: {branch_names[:5]}...")
    
    # 測試標籤
    tags = extractor.extract_tags(extractor.local_repo)
    print(f"  ✅ 標籤數量: {len(tags)}")
    
    # 測試作者統計
    authors = extractor.extract_authors(extractor.local_repo, max_count=100)
    assert len(authors) > 0
    print(f"  ✅ 作者統計: {len(authors)} 位貢獻者")
    
    print("  ✅ GitHistoryExtractor 測試通過")


def test_version_manager():
    """測試版本管理器"""
    print("📦 測試 VersionManager...")
    
    vm = VersionManager(Path("/opt/buzz"))
    
    # 測試獲取當前版本
    info = vm.get_current_version()
    assert isinstance(info, VersionInfo)
    print(f"  ✅ 當前版本: {info.version}")
    
    from models import GitCommit
    from datetime import datetime
    
    # 測試版本升級計劃 - patch
    test_commits_patch = [GitCommit(hash="abc123", short_hash="abc123", author="Test", email="test@test.com", date=datetime.now(), message="fix: test fix", files_changed=["test.py"])]
    plan = vm.calculate_bump(test_commits_patch, info)
    assert plan.bump_type == VersionBump.PATCH
    assert plan.target_version.patch == info.patch + 1
    print(f"  ✅ Patch 升級: {plan.current_version.version} → {plan.target_version.version}")
    
    # 測試版本升級計劃 - minor
    test_commits_minor = [GitCommit(hash="abc123", short_hash="abc123", author="Test", email="test@test.com", date=datetime.now(), message="feat: new feature", files_changed=["test.py"])]
    plan = vm.calculate_bump(test_commits_minor, info)
    assert plan.bump_type == VersionBump.MINOR
    assert plan.target_version.minor == info.minor + 1
    assert plan.target_version.patch == 0
    print(f"  ✅ Minor 升級: {plan.current_version.version} → {plan.target_version.version}")
    
    # 測試版本升級計劃 - major
    test_commits_major = [GitCommit(hash="abc123", short_hash="abc123", author="Test", email="test@test.com", date=datetime.now(), message="BREAKING CHANGE: major change", files_changed=["test.py"])]
    plan = vm.calculate_bump(test_commits_major, info)
    assert plan.bump_type == VersionBump.MAJOR
    assert plan.target_version.major == info.major + 1
    assert plan.target_version.minor == 0
    assert plan.target_version.patch == 0
    print(f"  ✅ Major 升級: {plan.current_version.version} → {plan.target_version.version}")
    
    # 測試生成變更日誌
    from models import GitCommit
    test_commits = [GitCommit(hash="abc123", short_hash="abc123", author="Test", email="test@test.com", date=datetime.now(), message="fix: test fix", files_changed=["test.py"])]
    changelog = vm.generate_changelog(test_commits, info)
    assert isinstance(changelog, ChangelogEntry)
    print(f"  ✅ 變更日誌生成正常 (包含 {len(changelog.fixes)} 個修復)")
    
    print("  ✅ VersionManager 測試通過")


def test_conflict_resolver():
    """測試衝突解決器"""
    print("🔧 測試 ConflictResolver...")
    
    # 建立臨時 git 倉庫測試
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_path = Path(tmpdir)
        os.chdir(repo_path)
        
        # 初始化 git 倉庫
        os.system("git init -q")
        os.system("git config user.email 'test@test.com'")
        os.system("git config user.name 'Test'")
        
        # 建立初始檔案
        (repo_path / "test.txt").write_text("base content\n")
        os.system("git add test.txt && git commit -m 'initial' -q")
        
        # 建立分支並修改
        os.system("git checkout -b feature -q")
        (repo_path / "test.txt").write_text("local content\n")
        os.system("git add test.txt && git commit -m 'local change' -q")
        
        os.system("git checkout main -q")
        (repo_path / "test.txt").write_text("upstream content\n")
        os.system("git add test.txt && git commit -m 'upstream change' -q")
        
        # 嘗試合併產生衝突
        resolver = ConflictResolver(repo_path)
        
        # 測試三路合併策略
        from models import Conflict, ConflictType, ConflictSeverity
        conflict = Conflict(
            id="test-conflict-1",
            type=ConflictType.TEXTUAL,
            severity=ConflictSeverity.MEDIUM,
            file_path="test.txt",
            upstream_content="upstream content\n",
            local_content="local content\n",
            base_content="base content\n",
            line_start=1,
            line_end=1
        )
        
        results = resolver.resolve_conflicts([conflict], MergeStrategy.THREE_WAY)
        assert len(results) == 1
        print(f"  ✅ 三路合併: 成功={results[0].success}, 策略={results[0].strategy_used.value}")
        
        # 測試語義合併策略
        results = resolver.resolve_conflicts([conflict], MergeStrategy.SEMANTIC_MERGE)
        assert len(results) == 1
        print(f"  ✅ 語義合併: 成功={results[0].success}, 策略={results[0].strategy_used.value}")
    
    print("  ✅ ConflictResolver 測試通過")


def test_sync_orchestrator():
    """測試同步協調器"""
    print("🔄 測試 SyncOrchestrator...")
    
    config = SyncConfig(
        upstream_repo="https://github.com/block/buzz.git",
        local_repo="/opt/buzz",
        sync_branches=["main"],
        conflict_strategy="semantic_merge",
        version_policy="semver",
        auto_tag=False,
        backup_before_sync=False
    )
    
    orchestrator = SyncOrchestrator(local_repo_path="/opt/buzz", config=config)
    
    # 測試初始化
    assert orchestrator.config == config
    assert orchestrator.state_dir.exists()
    print("  ✅ 協調器初始化正常")
    
    # 測試狀態持久化
    state = SyncState(
        sync_id="test-123",
        started_at=datetime.now(),
        updated_at=datetime.now(),
        phase=SyncPhase.INIT,
        status=SyncStatus.PENDING,
        config=config
    )
    
    orchestrator._current_state = state
    orchestrator._persist_state()
    print("  ✅ 狀態持久化正常")
    
    # 測試載入狀態
    loaded = orchestrator._load_latest_state()
    assert loaded is not None
    assert loaded.sync_id == "test-123"
    print("  ✅ 狀態載入正常")
    
    print("  ✅ SyncOrchestrator 測試通過")


def test_cli_interface():
    """測試 CLI 介面"""
    print("📋 測試 CLI 介面...")
    
    import subprocess
    
    # 測試 help
    result = subprocess.run(
        [sys.executable, str(SRC_DIR / "main.py"), "--help"],
        capture_output=True, text=True, cwd=str(SRC_DIR.parent)
    )
    assert result.returncode == 0
    assert "upstream-sync-resolver" in result.stdout
    print("  ✅ --help 輸出正常")
    
    # 測試 sync --help
    result = subprocess.run(
        [sys.executable, str(SRC_DIR / "main.py"), "sync", "--help"],
        capture_output=True, text=True, cwd=str(SRC_DIR.parent)
    )
    assert result.returncode == 0
    assert "sync" in result.stdout
    print("  ✅ sync --help 輸出正常")
    
    # 測試 status（無狀態時）
    result = subprocess.run(
        [sys.executable, str(SRC_DIR / "main.py"), "status"],
        capture_output=True, text=True, cwd=str(SRC_DIR.parent)
    )
    assert result.returncode == 0
    print("  ✅ status 指令正常")
    
    # 測試 version
    result = subprocess.run(
        [sys.executable, str(SRC_DIR / "main.py"), "version", "/opt/buzz"],
        capture_output=True, text=True, cwd=str(SRC_DIR.parent)
    )
    assert result.returncode == 0
    assert "當前版本" in result.stdout
    print("  ✅ version 指令正常")
    
    # 測試 extract
    result = subprocess.run(
        [sys.executable, str(SRC_DIR / "main.py"), "extract", "/opt/buzz", "--max-count", "3"],
        capture_output=True, text=True, cwd=str(SRC_DIR.parent)
    )
    assert result.returncode == 0
    assert "提取到" in result.stdout
    print("  ✅ extract 指令正常")
    
    print("  ✅ CLI 介面測試通過")


def main():
    """主測試入口"""
    print("=" * 60)
    print("upstream-sync-resolver 單元測試套件")
    print("=" * 60)
    
    try:
        test_models_serialization()
        test_git_extractor()
        test_version_manager()
        test_conflict_resolver()
        test_sync_orchestrator()
        test_cli_interface()
        
        print("=" * 60)
        print("測試結果: 6 通過, 0 失敗")
        print("=" * 60)
        return 0
    except Exception as e:
        print(f"❌ 測試失敗: {e}")
        import traceback
        traceback.print_exc()
        print("=" * 60)
        print("測試結果: 0 通過, 1 失敗")
        print("=" * 60)
        return 1


if __name__ == "__main__":
    sys.exit(main())
