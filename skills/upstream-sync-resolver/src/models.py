"""
Upstream Sync Resolver - 共享資料結構
Git 歷程提煉、衝突自癒、版本語義化的核心模型
"""
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Optional, Any
from datetime import datetime
from enum import Enum
from pathlib import Path
import json


class ConflictType(Enum):
    """衝突類型"""
    SEMANTIC = "semantic"          # 語義衝突（API 變更、介面變更）
    TEXTUAL = "textual"            # 純文本衝突（空白、格式）
    STRUCTURAL = "structural"      # 結構衝突（檔案移動、重命名）
    DEPENDENCY = "dependency"      # 依賴衝突（Cargo.toml、package.json）
    CONFIGURATION = "configuration" # 配置衝突


class ConflictSeverity(Enum):
    """衝突嚴重程度"""
    LOW = "low"                    # 可自動解決
    MEDIUM = "medium"              # 建議人工審核
    HIGH = "high"                  # 必須人工介入
    CRITICAL = "critical"          # 阻塞性衝突


class SyncStatus(Enum):
    """同步狀態"""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    CONFLICT = "conflict"


class VersionBump(Enum):
    """版本升級類型"""
    MAJOR = "major"
    MINOR = "minor"
    PATCH = "patch"
    PRE_RELEASE = "pre_release"
    NONE = "none"


@dataclass
class GitCommit:
    """Git 提交信息"""
    hash: str
    short_hash: str
    author: str
    email: str
    date: datetime
    message: str
    parents: List[str] = field(default_factory=list)
    files_changed: List[str] = field(default_factory=list)
    insertions: int = 0
    deletions: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "hash": self.hash,
            "short_hash": self.short_hash,
            "author": self.author,
            "email": self.email,
            "date": self.date.isoformat(),
            "message": self.message,
            "parents": self.parents,
            "files_changed": self.files_changed,
            "insertions": self.insertions,
            "deletions": self.deletions,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "GitCommit":
        return cls(
            hash=data["hash"],
            short_hash=data["short_hash"],
            author=data["author"],
            email=data["email"],
            date=datetime.fromisoformat(data["date"]),
            message=data["message"],
            parents=data.get("parents", []),
            files_changed=data.get("files_changed", []),
            insertions=data.get("insertions", 0),
            deletions=data.get("deletions", 0),
        )


@dataclass
class GitBranch:
    """Git 分支信息"""
    name: str
    commit_hash: str
    short_hash: str = ""
    is_remote: bool = False
    upstream: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "commit_hash": self.commit_hash,
            "short_hash": self.short_hash,
            "is_remote": self.is_remote,
            "upstream": self.upstream,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "GitBranch":
        return cls(
            name=data["name"],
            commit_hash=data["commit_hash"],
            short_hash=data.get("short_hash", ""),
            is_remote=data.get("is_remote", False),
            upstream=data.get("upstream"),
        )


@dataclass
class GitTag:
    """Git 標籤信息"""
    name: str
    commit_hash: str
    short_hash: str = ""
    tagger_name: str = ""
    tagger_email: str = ""
    tag_date: Optional[datetime] = None
    message: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "commit_hash": self.commit_hash,
            "short_hash": self.short_hash,
            "tagger_name": self.tagger_name,
            "tagger_email": self.tagger_email,
            "tag_date": self.tag_date.isoformat() if self.tag_date else None,
            "message": self.message,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "GitTag":
        return cls(
            name=data["name"],
            commit_hash=data["commit_hash"],
            short_hash=data.get("short_hash", ""),
            tagger_name=data.get("tagger_name", ""),
            tagger_email=data.get("tagger_email", ""),
            tag_date=datetime.fromisoformat(data["tag_date"]) if data.get("tag_date") else None,
            message=data.get("message"),
        )
    deletions: int = 0
    
    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d['date'] = self.date.isoformat()
        return d
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'GitCommit':
        data = data.copy()
        data['date'] = datetime.fromisoformat(data['date'])
        return cls(**data)


@dataclass
class GitBranch:
    """Git 分支信息"""
    name: str
    commit_hash: str
    short_hash: str
    upstream: Optional[str] = None
    is_remote: bool = False
    last_commit_date: Optional[datetime] = None
    
    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        if self.last_commit_date:
            d['last_commit_date'] = self.last_commit_date.isoformat()
        return d
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'GitBranch':
        data = data.copy()
        if data.get('last_commit_date'):
            data['last_commit_date'] = datetime.fromisoformat(data['last_commit_date'])
        return cls(**data)


@dataclass
class GitTag:
    """Git 標籤信息"""
    name: str
    commit_hash: str
    short_hash: str
    tagger_name: str = ""
    tagger_email: str = ""
    tag_date: Optional[datetime] = None
    message: str = ""
    
    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        if self.tag_date:
            d['tag_date'] = self.tag_date.isoformat()
        return d
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'GitTag':
        data = data.copy()
        if data.get('tag_date'):
            data['tag_date'] = datetime.fromisoformat(data['tag_date'])
        return cls(**data)


