"""
Upstream Sync Resolver - 總協調器
雙軌同步流程協調、狀態持久化
"""
import os
import json
import yaml
import hashlib
from pathlib import Path
from typing import List, Dict, Optional, Any, Tuple
from datetime import datetime
from dataclasses import dataclass, field, asdict
from enum import Enum

from git import Repo
from git.exc import GitCommandError, InvalidGitRepositoryError

from models import (
    GitCommit, VersionInfo, VersionBump, SyncResult,
    SyncConfig, ConflictType, ConflictSeverity, SyncStatus, Conflict
)
from git_extractor import GitExtractor as GitHistoryExtractor
from conflict_resolver import ConflictResolver, MergeStrategy, MergeResult
from version_manager import VersionManager, VersionBumpPlan, ChangelogEntry


class SyncPhase(Enum):
    """同步階段"""
    INIT = "init"
    FETCH_UPSTREAM = "fetch_upstream"
    EXTRACT_HISTORY = "extract_history"
    DETECT_CONFLICTS = "detect_conflicts"
    RESOLVE_CONFLICTS = "resolve_conflicts"
    APPLY_MERGE = "apply_merge"
    VERSION_BUMP = "version_bump"
    GENERATE_CHANGELOG = "generate_changelog"
    CREATE_TAG = "create_tag"
    PERSIST_STATE = "persist_state"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class SyncState:
    """同步狀態持久化"""
    sync_id: str
    started_at: datetime
    updated_at: datetime
    phase: SyncPhase = SyncPhase.INIT
    status: SyncStatus = SyncStatus.PENDING
    config: Optional[SyncConfig] = None
    local_commits: List[GitCommit] = field(default_factory=list)
    upstream_commits: List[GitCommit] = field(default_factory=list)
    conflicts: List[Conflict] = field(default_factory=list)
    merge_results: List[MergeResult] = field(default_factory=list)
    version_plan: Optional[VersionBumpPlan] = None
    changelog_entries: List[ChangelogEntry] = field(default_factory=list)
    error_message: str = ""
    tags_created: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "sync_id": self.sync_id,
            "started_at": self.started_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "phase": self.phase.value,
            "status": self.status.value,
            "config": self.config.to_dict() if self.config else None,
            "local_commits": [c.to_dict() for c in self.local_commits],
            "upstream_commits": [c.to_dict() for c in self.upstream_commits],
            "conflicts": [c.to_dict() for c in self.conflicts],
            "merge_results": [m.to_dict() for m in self.merge_results],
            "version_plan": self.version_plan.to_dict() if self.version_plan else None,
            "changelog_entries": [c.to_dict() for c in self.changelog_entries],
            "error_message": self.error_message,
            "tags_created": self.tags_created
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SyncState":
        return cls(
            sync_id=data["sync_id"],
            started_at=datetime.fromisoformat(data["started_at"]),
            updated_at=datetime.fromisoformat(data["updated_at"]),
            phase=SyncPhase(data["phase"]),
            status=SyncStatus(data["status"]),
            config=SyncConfig.from_dict(data["config"]) if data.get("config") else None,
            local_commits=[GitCommit.from_dict(c) for c in data.get("local_commits", [])],
            upstream_commits=[GitCommit.from_dict(c) for c in data.get("upstream_commits", [])],
            conflicts=[Conflict.from_dict(c) for c in data.get("conflicts", [])],
            merge_results=[MergeResult.from_dict(m) for m in data.get("merge_results", [])],
            version_plan=VersionBumpPlan.from_dict(data["version_plan"]) if data.get("version_plan") else None,
            changelog_entries=[ChangelogEntry.from_dict(c) for c in data.get("changelog_entries", [])],
            error_message=data.get("error_message", ""),
            tags_created=data.get("tags_created", [])
        )


