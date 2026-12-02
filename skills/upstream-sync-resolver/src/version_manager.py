"""
Upstream Sync Resolver - 版本語義化管理
semver 解析、bump 計算、changelog 生成
"""
import re
import json
from pathlib import Path
from typing import List, Dict, Optional, Tuple, Any
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from models import VersionInfo, VersionBump, GitCommit


class VersionSource(Enum):
    """版本來源"""
    CARGO_TOML = "cargo_toml"
    PYPROJECT_TOML = "pyproject_toml"
    PACKAGE_JSON = "package_json"
    VERSION_FILE = "version_file"
    GIT_TAG = "git_tag"
    MANUAL = "manual"


@dataclass
class VersionBumpPlan:
    """版本升級計劃"""
    current_version: VersionInfo
    target_version: VersionInfo
    bump_type: VersionBump
    reason: str
    commits: List[GitCommit] = field(default_factory=list)
    breaking_changes: List[str] = field(default_factory=list)
    features: List[str] = field(default_factory=list)
    fixes: List[str] = field(default_factory=list)
    generated_at: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "current_version": self.current_version.to_dict(),
            "target_version": self.target_version.to_dict(),
            "bump_type": self.bump_type.value,
            "reason": self.reason,
            "commits": [c.to_dict() for c in self.commits],
            "breaking_changes": self.breaking_changes,
            "features": self.features,
            "fixes": self.fixes,
            "generated_at": self.generated_at.isoformat()
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "VersionBumpPlan":
        return cls(
            current_version=VersionInfo.from_dict(data["current_version"]),
            target_version=VersionInfo.from_dict(data["target_version"]),
            bump_type=VersionBump(data["bump_type"]),
            reason=data["reason"],
            commits=[GitCommit.from_dict(c) for c in data.get("commits", [])],
            breaking_changes=data.get("breaking_changes", []),
            features=data.get("features", []),
            fixes=data.get("fixes", []),
            generated_at=datetime.fromisoformat(data["generated_at"]) if data.get("generated_at") else datetime.now()
        )


@dataclass
class ChangelogEntry:
    """變更日誌條目"""
    version: str
    date: datetime
    breaking_changes: List[str] = field(default_factory=list)
    features: List[str] = field(default_factory=list)
    fixes: List[str] = field(default_factory=list)
    improvements: List[str] = field(default_factory=list)
    dependencies: List[str] = field(default_factory=list)
    commits: List[GitCommit] = field(default_factory=list)
    
    def to_markdown(self) -> str:
        lines = [f"## [{self.version}] - {self.date.strftime('%Y-%m-%d')}", ""]
        
        if self.breaking_changes:
            lines.append("### ⚠️ Breaking Changes")
            for change in self.breaking_changes:
                lines.append(f"- {change}")
            lines.append("")
        
        if self.features:
            lines.append("### ✨ Features")
            for feat in self.features:
                lines.append(f"- {feat}")
            lines.append("")
        
        if self.improvements:
            lines.append("### 🔧 Improvements")
            for imp in self.improvements:
                lines.append(f"- {imp}")
            lines.append("")
        
        if self.fixes:
            lines.append("### 🐛 Bug Fixes")
            for fix in self.fixes:
                lines.append(f"- {fix}")
            lines.append("")
        
        if self.dependencies:
            lines.append("### 📦 Dependencies")
            for dep in self.dependencies:
                lines.append(f"- {dep}")
            lines.append("")
        
        return "\n".join(lines)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "version": self.version,
            "date": self.date.isoformat(),
            "breaking_changes": self.breaking_changes,
            "features": self.features,
            "fixes": self.fixes,
            "improvements": self.improvements,
            "dependencies": self.dependencies,
            "commits": [c.to_dict() for c in self.commits]
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ChangelogEntry":
        return cls(
            version=data["version"],
            date=datetime.fromisoformat(data["date"]),
            breaking_changes=data.get("breaking_changes", []),
            features=data.get("features", []),
            fixes=data.get("fixes", []),
            improvements=data.get("improvements", []),
            dependencies=data.get("dependencies", []),
            commits=[GitCommit.from_dict(c) for c in data.get("commits", [])]
        )


