"""
Upstream Sync Resolver - Git 歷程提煉器
提取提交歷程、分支結構、標籤、作者元數據，支援增量提取
"""
import os
import json
import hashlib
from pathlib import Path
from typing import List, Dict, Optional, Set, Tuple
from datetime import datetime, timedelta
from dataclasses import asdict

from git import Repo, Commit, TagReference, InvalidGitRepositoryError

from models import GitCommit, GitBranch, GitTag, SyncConfig, VersionInfo


class GitExtractor:
    """Git 歷程提煉器：從本地/上游倉庫提取結構化歷程數據"""
    
    def __init__(self, config: SyncConfig):
        self.config = config
        self._local_repo: Optional[Repo] = None
        self._upstream_repo: Optional[Repo] = None
        self._state_dir = Path("/opt/buzz/.upstream_sync")
        self._state_dir.mkdir(parents=True, exist_ok=True)
    
    @property
    def local_repo(self) -> Repo:
        if self._local_repo is None:
            self._local_repo = Repo(self.config.local_repo)
        return self._local_repo
    
    @property
    def upstream_repo(self) -> Optional[Repo]:
        if self._upstream_repo is None and self.config.upstream_repo:
            try:
                self._upstream_repo = Repo(self.config.upstream_repo)
            except InvalidGitRepositoryError:
                pass
        return self._upstream_repo
    
    def extract_commits(
        self,
        repo: Repo,
        branch: str = "main",
        since: Optional[datetime] = None,
        until: Optional[datetime] = None,
        max_count: Optional[int] = None
    ) -> List[GitCommit]:
        """提取指定分支的提交歷程"""
        commits = []
        
        try:
            if branch not in repo.heads and branch not in repo.refs:
                branch = repo.active_branch.name
        except (TypeError, ValueError):
            branch = "main"
        
        for commit in repo.iter_commits(branch, since=since, until=until, max_count=max_count):
            try:
                parents = [p.hexsha for p in commit.parents]
                stats = {
                    "files": commit.stats.files if commit.stats else {},
                    "total": commit.stats.total if commit.stats else {}
                }
            except Exception:
                parents = []
                stats = {"files": {}, "total": {}}
            
            gc = GitCommit(
                hash=commit.hexsha,
                short_hash=commit.hexsha[:8],
                author=commit.author.name,
                email=commit.author.email,
                date=datetime.fromtimestamp(commit.committed_date),
                message=commit.message.strip(),
                parents=parents,
                files_changed=list(stats.get("files", {}).keys()),
                insertions=stats.get("total", {}).get("insertions", 0),
                deletions=stats.get("total", {}).get("deletions", 0)
            )
            commits.append(gc)
        
        return commits
    
    def extract_branches(self, repo: Repo) -> List[GitBranch]:
        """提取所有分支信息"""
        branches = []
        
        for head in repo.heads:
            try:
                commit = head.commit
                upstream = head.tracking_branch()
                
                gb = GitBranch(
                    name=head.name,
                    commit_hash=commit.hexsha,
                    short_hash=commit.hexsha[:8],
                    is_remote=False,
                    upstream=upstream.name if upstream else None,
                    last_commit_date=datetime.fromtimestamp(commit.committed_date)
                )
                branches.append(gb)
            except Exception:
                continue
        
        for ref in repo.refs:
            if ref.name.startswith('origin/') and ref.name != 'origin/HEAD':
                try:
                    commit = ref.commit
                    gb = GitBranch(
                        name=ref.name,
                        commit_hash=commit.hexsha,
                        short_hash=commit.hexsha[:8],
                        is_remote=True,
                        upstream=None,
                        last_commit_date=datetime.fromtimestamp(commit.committed_date)
                    )
                    branches.append(gb)
                except Exception:
                    continue
        
        return branches
    
    def extract_tags(self, repo: Repo) -> List[GitTag]:
        """提取所有標籤信息"""
        tags = []
        
        for tag in repo.tags:
            try:
                commit = tag.commit
                tag_date = None
                if hasattr(tag, 'tag') and tag.tag:
                    tag_date = datetime.fromtimestamp(tag.tag.tagged_date)
                else:
                    tag_date = datetime.fromtimestamp(commit.committed_date)
                
                gt = GitTag(
                    name=tag.name,
                    commit_hash=commit.hexsha,
                    short_hash=commit.hexsha[:8],
                    tagger_name=getattr(tag.tag, 'tagger', {}).get('name', '') if hasattr(tag, 'tag') else '',
                    tagger_email=getattr(tag.tag, 'tagger', {}).get('email', '') if hasattr(tag, 'tag') else '',
                    tag_date=tag_date,
                    message=getattr(tag.tag, 'message', '') if hasattr(tag, 'tag') else ''
                )
                tags.append(gt)
            except Exception:
                continue
        
        return tags
    
    def extract_authors(self, repo: Repo, since: Optional[datetime] = None, max_count: int = 100) -> Dict[str, Dict]:
        """提取作者統計信息"""
        authors = {}
        
        try:
            active_branch = repo.active_branch.name
        except (TypeError, ValueError):
            active_branch = "main"
        
        if since:
            commits = repo.iter_commits(active_branch, since=since, max_count=max_count)
        else:
            commits = repo.iter_commits(active_branch, max_count=max_count)
        
        for commit in commits:
            author_key = f"{commit.author.name} <{commit.author.email}>"
            
            if author_key not in authors:
                commit_date = datetime.fromtimestamp(commit.committed_date)
                authors[author_key] = {
                    "name": commit.author.name,
                    "email": commit.author.email,
                    "commits": 0,
                    "insertions": 0,
                    "deletions": 0,
                    "first_commit": commit_date,
                    "last_commit": commit_date
                }
            
            author = authors[author_key]
            author["commits"] += 1
            commit_date = datetime.fromtimestamp(commit.committed_date)
            
            if commit_date < author["first_commit"]:
                author["first_commit"] = commit_date
            if commit_date > author["last_commit"]:
                author["last_commit"] = commit_date
            
            # 安全地獲取統計，避免 bad object 錯誤
            try:
                if commit.stats:
                    author["insertions"] += commit.stats.total.get('insertions', 0)
                    author["deletions"] += commit.stats.total.get('deletions', 0)
            except Exception:
                # 忽略無法獲取統計的提交
                pass
        
        # 轉換 datetime 為字符串
        for author in authors.values():
            author["first_commit"] = author["first_commit"].isoformat()
            author["last_commit"] = author["last_commit"].isoformat()
        
        return authors
    
    def extract_diff(self, commit_hash1: str, commit_hash2: str) -> Dict:
        """
        提取兩個提交之間的差異統計
        
        Args:
            commit_hash1: 起始提交哈希
            commit_hash2: 目標提交哈希
            
        Returns:
            包含 files_changed, insertions, deletions 的字典
        """
        try:
            # 使用 git diff --numstat 獲取差異統計
            diff_output = self.local_repo.git.diff(
                '--numstat',
                '--no-renames',
                commit_hash1,
                commit_hash2,
                '--'
            )
            
            files_changed = 0
            total_insertions = 0
            total_deletions = 0
            
            for line in diff_output.strip().split('\n'):
                if line.strip():
                    parts = line.split('\t')
                    if len(parts) >= 3:
                        try:
                            insertions = int(parts[0]) if parts[0] != '-' else 0
                            deletions = int(parts[1]) if parts[1] != '-' else 0
                            total_insertions += insertions
                            total_deletions += deletions
                            files_changed += 1
                        except ValueError:
                            pass
            
            return {
                "files_changed": files_changed,
                "insertions": total_insertions,
                "deletions": total_deletions,
                "commit_from": commit_hash1[:8],
                "commit_to": commit_hash2[:8]
            }
        except Exception as e:
            return {
                "error": str(e),
                "files_changed": 0,
                "insertions": 0,
                "deletions": 0
            }
    
    def extract_history_snapshot(
        self,
        repo_name: str,
        repo: Repo,
        branch: str = "main",
        max_commits: Optional[int] = None
    ) -> Dict:
        """提取完整歷程快照"""
        
        commits = self.extract_commits(repo, branch, max_count=max_commits)
        branches = self.extract_branches(repo)
        tags = self.extract_tags(repo)
        authors = self.extract_authors(repo)
        
        snapshot = {
            "repo": repo_name,
            "branch": branch,
            "extracted_at": datetime.now().isoformat(),
            "total_commits": len(commits),
            "commits": [c.to_dict() for c in commits],
            "branches": branches,
            "tags": [t.to_dict() for t in tags],
            "authors": authors
        }
        
        return snapshot
    
    def save_snapshot(self, snapshot: Dict, name: str) -> Path:
        """保存快照到狀態目錄"""
        file_path = self._state_dir / f"{name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(snapshot, f, ensure_ascii=False, indent=2)
        
        return file_path
    
    def load_latest_snapshot(self, repo_name: str) -> Optional[Dict]:
        """載入最新的快照"""
        pattern = f"{repo_name}_*.json"
        files = list(self._state_dir.glob(pattern))
        
        if not files:
            return None
        
        latest = max(files, key=lambda f: f.stat().st_mtime)
        
        with open(latest, 'r', encoding='utf-8') as f:
            return json.load(f)