class UpstreamSyncOrchestrator:
    """上游同步總協調器

    協調雙軌同步全流程：
    1. 獲取上游變更
    2. 提取本地與上游歷程
    3. 檢測並分類衝突
    4. 自動/手動解決衝突
    5. 執行三路合併
    6. 計算語義版本升級
    7. 生成變更日誌
    8. 創建標籤並持久化狀態
    """

    def __init__(
        self,
        local_repo_path: Path,
        config: Optional[SyncConfig] = None,
        state_dir: Optional[Path] = None
    ):
        self.local_repo_path = Path(local_repo_path)
        self.config = config or SyncConfig(
            upstream_repo="https://github.com/block/buzz.git",
            local_repo=str(local_repo_path)
        )
        self.state_dir = state_dir or Path("/opt/buzz/.upstream_sync")
        self.state_dir.mkdir(parents=True, exist_ok=True)

        self._local_repo: Optional[Repo] = None
        self._upstream_repo: Optional[Repo] = None

        # 初始化子組件
        self.git_extractor = GitHistoryExtractor(config=self.config)
        self.conflict_resolver = ConflictResolver(self.local_repo_path, self.config)
        self.version_manager = VersionManager(self.local_repo_path)

        # 當前同步狀態
        self._current_state: Optional[SyncState] = None

    @property
    def local_repo(self) -> Repo:
        if self._local_repo is None:
            self._local_repo = Repo(self.local_repo_path)
        return self._local_repo

    def _generate_sync_id(self) -> str:
        """生成同步 ID：時間戳 + 短哈希"""
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        short_hash = hashlib.md5(str(datetime.now()).encode()).hexdigest()[:8]
        return f"sync-{timestamp}-{short_hash}"

    def _persist_state(self) -> None:
        """持久化同步狀態到磁碟"""
        if self._current_state is None:
            return
        self._current_state.updated_at = datetime.now()
        state_file = self.state_dir / f"{self._current_state.sync_id}.json"
        with open(state_file, "w", encoding="utf-8") as f:
            json.dump(self._current_state.to_dict(), f, indent=2, ensure_ascii=False)

    def _load_latest_state(self) -> Optional[SyncState]:
        """載入最新的同步狀態"""
        state_files = list(self.state_dir.glob("*.json"))
        if not state_files:
            return None
        latest_file = max(state_files, key=lambda f: f.stat().st_mtime)
        with open(latest_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        return SyncState.from_dict(data)

    def _update_phase(self, phase: SyncPhase, status: Optional[SyncStatus] = None) -> None:
        """更新同步階段"""
        if self._current_state is None:
            return
        self._current_state.phase = phase
        if status:
            self._current_state.status = status
        self._persist_state()

    def sync(
        self,
        branches: Optional[List[str]] = None,
        strategy: MergeStrategy = MergeStrategy.SEMANTIC_MERGE,
        auto_tag: bool = True,
        backup: bool = True
    ) -> SyncResult:
        """執行完整雙軌同步流程"""
        sync_id = self._generate_sync_id()
        self._current_state = SyncState(
            sync_id=sync_id,
            started_at=datetime.now(),
            updated_at=datetime.now(),
            config=self.config
        )

        result = SyncResult(
            success=False,
            sync_id=sync_id,
            started_at=self._current_state.started_at,
            completed_at=None
        )

        try:
            # Phase 1: 獲取上游
            self._update_phase(SyncPhase.FETCH_UPSTREAM)
            self._fetch_upstream()

            # Phase 2: 提取歷程
            self._update_phase(SyncPhase.EXTRACT_HISTORY)
            self._extract_histories(branches or self.config.sync_branches)

            # Phase 3: 檢測衝突
            self._update_phase(SyncPhase.DETECT_CONFLICTS)
            self._detect_conflicts()

            # Phase 4: 解決衝突
            if self._current_state.conflicts:
                self._update_phase(SyncPhase.RESOLVE_CONFLICTS)
                self._resolve_conflicts(strategy)

            # Phase 5: 應用合併
            self._update_phase(SyncPhase.APPLY_MERGE)
            self._apply_merges()

            # Phase 6: 版本升級
            self._update_phase(SyncPhase.VERSION_BUMP)
            self._compute_version_bump()

            # Phase 7: 生成變更日誌
            self._update_phase(SyncPhase.GENERATE_CHANGELOG)
            self._generate_changelog()

            # Phase 8: 創建標籤
            if auto_tag and self._current_state.version_plan:
                self._update_phase(SyncPhase.CREATE_TAG)
                self._create_version_tag()

            # Phase 9: 持久化狀態
            self._update_phase(SyncPhase.PERSIST_STATE)
            self._persist_state()

            self._update_phase(SyncPhase.COMPLETED, SyncStatus.COMPLETED)
            result.success = True
            result.message = "雙軌同步完成"

        except Exception as e:
            self._update_phase(SyncPhase.FAILED, SyncStatus.FAILED)
            self._current_state.error_message = str(e)
            self._persist_state()
            result.success = False
            result.message = f"同步失敗: {e}"

        result.completed_at = datetime.now()
        result.conflicts_resolved = len(self._current_state.merge_results)
        result.version_bump = self._current_state.version_plan.bump_type if self._current_state.version_plan else VersionBump.NONE
        result.tags_created = self._current_state.tags_created

        return result

    def _fetch_upstream(self) -> None:
        """獲取上游倉庫變更"""
        if self.config.upstream_repo:
            # 確保上游 remote 存在
            remotes = {r.name: r.url for r in self.local_repo.remotes}
            if "upstream" not in remotes:
                self.local_repo.create_remote("upstream", self.config.upstream_repo)
            elif remotes["upstream"] != self.config.upstream_repo:
                self.local_repo.delete_remote("upstream")
                self.local_repo.create_remote("upstream", self.config.upstream_repo)

            # 拉取上游
            self.local_repo.remotes.upstream.fetch()

    def _extract_histories(self, branches: List[str]) -> None:
        """提取本地與上游的提交歷程"""
        all_local = []
        all_upstream = []

        for branch in branches:
            # 本地提交
            try:
                local_commits = self.git_extractor.extract_commits(
                    self.local_repo, branch=branch
                )
                all_local.extend(local_commits)
            except Exception:
                pass

            # 上游提交
            upstream_ref = f"upstream/{branch}"
            try:
                # 嘗試獲取上游分支
                upstream_commits = self.git_extractor.extract_commits(
                    self.local_repo, branch=upstream_ref
                )
                all_upstream.extend(upstream_commits)
            except Exception:
                # 上游分支不存在，跳過
                pass

        # 去重（按 hash）
        seen = set()
        self._current_state.local_commits = [
            c for c in all_local if not (c.hash in seen or seen.add(c.hash))
        ]
        seen.clear()
        self._current_state.upstream_commits = [
            c for c in all_upstream if not (c.hash in seen or seen.add(c.hash))
        ]

    def _detect_conflicts(self) -> None:
        """檢測本地與上游之間的衝突"""
        # 獲取本地與上游的文件變更
        local_files = set()
        upstream_files = set()

        for commit in self._current_state.local_commits:
            local_files.update(commit.files_changed)
        for commit in self._current_state.upstream_commits:
            upstream_files.update(commit.files_changed)

        # 找出雙方都修改的文件
        common_files = local_files & upstream_files

        for file_path in common_files:
            # 檢查是否為版本文件
            if self._is_version_file(file_path):
                conflict = SyncConflict(
                    type=ConflictType.SEMANTIC,
                    severity=ConflictSeverity.LOW,
                    file_path=file_path,
                    local_content=self._get_file_content(file_path),
                    upstream_content=self._get_upstream_file_content(file_path),
                    base_content=self._get_base_content(file_path)
                )
            elif file_path.endswith((".toml", ".json", ".lock")):
                conflict = SyncConflict(
                    type=ConflictType.DEPENDENCY,
                    severity=ConflictSeverity.MEDIUM,
                    file_path=file_path,
                    local_content=self._get_file_content(file_path),
                    upstream_content=self._get_upstream_file_content(file_path),
                    base_content=self._get_base_content(file_path)
                )
            else:
                conflict = SyncConflict(
                    type=ConflictType.CONTENT,
                    severity=ConflictSeverity.MEDIUM,
                    file_path=file_path,
                    local_content=self._get_file_content(file_path),
                    upstream_content=self._get_upstream_file_content(file_path),
                    base_content=self._get_base_content(file_path)
                )
            self._current_state.conflicts.append(conflict)

    def _is_version_file(self, file_path: str) -> bool:
        """判斷是否為版本相關文件"""
        version_files = [
            "Cargo.toml", "package.json", "pyproject.toml",
            "version.txt", "VERSION", "__version__.py"
        ]
        return any(file_path.endswith(v) or file_path == v for v in version_files)

    def _get_file_content(self, file_path: str) -> str:
        """獲取本地文件內容"""
        full_path = self.local_repo_path / file_path
        if full_path.exists():
            return full_path.read_text(encoding="utf-8")
        return ""

    def _get_upstream_file_content(self, file_path: str) -> str:
        """獲取上游文件內容"""
        try:
            return self.local_repo.git.show(f"upstream/main:{file_path}")
        except Exception:
            return ""

    def _get_base_content(self, file_path: str) -> str:
        """獲取基礎版本內容（最近公共祖先）"""
        try:
            merge_base = self.local_repo.git.merge_base("HEAD", "upstream/main")
            return self.local_repo.git.show(f"{merge_base}:{file_path}")
        except Exception:
            return ""

    def _resolve_conflicts(self, strategy: MergeStrategy) -> None:
        """解決衝突"""
        merge_results = self.conflict_resolver.resolve_conflicts(
            self._current_state.conflicts,
            strategy=strategy
        )
        self._current_state.merge_results = merge_results

    def _apply_merges(self) -> None:
        """應用合併結果到工作區"""
        for merge_result in self._current_state.merge_results:
            if merge_result.success and merge_result.resolved_content:
                file_path = self.local_repo_path / merge_result.conflicts[0].file_path if merge_result.conflicts else None
                if file_path:
                    file_path.write_text(merge_result.resolved_content, encoding="utf-8")

    def _compute_version_bump(self) -> None:
        """計算版本升級"""
        # 使用本地提交與上游提交的差異來計算
        local_hashes = {c.hash for c in self._current_state.local_commits}
        upstream_hashes = {c.hash for c in self._current_state.upstream_commits}

        # 新增的上游提交（本地沒有）
        new_upstream_commits = [
            c for c in self._current_state.upstream_commits
            if c.hash not in local_hashes
        ]

        # 本地獨有提交
        local_only_commits = [
            c for c in self._current_state.local_commits
            if c.hash not in upstream_hashes
        ]

        all_relevant = new_upstream_commits + local_only_commits

        if all_relevant:
            version_plan = self.version_manager.compute_version_bump(all_relevant)
            self._current_state.version_plan = version_plan

    def _generate_changelog(self) -> None:
        """生成變更日誌"""
        if self._current_state.version_plan:
            entries = self.version_manager.generate_changelog(
                self._current_state.version_plan,
                include_commits=True
            )
            self._current_state.changelog_entries = entries

    def _create_version_tag(self) -> None:
        """創建版本標籤"""
        if self._current_state.version_plan:
            target_version = self._current_state.version_plan.target_version
            tag_name = f"v{target_version.to_string()}"
            try:
                self.local_repo.create_tag(tag_name, message=f"Release {tag_name}")
                self._current_state.tags_created.append(tag_name)
            except GitCommandError:
                pass  # 標籤可能已存在

    def get_status(self) -> Dict[str, Any]:
        """獲取同步狀態摘要"""
        state = self._current_state or self._load_latest_state()
        if state is None:
            return {"status": "no_sync_recorded"}

        return {
            "sync_id": state.sync_id,
            "phase": state.phase.value,
            "status": state.status.value,
            "started_at": state.started_at.isoformat(),
            "updated_at": state.updated_at.isoformat(),
            "local_commits_count": len(state.local_commits),
            "upstream_commits_count": len(state.upstream_commits),
            "conflicts_count": len(state.conflicts),
            "resolved_conflicts": len(state.merge_results),
            "version_bump": state.version_plan.bump_type.value if state.version_plan else "none",
            "tags_created": state.tags_created,
            "error_message": state.error_message
        }

    def get_conflicts(self) -> List[Dict[str, Any]]:
        """獲取衝突詳情"""
        state = self._current_state or self._load_latest_state()
        if state is None:
            return []
        return [c.to_dict() for c in state.conflicts]

    def get_history(self, limit: int = 50) -> List[Dict[str, Any]]:
        """獲取同步歷程"""
        state_files = sorted(
            self.state_dir.glob("sync-*.json"),
            key=lambda f: f.stat().st_mtime,
            reverse=True
        )
        history = []
        for f in state_files[:limit]:
            with open(f, "r", encoding="utf-8") as fp:
                data = json.load(fp)
            history.append({
                "sync_id": data["sync_id"],
                "started_at": data["started_at"],
                "status": data["status"],
                "phase": data["phase"],
                "local_commits": len(data.get("local_commits", [])),
                "upstream_commits": len(data.get("upstream_commits", [])),
                "conflicts": len(data.get("conflicts", [])),
                "tags_created": data.get("tags_created", [])
            })
        return history


def main():
    """CLI 入口測試"""
    import sys
    if len(sys.argv) < 2:
        print("Usage: python -m src.sync_orchestrator <command>")
        return

    orchestrator = UpstreamSyncOrchestrator(Path("/opt/buzz"))

    if sys.argv[1] == "status":
        print(json.dumps(orchestrator.get_status(), indent=2, ensure_ascii=False))
    elif sys.argv[1] == "conflicts":
        print(json.dumps(orchestrator.get_conflicts(), indent=2, ensure_ascii=False))
    elif sys.argv[1] == "history":
        print(json.dumps(orchestrator.get_history(), indent=2, ensure_ascii=False))
    else:
        print(f"Unknown command: {sys.argv[1]}")


if __name__ == "__main__":
    main()