class VersionManager:
    """版本語義化管理器
    
    提供完整的語義化版本管理功能：
    1. 從多種來源解析當前版本
    2. 基於提交歷史計算版本升級類型
    3. 生成變更日誌
    4. 版本標籤管理
    """
    
    def __init__(self, repo_path: Path):
        self.repo_path = Path(repo_path)
    
    def get_current_version(self) -> VersionInfo:
        """獲取當前版本（嘗試多種來源）"""
        # 1. 嘗試從 Git 標籤獲取最新版本
        version = self._get_version_from_git_tags()
        if version:
            version.source = VersionSource.GIT_TAG
            return version
        
        # 2. 嘗試從 Cargo.toml
        version = self._get_version_from_cargo_toml()
        if version:
            version.source = VersionSource.CARGO_TOML
            return version
        
        # 3. 嘗試從 pyproject.toml
        version = self._get_version_from_pyproject_toml()
        if version:
            version.source = VersionSource.PYPROJECT_TOML
            return version
        
        # 4. 嘗試從 package.json
        version = self._get_version_from_package_json()
        if version:
            version.source = VersionSource.PACKAGE_JSON
            return version
        
        # 5. 嘗試從版本文件
        version = self._get_version_from_file()
        if version:
            version.source = VersionSource.VERSION_FILE
            return version
        
        # 6. 默認版本
        return VersionInfo(version="0.1.0", major=0, minor=1, patch=0)
    
    def _get_version_from_git_tags(self) -> Optional[VersionInfo]:
        """從 Git 標籤獲取最新版本"""
        from git import Repo
        
        try:
            repo = Repo(self.repo_path)
            tags = sorted(repo.tags, key=lambda t: t.commit.committed_date, reverse=True)
            
            for tag in tags:
                version = self._parse_version_string(tag.name)
                if version:
                    version.tag_name = tag.name
                    version.commit_hash = tag.commit.hexsha
                    version.date = datetime.fromtimestamp(tag.commit.committed_date)
                    return version
        except Exception:
            pass
        return None
    
    def _get_version_from_cargo_toml(self) -> Optional[VersionInfo]:
        """從 Cargo.toml 獲取版本"""
        cargo_path = self.repo_path / "Cargo.toml"
        if not cargo_path.exists():
            return None
        
        try:
            import tomli
            with open(cargo_path, 'rb') as f:
                data = tomli.load(f)
            
            version_str = data.get('package', {}).get('version')
            if version_str:
                return self._parse_version_string(version_str)
        except Exception:
            pass
        return None
    
    def _get_version_from_pyproject_toml(self) -> Optional[VersionInfo]:
        """從 pyproject.toml 獲取版本"""
        pyproject_path = self.repo_path / "pyproject.toml"
        if not pyproject_path.exists():
            return None
        
        try:
            import tomli
            with open(pyproject_path, 'rb') as f:
                data = tomli.load(f)
            
            # 嘗試多個可能的位置
            version_str = (
                data.get('project', {}).get('version') or
                data.get('tool', {}).get('poetry', {}).get('version') or
                data.get('tool', {}).get('hatch', {}).get('version')
            )
            if version_str:
                return self._parse_version_string(version_str)
        except Exception:
            pass
        return None
    
    def _get_version_from_package_json(self) -> Optional[VersionInfo]:
        """從 package.json 獲取版本"""
        pkg_path = self.repo_path / "package.json"
        if not pkg_path.exists():
            return None
        
        try:
            import json
            with open(pkg_path, 'r') as f:
                data = json.load(f)
            
            version_str = data.get('version')
            if version_str:
                return self._parse_version_string(version_str)
        except Exception:
            pass
        return None
    
    def _get_version_from_file(self) -> Optional[VersionInfo]:
        """從版本文件獲取版本"""
        version_files = ['VERSION', 'version.txt', '__version__.py', 'version']
        
        for vf in version_files:
            path = self.repo_path / vf
            if path.exists():
                try:
                    content = path.read_text(encoding='utf-8').strip()
                    # 嘗試提取版本號
                    version = self._parse_version_string(content)
                    if version:
                        return version
                except Exception:
                    pass
        return None
    
    def _parse_version_string(self, version_str: str) -> Optional[VersionInfo]:
        """解析版本字符串"""
        # 清理字符串
        version_str = version_str.strip().lstrip('vV')
        
        # 語義化版本正則
        semver_pattern = r'^(\d+)\.(\d+)\.(\d+)(?:-([\w\.\-]+))?(?:\+([\w\.\-]+))?$'
        match = re.match(semver_pattern, version_str)
        
        if match:
            major, minor, patch = map(int, match.groups()[:3])
            pre_release = match.group(4)
            build_metadata = match.group(5)
            
            return VersionInfo(
                version=version_str,
                major=major,
                minor=minor,
                patch=patch,
                pre_release=pre_release,
                build_metadata=build_metadata
            )
        
        # 嘗試簡化版本 (major.minor)
        simple_pattern = r'^(\d+)\.(\d+)$'
        match = re.match(simple_pattern, version_str)
        if match:
            major, minor = map(int, match.groups())
            return VersionInfo(
                version=version_str,
                major=major,
                minor=minor,
                patch=0
            )
        
        return None
    
    def calculate_bump(
        self,
        commits: List[GitCommit],
        current_version: VersionInfo
    ) -> VersionBumpPlan:
        """基於提交歷史計算版本升級類型"""
        
        breaking_changes = []
        features = []
        fixes = []
        improvements = []
        dependencies = []
        
        # 分析提交信息
        for commit in commits:
            msg = commit.message.lower()
            
            # 檢查 Breaking Changes
            if any(kw in msg for kw in ['breaking', 'break:', 'major:', '!:' ]) or \
               re.search(r'^\w+\(.+\)!:', commit.message):
                breaking_changes.append(commit.message.split('\n')[0])
            
            # 檢查 Features
            elif any(kw in msg for kw in ['feat:', 'feature:', 'add:']):
                features.append(commit.message.split('\n')[0])
            
            # 檢查 Fixes
            elif any(kw in msg for kw in ['fix:', 'bugfix:', 'patch:']):
                fixes.append(commit.message.split('\n')[0])
            
            # 檢查 Improvements
            elif any(kw in msg for kw in ['improve:', 'refactor:', 'perf:', 'style:']):
                improvements.append(commit.message.split('\n')[0])
            
            # 檢查 Dependencies
            elif any(kw in msg for kw in ['dep:', 'dependency:', 'upgrade:', 'update:']):
                dependencies.append(commit.message.split('\n')[0])
        
        # 確定升級類型
        if breaking_changes:
            bump_type = VersionBump.MAJOR
            reason = f"檢測到 {len(breaking_changes)} 個 Breaking Changes"
        elif features:
            bump_type = VersionBump.MINOR
            reason = f"新增 {len(features)} 個功能特性"
        elif fixes or improvements or dependencies:
            bump_type = VersionBump.PATCH
            reason = f"修復 {len(fixes)} 個問題，改進 {len(improvements)} 處，依賴更新 {len(dependencies)} 個"
        else:
            bump_type = VersionBump.NONE
            reason = "無需版本升級"
        
        # 計算目標版本
        target_version = current_version.bump(bump_type)
        
        return VersionBumpPlan(
            current_version=current_version,
            target_version=target_version,
            bump_type=bump_type,
            reason=reason,
            commits=commits,
            breaking_changes=breaking_changes,
            features=features,
            fixes=fixes
        )
    
    def generate_changelog(
        self,
        commits: List[GitCommit],
        version: VersionInfo,
        previous_version: Optional[VersionInfo] = None
    ) -> ChangelogEntry:
        """生成變更日誌"""
        
        breaking_changes = []
        features = []
        fixes = []
        improvements = []
        dependencies = []
        
        for commit in commits:
            msg = commit.message
            first_line = msg.split('\n')[0]
            msg_lower = msg.lower()
            
            if any(kw in msg_lower for kw in ['breaking', 'break:', 'major:', '!:' ]) or \
               re.search(r'^\w+\(.+\)!:', msg):
                breaking_changes.append(first_line)
            elif any(kw in msg_lower for kw in ['feat:', 'feature:', 'add:']):
                features.append(first_line)
            elif any(kw in msg_lower for kw in ['fix:', 'bugfix:', 'patch:']):
                fixes.append(first_line)
            elif any(kw in msg_lower for kw in ['improve:', 'refactor:', 'perf:', 'style:']):
                improvements.append(first_line)
            elif any(kw in msg_lower for kw in ['dep:', 'dependency:', 'upgrade:', 'update:']):
                dependencies.append(first_line)
        
        return ChangelogEntry(
            version=str(version),
            date=datetime.now(),
            breaking_changes=breaking_changes,
            features=features,
            fixes=fixes,
            improvements=improvements,
            dependencies=dependencies,
            commits=commits
        )
    
    def generate_full_changelog(
        self,
        version_history: List[Tuple[VersionInfo, List[GitCommit]]]
    ) -> str:
        """生成完整的變更日誌"""
        lines = ["# Changelog", "", "All notable changes to this project will be documented in this file.", ""]
        
        for version, commits in version_history:
            entry = self.generate_changelog(commits, version)
            lines.append(entry.to_markdown())
        
        return "\n".join(lines)
    
    def create_version_tag(self, version: VersionInfo, message: str = "") -> bool:
        """創建版本標籤"""
        from git import Repo
        
        try:
            repo = Repo(self.repo_path)
            tag_name = f"v{version}" if not str(version).startswith('v') else str(version)
            
            if not message:
                message = f"Release {tag_name}"
            
            repo.create_tag(tag_name, message=message)
            return True
        except Exception as e:
            print(f"創建標籤失敗: {e}")
            return False
    
    def update_version_files(self, version: VersionInfo) -> Dict[str, bool]:
        """更新所有版本文件"""
        results = {}
        
        # 更新 Cargo.toml
        results['Cargo.toml'] = self._update_cargo_toml(version)
        
        # 更新 pyproject.toml
        results['pyproject.toml'] = self._update_pyproject_toml(version)
        
        # 更新 package.json
        results['package.json'] = self._update_package_json(version)
        
        # 更新版本文件
        results['VERSION'] = self._update_version_file(version)
        
        return results
    
    def _update_cargo_toml(self, version: VersionInfo) -> bool:
        """更新 Cargo.toml 版本"""
        cargo_path = self.repo_path / "Cargo.toml"
        if not cargo_path.exists():
            return False
        
        try:
            import tomli
            import tomli_w
            
            with open(cargo_path, 'rb') as f:
                data = tomli.load(f)
            
            if 'package' in data:
                data['package']['version'] = str(version)
                
                with open(cargo_path, 'wb') as f:
                    tomli_w.dump(data, f)
                return True
        except Exception:
            pass
        return False
    
    def _update_pyproject_toml(self, version: VersionInfo) -> bool:
        """更新 pyproject.toml 版本"""
        pyproject_path = self.repo_path / "pyproject.toml"
        if not pyproject_path.exists():
            return False
        
        try:
            import tomli
            import tomli_w
            
            with open(pyproject_path, 'rb') as f:
                data = tomli.load(f)
            
            updated = False
            if 'project' in data:
                data['project']['version'] = str(version)
                updated = True
            if 'tool' in data and 'poetry' in data['tool']:
                data['tool']['poetry']['version'] = str(version)
                updated = True
            
            if updated:
                with open(pyproject_path, 'wb') as f:
                    tomli_w.dump(data, f)
                return True
        except Exception:
            pass
        return False
    
    def _update_package_json(self, version: VersionInfo) -> bool:
        """更新 package.json 版本"""
        pkg_path = self.repo_path / "package.json"
        if not pkg_path.exists():
            return False
        
        try:
            import json
            
            with open(pkg_path, 'r') as f:
                data = json.load(f)
            
            data['version'] = str(version)
            
            with open(pkg_path, 'w') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            return True
        except Exception:
            pass
        return False
    
    def _update_version_file(self, version: VersionInfo) -> bool:
        """更新 VERSION 文件"""
        version_path = self.repo_path / "VERSION"
        
        try:
            version_path.write_text(str(version) + "\n", encoding='utf-8')
            return True
        except Exception:
            pass
        return False
    
    def compare_versions(self, v1: VersionInfo, v2: VersionInfo) -> int:
        """比較兩個版本
        
        返回: -1 (v1 < v2), 0 (v1 == v2), 1 (v1 > v2)
        """
        if v1.major != v2.major:
            return -1 if v1.major < v2.major else 1
        if v1.minor != v2.minor:
            return -1 if v1.minor < v2.minor else 1
        if v1.patch != v2.patch:
            return -1 if v1.patch < v2.patch else 1
        
        # 比較預發布版本
        if v1.pre_release and not v2.pre_release:
            return -1  # 預發布版 < 正式版
        if v2.pre_release and not v1.pre_release:
            return 1
        if v1.pre_release and v2.pre_release:
            return -1 if v1.pre_release < v2.pre_release else (1 if v1.pre_release > v2.pre_release else 0)
        
        return 0
