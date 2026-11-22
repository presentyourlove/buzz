#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
skills.resolver - 技能向後相容路徑解析器 (Skill Path Resolver)

本模組提供四層階層結構 (Core, Analytical, Operational, Collaboration)
與舊有平鋪路徑 (skills/<name>) 及 .agents/skills/ 之間的平滑相容解析。
支援 dawson54068 的 pstack 延遲載入 (lazy-loading) 機制。
"""

import os
import json
from pathlib import Path
from typing import Dict, List, Optional, Any

SKILLS_ROOT = Path(__file__).resolve().parent
MANIFEST_FILE = SKILLS_ROOT / "manifest.json"
INDEX_FILE = SKILLS_ROOT / "INDEX.md"


class SkillResolver:
    """
    技能解析器：統一管理技能查找、四層映射與延遲載入。
    """

    def __init__(self, root_dir: Optional[Path] = None):
        self.root_dir = root_dir or SKILLS_ROOT
        self.manifest_path = self.root_dir / "manifest.json"
        self._manifest_cache: Optional[Dict[str, Any]] = None
        self._skill_map: Dict[str, Dict[str, Any]] = {}
        self._load_manifest()

    def _load_manifest(self) -> None:
        if self.manifest_path.exists():
            try:
                with open(self.manifest_path, "r", encoding="utf-8") as f:
                    self._manifest_cache = json.load(f)
                    for item in self._manifest_cache.get("skills", []):
                        self._skill_map[item["name"]] = item
            except Exception as e:
                # 錯誤安全隔離，退回為空
                self._manifest_cache = {}
                self._skill_map = {}

    def get_skill(self, name: str) -> Optional[Dict[str, Any]]:
        """取得技能元資料"""
        return self._skill_map.get(name)

    def resolve_path(self, skill_name_or_rel_path: str) -> Optional[Path]:
        """
        將技能名稱或相對路徑解析為實體檔案目錄。
        支援模式：
        1. 技能名稱：如 "comm-quality-guard" -> skills/comm-quality-guard
        2. 虛擬階層路徑：如 "core/comm-quality-guard" -> skills/comm-quality-guard
        3. 相對平鋪路徑：如 "skills/comm-quality-guard" -> 實體路徑
        """
        clean_name = skill_name_or_rel_path.strip().replace("\\", "/")
        parts = clean_name.split("/")
        skill_name = parts[-1]

        # 1. 檢查平鋪目錄
        direct_dir = self.root_dir / skill_name
        if direct_dir.exists() and direct_dir.is_dir():
            return direct_dir

        # 2. 檢查樣板目錄
        if skill_name == "_TEMPLATE":
            tmpl_dir = self.root_dir / "_TEMPLATE"
            if tmpl_dir.exists():
                return tmpl_dir

        # 3. 檢查階層目錄 (若未來實體階層遷移)
        if len(parts) >= 2:
            tier_dir = self.root_dir / parts[-2] / skill_name
            if tier_dir.exists() and tier_dir.is_dir():
                return tier_dir

        # 4. 查驗 manifest 映射
        if skill_name in self._skill_map:
            mapped_rel = self._skill_map[skill_name].get("path", "")
            mapped_dir = (self.root_dir.parent / mapped_rel).resolve()
            if mapped_dir.exists() and mapped_dir.is_dir():
                return mapped_dir

        return None

    def load_skill_content(self, skill_name: str) -> Optional[str]:
        """
        按需載入 (On-demand Lazy Loading) 技能的 SKILL.md 內容。
        """
        skill_dir = self.resolve_path(skill_name)
        if not skill_dir:
            return None

        skill_md = skill_dir / "SKILL.md"
        if skill_md.exists() and skill_md.is_file():
            with open(skill_md, "r", encoding="utf-8") as f:
                return f.read()

        return None

    def get_index_tokens_preview(self) -> str:
        """取得開場 71 tokens 輕量索引內容"""
        index_file = self.root_dir / "INDEX.md"
        if index_file.exists():
            with open(index_file, "r", encoding="utf-8") as f:
                return f.read()
        return ""

    def list_by_tier(self, tier: str) -> List[Dict[str, Any]]:
        """依階層 (core, analytical, operational, collaboration) 列出技能"""
        tier_lower = tier.lower()
        return [
            item for item in self._skill_map.values()
            if item.get("tier", "").lower() == tier_lower
        ]


if __name__ == "__main__":
    resolver = SkillResolver()
    print("Skills Loaded:", len(resolver._skill_map))
    sample = "comm-quality-guard"
    path = resolver.resolve_path(sample)
    print(f"Resolve '{sample}': {path} (Exists: {path.exists() if path else False})")
    tmpl_path = resolver.resolve_path("_TEMPLATE")
    print(f"Resolve '_TEMPLATE': {tmpl_path} (Exists: {tmpl_path.exists() if tmpl_path else False})")
