#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_skill_resolver.py - 驗證技能向後相容路徑解析器與 pstack 機制
"""

import unittest
from pathlib import Path
from resolver import SkillResolver


class TestSkillResolver(unittest.TestCase):

    def setUp(self):
        self.resolver = SkillResolver()

    def test_load_manifest(self):
        self.assertGreaterEqual(len(self.resolver._skill_map), 18)
        self.assertIn("comm-quality-guard", self.resolver._skill_map)
        self.assertIn("quant-portfolio-risk-sentinel", self.resolver._skill_map)

    def test_resolve_flattened_and_template(self):
        p1 = self.resolver.resolve_path("comm-quality-guard")
        self.assertIsNotNone(p1)
        self.assertTrue(p1.exists())

        tmpl = self.resolver.resolve_path("_TEMPLATE")
        self.assertIsNotNone(tmpl)
        self.assertTrue(tmpl.exists())
        self.assertTrue((tmpl / "SKILL.md").exists())
        self.assertTrue((tmpl / "README.md").exists())
        self.assertTrue((tmpl / "handoff.md").exists())

    def test_pstack_index_tokens(self):
        preview = self.resolver.get_index_tokens_preview()
        self.assertIn("pstack lazy-loading", preview)
        self.assertIn("comm-quality-guard", preview)
        # 詞數在極低範圍 (開場約 71 tokens)
        words = preview.split()
        self.assertLess(len(words), 80)

    def test_lazy_loading_skill_content(self):
        content = self.resolver.load_skill_content("comm-quality-guard")
        self.assertIsNotNone(content)
        self.assertIn("comm-quality-guard", content)

    def test_tier_filtering(self):
        core_skills = self.resolver.list_by_tier("core")
        self.assertGreaterEqual(len(core_skills), 3)
        analytics_skills = self.resolver.list_by_tier("analytical")
        self.assertGreaterEqual(len(analytics_skills), 4)


if __name__ == "__main__":
    unittest.main()