@dataclass
class Conflict:
    """衝突信息"""
    id: str
    type: ConflictType
    severity: ConflictSeverity
    file_path: str
    upstream_content: str
    local_content: str
    base_content: Optional[str] = None
    description: str = ""
    suggested_resolution: Optional[str] = None
    auto_resolvable: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)
    line_start: Optional[int] = None
    line_end: Optional[int] = None
    
    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d['type'] = self.type.value
        d['severity'] = self.severity.value
        return d
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Conflict':
        data = data.copy()
        data['type'] = ConflictType(data['type'])
        data['severity'] = ConflictSeverity(data['severity'])
        return cls(**data)


@dataclass
class SyncResult:
    """同步結果"""
    status: SyncStatus
    upstream_commits: List[GitCommit] = field(default_factory=list)
    local_commits: List[GitCommit] = field(default_factory=list)
    conflicts: List[Conflict] = field(default_factory=list)
    merged_commits: List[GitCommit] = field(default_factory=list)
    version_bump: VersionBump = VersionBump.NONE
    new_version: Optional[str] = None
    previous_version: Optional[str] = None
    error_message: Optional[str] = None
    duration_ms: int = 0
    timestamp: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d['status'] = self.status.value
        d['version_bump'] = self.version_bump.value
        d['upstream_commits'] = [c.to_dict() for c in self.upstream_commits]
        d['local_commits'] = [c.to_dict() for c in self.local_commits]
        d['conflicts'] = [c.to_dict() for c in self.conflicts]
        d['merged_commits'] = [c.to_dict() for c in self.merged_commits]
        d['timestamp'] = self.timestamp.isoformat()
        return d
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'SyncResult':
        data = data.copy()
        data['status'] = SyncStatus(data['status'])
        data['version_bump'] = VersionBump(data['version_bump'])
        data['upstream_commits'] = [GitCommit.from_dict(c) for c in data['upstream_commits']]
        data['local_commits'] = [GitCommit.from_dict(c) for c in data['local_commits']]
        data['conflicts'] = [Conflict.from_dict(c) for c in data['conflicts']]
        data['merged_commits'] = [GitCommit.from_dict(c) for c in data['merged_commits']]
        data['timestamp'] = datetime.fromisoformat(data['timestamp'])
        return cls(**data)


@dataclass
class VersionInfo:
    """版本信息"""
    version: str
    major: int
    minor: int
    patch: int
    pre_release: Optional[str] = None
    build_metadata: Optional[str] = None
    commit_hash: Optional[str] = None
    tag_name: Optional[str] = None
    date: Optional[datetime] = None
    source: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        if self.date:
            d['date'] = self.date.isoformat()
        return d
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'VersionInfo':
        data = data.copy()
        if data.get('date'):
            data['date'] = datetime.fromisoformat(data['date'])
        return cls(**data)
    
    def __str__(self) -> str:
        parts = [f"{self.major}.{self.minor}.{self.patch}"]
        if self.pre_release:
            parts.append(f"-{self.pre_release}")
        if self.build_metadata:
            parts.append(f"+{self.build_metadata}")
        return "".join(parts)
    
    def bump(self, bump_type: VersionBump) -> 'VersionInfo':
        """生成新版本"""
        if bump_type == VersionBump.MAJOR:
            return VersionInfo(
                version="", major=self.major + 1, minor=0, patch=0,
                commit_hash=self.commit_hash
            )
        elif bump_type == VersionBump.MINOR:
            return VersionInfo(
                version="", major=self.major, minor=self.minor + 1, patch=0,
                commit_hash=self.commit_hash
            )
        elif bump_type == VersionBump.PATCH:
            return VersionInfo(
                version="", major=self.major, minor=self.minor, patch=self.patch + 1,
                commit_hash=self.commit_hash
            )
        elif bump_type == VersionBump.PRE_RELEASE:
            return VersionInfo(
                version="", major=self.major, minor=self.minor, patch=self.patch,
                pre_release="rc.1", commit_hash=self.commit_hash
            )
        return VersionInfo(version="", major=self.major, minor=self.minor, patch=self.patch,
                          commit_hash=self.commit_hash)


@dataclass
class SyncConfig:
    """同步配置"""
    upstream_repo: str = "https://github.com/block/buzz.git"
    local_repo: str = "/opt/buzz"
    sync_branches: List[str] = field(default_factory=lambda: ["main", "release/*"])
    conflict_strategy: str = "semantic_merge"  # semantic_merge | manual | upstream_wins | local_wins
    version_policy: str = "semver"  # semver | calver
    auto_tag: bool = True
    backup_before_sync: bool = True
    max_conflict_context_lines: int = 10
    semantic_similarity_threshold: float = 0.8
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'SyncConfig':
        return cls(**data)
    
    @classmethod
    def from_yaml(cls, path: Path) -> 'SyncConfig':
        import yaml
        with open(path, 'r', encoding='utf-8') as f:
            return cls.from_dict(yaml.safe_load(f) or {})
    
    def to_yaml(self, path: Path) -> None:
        import yaml
        with open(path, 'w', encoding='utf-8') as f:
            yaml.safe_dump(self.to_dict(), f, allow_unicode=True, sort_keys=False)
