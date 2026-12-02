"""
Upstream Sync Resolver - 衝突自癒器
語義版本合併、三路代碼合併、手動回退機制
"""
import os
import re
import difflib
from pathlib import Path
from typing import List, Dict, Optional, Tuple, Any
from dataclasses import dataclass, field
from enum import Enum

from git import Repo
from git.exc import GitCommandError

from models import Conflict, ConflictType, ConflictSeverity, VersionBump, GitCommit


class MergeStrategy(Enum):
    """合併策略"""
    SEMANTIC_MERGE = "semantic_merge"  # 語義合併（版本感知）
    THREE_WAY = "three_way"            # 三路合併
    UPSTREAM_WINS = "upstream_wins"    # 上游優先
    LOCAL_WINS = "local_wins"          # 本地優先
    MANUAL = "manual"                  # 手動解決


@dataclass
class MergeResult:
    """合併結果"""
    success: bool
    resolved_content: str = ""
    conflicts: List[Conflict] = field(default_factory=list)
    strategy_used: MergeStrategy = MergeStrategy.MANUAL
    message: str = ""


class ConflictResolver:
    """衝突自癒器
    
    提供多層次的衝突解決能力：
    1. 語義版本合併 - 基於 SemVer 的智能版本號合併
    2. 三路代碼合併 - 標準的三路合併算法
    3. 依賴衝突解決 - Cargo.toml、package.json 等
    4. 手動回退機制 - 無法自動解決時生成詳細報告
    """
    
    def __init__(self, repo_path: Path, config: Any = None):
        self.repo_path = Path(repo_path)
        self.repo = Repo(repo_path)
        self.config = config
        self.semantic_threshold = config.semantic_similarity_threshold if config else 0.8
    
    def resolve_conflicts(
        self,
        conflicts: List[Conflict],
        strategy: MergeStrategy = MergeStrategy.SEMANTIC_MERGE
    ) -> List[MergeResult]:
        """批量解決衝突"""
        results = []
        
        for conflict in conflicts:
            result = self.resolve_single(conflict, strategy)
            results.append(result)
        
        return results
    
    def resolve_single(
        self,
        conflict: Conflict,
        strategy: MergeStrategy = MergeStrategy.SEMANTIC_MERGE
    ) -> MergeResult:
        """解決單個衝突"""
        
        # 根據衝突類型選擇解決策略
        if conflict.type == ConflictType.DEPENDENCY:
            return self._resolve_dependency_conflict(conflict)
        elif conflict.type == ConflictType.SEMANTIC:
            return self._resolve_semantic_conflict(conflict)
        elif conflict.type == ConflictType.CONFIGURATION:
            return self._resolve_config_conflict(conflict)
        else:
            # 文本、結構衝突使用三路合併
            return self._three_way_merge(conflict)
    
    def _resolve_dependency_conflict(self, conflict: Conflict) -> MergeResult:
        """解決依賴衝突（Cargo.toml, package.json, pyproject.toml 等）"""
        file_path = Path(conflict.file_path)
        suffix = file_path.suffix.lower()
        
        if suffix == '.toml' and file_path.name in ['Cargo.toml', 'pyproject.toml']:
            return self._merge_toml_dependencies(conflict)
        elif file_path.name == 'package.json':
            return self._merge_npm_dependencies(conflict)
        elif file_path.name == 'go.mod':
            return self._merge_go_dependencies(conflict)
        
        # 默認三路合併
        return self._three_way_merge(conflict)
    
    def _merge_toml_dependencies(self, conflict: Conflict) -> MergeResult:
        """合併 TOML 依賴文件"""
        import tomli
        import tomli_w
        
        try:
            # 解析三個版本
            base = tomli.loads(conflict.base_content) if conflict.base_content else {}
            upstream = tomli.loads(conflict.upstream_content)
            local = tomli.loads(conflict.local_content)
            
            # 合併 dependencies
            merged = self._merge_dict_deep(base, upstream, local)
            
            # 檢查版本衝突
            conflicts = []
            for dep_name, dep_info in merged.get('dependencies', {}).items():
                if isinstance(dep_info, dict):
                    upstream_ver = upstream.get('dependencies', {}).get(dep_name, {}).get('version')
                    local_ver = local.get('dependencies', {}).get(dep_name, {}).get('version')
                    if upstream_ver and local_ver and upstream_ver != local_ver:
                        # 取較高版本
                        merged['dependencies'][dep_name]['version'] = max(upstream_ver, local_ver, key=lambda v: tuple(map(int, v.split('.'))))
                        conflicts.append(Conflict(
                            id=f"dep_{dep_name}",
                            type=ConflictType.DEPENDENCY,
                            severity=ConflictSeverity.LOW,
                            file_path=conflict.file_path,
                            upstream_content=upstream_ver,
                            local_content=local_ver,
                            base_content=base.get('dependencies', {}).get(dep_name, {}).get('version'),
                            description=f"依賴 {dep_name} 版本衝突，已取較高版本",
                            auto_resolvable=True
                        ))
            
            resolved = tomli_w.dumps(merged)
            
            return MergeResult(
                success=True,
                resolved_content=resolved,
                conflicts=conflicts,
                strategy_used=MergeStrategy.SEMANTIC_MERGE,
                message="TOML 依賴語義合併完成"
            )
        except Exception as e:
            return MergeResult(
                success=False,
                conflicts=[conflict],
                strategy_used=MergeStrategy.MANUAL,
                message=f"TOML 合併失敗: {e}"
            )
    
    def _merge_npm_dependencies(self, conflict: Conflict) -> MergeResult:
        """合併 npm package.json 依賴"""
        import json
        
        try:
            base = json.loads(conflict.base_content) if conflict.base_content else {}
            upstream = json.loads(conflict.upstream_content)
            local = json.loads(conflict.local_content)
            
            merged = self._merge_dict_deep(base, upstream, local)
            
            # 合併 dependencies 和 devDependencies
            conflicts = []
            for dep_type in ['dependencies', 'devDependencies', 'peerDependencies']:
                up_deps = upstream.get(dep_type, {})
                loc_deps = local.get(dep_type, {})
                all_deps = set(up_deps.keys()) | set(loc_deps.keys())
                
                for dep in all_deps:
                    up_ver = up_deps.get(dep)
                    loc_ver = loc_deps.get(dep)
                    if up_ver and loc_ver and up_ver != loc_ver:
                        # 語義化版本比較，取較高版本
                        merged[dep_type][dep] = self._max_semver(up_ver, loc_ver)
                        conflicts.append(Conflict(
                            id=f"npm_{dep_type}_{dep}",
                            type=ConflictType.DEPENDENCY,
                            severity=ConflictSeverity.LOW,
                            file_path=conflict.file_path,
                            upstream_content=up_ver,
                            local_content=loc_ver,
                            description=f"npm {dep_type} {dep} 版本衝突，已取較高版本",
                            auto_resolvable=True
                        ))
            
            resolved = json.dumps(merged, indent=2, ensure_ascii=False)
            
            return MergeResult(
                success=True,
                resolved_content=resolved,
                conflicts=conflicts,
                strategy_used=MergeStrategy.SEMANTIC_MERGE,
                message="package.json 依賴語義合併完成"
            )
        except Exception as e:
            return MergeResult(
                success=False,
                conflicts=[conflict],
                strategy_used=MergeStrategy.MANUAL,
                message=f"package.json 合併失敗: {e}"
            )
    
    def _merge_go_dependencies(self, conflict: Conflict) -> MergeResult:
        """合併 go.mod 依賴"""
        # go.mod 格式較特殊，使用行級三路合併
        return self._three_way_merge(conflict)
    
    def _resolve_semantic_conflict(self, conflict: Conflict) -> MergeResult:
        """解決語義衝突（API 變更、介面變更）"""
        # 對於語義衝突，嘗試智能合併
        # 如果是版本號衝突，使用語義版本合併
        if self._is_version_file(conflict.file_path):
            return self._merge_version_numbers(conflict)
        
        # 其他語義衝突使用三路合併
        return self._three_way_merge(conflict)
    
    def _resolve_config_conflict(self, conflict: Conflict) -> MergeResult:
        """解決配置衝突"""
        # 配置文件通常可以合併
        return self._three_way_merge(conflict)
    
    def _is_version_file(self, file_path: str) -> bool:
        """判斷是否為版本文件"""
        name = Path(file_path).name.lower()
        return name in ['version', 'version.txt', '__version__.py', 'cargo.toml', 'pyproject.toml', 'package.json']
    
    def _merge_version_numbers(self, conflict: Conflict) -> MergeResult:
        """合併版本號"""
        # 提取版本號
        up_ver = self._extract_version(conflict.upstream_content)
        loc_ver = self._extract_version(conflict.local_content)
        base_ver = self._extract_version(conflict.base_content) if conflict.base_content else None
        
        if up_ver and loc_ver:
            # 比較版本，取較高者
            merged_ver = self._max_semver(up_ver, loc_ver)
            
            # 替換內容中的版本號
            resolved = conflict.upstream_content.replace(up_ver, merged_ver)
            if resolved == conflict.upstream_content:
                resolved = conflict.local_content.replace(loc_ver, merged_ver)
            
            return MergeResult(
                success=True,
                resolved_content=resolved,
                strategy_used=MergeStrategy.SEMANTIC_MERGE,
                message=f"版本號合併: {base_ver} -> {merged_ver} (上游:{up_ver}, 本地:{loc_ver})"
            )
        
        return self._three_way_merge(conflict)
    
    def _extract_version(self, content: str) -> Optional[str]:
        """從內容中提取版本號"""
        import re
        patterns = [
            r'version\s*=\s*["\']([^"\']+)["\']',
            r'__version__\s*=\s*["\']([^"\']+)["\']',
            r'"version"\s*:\s*"([^"]+)"',
            r'version:\s*([\d\.]+[\w\-\.]*)',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, content)
            if match:
                return match.group(1)
        return None
    
    def _max_semver(self, v1: str, v2: str) -> str:
        """比較兩個語義化版本，返回較大者"""
        def parse_ver(v: str) -> Tuple:
            # 移除前綴
            v = v.lstrip('vV')
            # 分割主版本和預發布
            parts = v.split('-')
            main = tuple(map(int, parts[0].split('.')))
            pre = parts[1] if len(parts) > 1 else ''
            return (main, pre)
        
        p1 = parse_ver(v1)
        p2 = parse_ver(v2)
        
        if p1[0] != p2[0]:
            return v1 if p1[0] > p2[0] else v2
        
        # 主版本相同，比較預發布
        if p1[1] and not p2[1]:
            return v2  # 正式版 > 預發布版
        if p2[1] and not p1[1]:
            return v1
        if p1[1] and p2[1]:
            return v1 if p1[1] > p2[1] else v2
        
        return v1
    
    def _three_way_merge(self, conflict: Conflict) -> MergeResult:
        """標準三路合併（兼容 Python 3.12+）"""
        base_lines = (conflict.base_content or "").splitlines(keepends=True)
        upstream_lines = conflict.upstream_content.splitlines(keepends=True)
        local_lines = conflict.local_content.splitlines(keepends=True)
        
        # 使用自定義三路合併邏輯（Python 3.12 兼容）
        merged_lines = self._merge_three_way(base_lines, upstream_lines, local_lines)
        
        # 檢查是否有衝突標記
        merged_content = "".join(merged_lines)
        has_conflict = "<<<<<<<" in merged_content or ">>>>>>>" in merged_content
        
        if has_conflict:
            # 生成衝突報告，標記為需要手動解決
            return MergeResult(
                success=False,
                resolved_content=merged_content,
                conflicts=[conflict],
                strategy_used=MergeStrategy.THREE_WAY,
                message="三路合併產生衝突標記，需手動解決"
            )
        
        return MergeResult(
            success=True,
            resolved_content=merged_content,
            strategy_used=MergeStrategy.THREE_WAY,
            message="三路合併成功"
        )
    
    def _merge_three_way(self, base, upstream, local):
        """三路合併實現：比較 upstream 和 local 相對於 base 的變更"""
        result = []
        max_len = max(len(base), len(upstream), len(local))
        
        for idx in range(max_len):
            b = base[idx] if idx < len(base) else None
            u = upstream[idx] if idx < len(upstream) else None
            l = local[idx] if idx < len(local) else None
            
            if u == l:
                # 雙方一致，取該值
                if u is not None:
                    result.append(u)
            elif b is not None and u == b:
                # 只有 local 修改
                if l is not None:
                    result.append(l)
            elif b is not None and l == b:
                # 只有 upstream 修改
                if u is not None:
                    result.append(u)
            else:
                # 雙方都修改且不同 -> 衝突
                result.append("<<<<<<< LOCAL\n")
                if l is not None:
                    result.append(l)
                result.append("=======\n")
                if u is not None:
                    result.append(u)
                result.append(">>>>>>> UPSTREAM\n")
        
        return result
    
    def _merge_dict_deep(
        self,
        base: Dict,
        upstream: Dict,
        local: Dict
    ) -> Dict:
        """深度合併三個字典"""
        result = {}
        all_keys = set(base.keys()) | set(upstream.keys()) | set(local.keys())
        
        for key in all_keys:
            base_val = base.get(key)
            up_val = upstream.get(key)
            loc_val = local.get(key)
            
            # 如果三者都是字典，遞歸合併
            if all(isinstance(v, dict) for v in [base_val, up_val, loc_val] if v is not None):
                result[key] = self._merge_dict_deep(
                    base_val or {}, up_val or {}, loc_val or {}
                )
            elif up_val == loc_val:
                result[key] = up_val
            elif base_val is not None and up_val == base_val:
                result[key] = loc_val  # 本地修改
            elif base_val is not None and loc_val == base_val:
                result[key] = up_val   # 上游修改
            else:
                # 衝突：優先上游
                result[key] = up_val
        
        return result
    
    def apply_resolution(self, conflict: Conflict, resolved_content: str) -> bool:
        """應用解決方案到文件"""
        try:
            file_path = self.repo_path / conflict.file_path
            file_path.parent.mkdir(parents=True, exist_ok=True)
            
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(resolved_content)
            
            return True
        except Exception as e:
            print(f"應用解決方案失敗: {e}")
            return False
    
    def stage_resolved(self, conflict: Conflict) -> bool:
        """暫存已解決的文件"""
        try:
            self.repo.index.add([conflict.file_path])
            return True
        except GitCommandError:
            return False
    
    def generate_conflict_report(self, conflicts: List[Conflict], results: List[MergeResult]) -> str:
        """生成衝突解決報告"""
        lines = [
            "# 衝突解決報告",
            f"生成時間: {__import__('datetime').datetime.now().isoformat()}",
            f"總衝突數: {len(conflicts)}",
            f"自動解決: {sum(1 for r in results if r.success)}",
            f"需手動處理: {sum(1 for r in results if not r.success)}",
            "",
            "## 詳細情況",
            ""
        ]
        
        for i, (conflict, result) in enumerate(zip(conflicts, results)):
            lines.extend([
                f"### 衝突 {i+1}: {conflict.file_path}",
                f"- 類型: {conflict.type.value}",
                f"- 嚴重程度: {conflict.severity.value}",
                f"- 策略: {result.strategy_used.value}",
                f"- 結果: {'✅ 成功' if result.success else '❌ 需手動處理'}",
                f"- 信息: {result.message}",
                ""
            ])
            
            if not result.success:
                lines.extend([
                    "#### 上游版本",
                    "```",
                    conflict.upstream_content[:500],
                    "```",
                    "",
                    "#### 本地版本",
                    "```",
                    conflict.local_content[:500],
                    "```",
                    "",
                    "#### 基礎版本",
                    "```",
                    (conflict.base_content or "")[:500],
                    "```",
                    "",
                    "#### 合併結果（含衝突標記）",
                    "```",
                    result.resolved_content[:500],
                    "```",
                    ""
                ])
        
        return "\n".join(lines)
