#!/usr/bin/env python3
"""
semantic-router MVP: test_router.py
測試 KeywordTagRouter 核心功能
"""

import sys
from pathlib import Path

# 確保當前目錄在 sys.path 中，相容從任意目錄執行 unittest
CURRENT_DIR = Path(__file__).resolve().parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

import unittest
from models import (
    RouterInput,
    NostrEventInput,
    ExternalContentInput,
    RouteDecision,
    SkillTrigger,
    SkillManifest,
    RouterHealth,
    ChannelId,
    RouterInputType,
)
from router import KeywordTagRouter, SemanticRouter


class TestKeywordTagRouter(unittest.TestCase):
    """KeywordTagRouter 核心功能測試"""
    
    def setUp(self):
        """測試前準備"""
        self.router = KeywordTagRouter()
    
    def test_register_skill(self):
        """測試技能註冊"""
        manifest = SkillManifest(
            skill_id="test_skill",
            name="測試技能",
            description="用於測試的技能",
            trigger_keywords=["測試", "關鍵字"],
            trigger_tags=["t"],
            trigger_kinds=[40002],
            target_channels=["channel_1", "channel_2"],
            priority=10,
            enabled=True,
        )
        
        # 異步註冊
        import asyncio
        asyncio.run(self.router.register_skill(manifest))
        
        self.assertIn("test_skill", self.router.skills)
        self.assertEqual(self.router.skills["test_skill"].name, "測試技能")
    
    def test_register_skill_disabled(self):
        """測試停用技能不註冊"""
        manifest = SkillManifest(
            skill_id="disabled_skill",
            name="停用技能",
            description="已停用",
            trigger_keywords=["測試"],
            enabled=False,
        )
        
        import asyncio
        asyncio.run(self.router.register_skill(manifest))
        
        self.assertNotIn("disabled_skill", self.router.skills)
    
    def test_route_nostr_event_keyword_match(self):
        """測試 Nostr 事件關鍵字匹配路由"""
        manifest = SkillManifest(
            skill_id="investment_skill",
            name="投資分析技能",
            description="觸發投資分析",
            trigger_keywords=["台積電", "投資", "策略"],
            target_channels=["channel_investment"],
            priority=10,
        )
        
        import asyncio
        asyncio.run(self.router.register_skill(manifest))
        
        event = NostrEventInput(
            event_id="evt_123",
            pubkey="pubkey_abc",
            kind=40002,
            content="今天要分析台積電的財報和投資策略",
            created_at=1700000000,
            tags=[["h", "channel_investment"], ["t", "stock"]],
            sig="sig_xyz",
        )
        
        input = RouterInput(
            input_type=RouterInputType.NOSTR_EVENT,
            nostr_event=event,
        )
        
        decision = asyncio.run(self.router.route(input))
        
        self.assertIsInstance(decision, RouteDecision)
        self.assertTrue(len(decision.trigger_skills) > 0)
        self.assertEqual(decision.trigger_skills[0].skill_id, "investment_skill")
        self.assertIn("channel_investment", decision.target_channels)
        self.assertGreater(decision.confidence, 0.0)
        self.assertFalse(decision.fallback_used)
    
    def test_route_nostr_event_tag_match(self):
        """測試 Nostr 事件標籤匹配路由"""
        manifest = SkillManifest(
            skill_id="tag_skill",
            name="標籤技能",
            description="基於標籤觸發",
            trigger_tags=["t"],
            target_channels=["channel_tag"],
            priority=5,
        )
        
        import asyncio
        asyncio.run(self.router.register_skill(manifest))
        
        event = NostrEventInput(
            event_id="evt_456",
            pubkey="pubkey_def",
            kind=40002,
            content="普通內容",
            created_at=1700000001,
            tags=[["h", "channel_tag"], ["t", "important"]],
            sig="sig_abc",
        )
        
        input = RouterInput(
            input_type=RouterInputType.NOSTR_EVENT,
            nostr_event=event,
        )
        
        decision = asyncio.run(self.router.route(input))
        
        self.assertEqual(decision.trigger_skills[0].skill_id, "tag_skill")
        self.assertIn("channel_tag", decision.target_channels)
    
    def test_route_nostr_event_kind_match(self):
        """測試 Nostr 事件 Kind 匹配路由"""
        manifest = SkillManifest(
            skill_id="kind_skill",
            name="Kind 技能",
            description="基於 Kind 觸發",
            trigger_kinds=[30023, 30024],
            target_channels=["channel_longform"],
            priority=8,
        )
        
        import asyncio
        asyncio.run(self.router.register_skill(manifest))
        
        event = NostrEventInput(
            event_id="evt_789",
            pubkey="pubkey_ghi",
            kind=30023,
            content="長文內容",
            created_at=1700000002,
            tags=[["h", "channel_longform"]],
            sig="sig_def",
        )
        
        input = RouterInput(
            input_type=RouterInputType.NOSTR_EVENT,
            nostr_event=event,
        )
        
        decision = asyncio.run(self.router.route(input))
        
        self.assertEqual(decision.trigger_skills[0].skill_id, "kind_skill")
    
    def test_route_external_content(self):
        """測試外部聯網內容路由"""
        manifest = SkillManifest(
            skill_id="news_skill",
            name="新聞技能",
            description="處理外部新聞",
            trigger_keywords=["新聞", "突發", "財經"],
            target_channels=["channel_news"],
            priority=15,
        )
        
        import asyncio
        asyncio.run(self.router.register_skill(manifest))
        
        content = ExternalContentInput(
            source_url="https://example.com/news/123",
            title="突發財經新聞：台積電股價創新高",
            content="台積電今日股價大漲...",
            fetched_at=1700000003,
        )
        
        input = RouterInput(
            input_type=RouterInputType.EXTERNAL_CONTENT,
            external_content=content,
        )
        
        decision = asyncio.run(self.router.route(input))
        
        self.assertEqual(decision.trigger_skills[0].skill_id, "news_skill")
        self.assertIn("channel_news", decision.target_channels)
    
    def test_route_no_match_fallback(self):
        """測試無匹配時 fallback"""
        manifest = SkillManifest(
            skill_id="specific_skill",
            name="特定技能",
            description="只匹配特定關鍵字",
            trigger_keywords=["完全不會出現的關鍵字"],
            target_channels=["channel_specific"],
        )
        
        import asyncio
        asyncio.run(self.router.register_skill(manifest))
        
        event = NostrEventInput(
            event_id="evt_999",
            pubkey="pubkey_jkl",
            kind=40002,
            content="這是一個普通的訊息",
            created_at=1700000004,
            tags=[["h", "channel_general"]],
            sig="sig_mno",
        )
        
        input = RouterInput(
            input_type=RouterInputType.NOSTR_EVENT,
            nostr_event=event,
        )
        
        decision = asyncio.run(self.router.route(input))
        
        self.assertTrue(decision.fallback_used)
        self.assertEqual(len(decision.trigger_skills), 0)
        self.assertEqual(decision.confidence, 0.0)
    
    def test_route_priority_ordering(self):
        """測試優先級排序"""
        manifest_low = SkillManifest(
            skill_id="low_priority",
            name="低優先級",
            description="低優先級技能",
            trigger_keywords=["測試"],
            target_channels=["channel_low"],
            priority=1,
        )
        manifest_high = SkillManifest(
            skill_id="high_priority",
            name="高優先級",
            description="高優先級技能",
            trigger_keywords=["測試"],
            target_channels=["channel_high"],
            priority=100,
        )
        
        import asyncio
        asyncio.run(self.router.register_skill(manifest_low))
        asyncio.run(self.router.register_skill(manifest_high))
        
        event = NostrEventInput(
            event_id="evt_prio",
            pubkey="pubkey_prio",
            kind=40002,
            content="這是一個測試訊息",
            created_at=1700000005,
            tags=[["h", "channel_general"]],
            sig="sig_prio",
        )
        
        input = RouterInput(
            input_type=RouterInputType.NOSTR_EVENT,
            nostr_event=event,
        )
        
        decision = asyncio.run(self.router.route(input))
        
        # 高優先級應排在前面
        self.assertEqual(decision.trigger_skills[0].skill_id, "high_priority")
        self.assertEqual(decision.trigger_skills[1].skill_id, "low_priority")
    
    def test_route_deduplication(self):
        """測試去重：同一技能只觸發一次"""
        manifest = SkillManifest(
            skill_id="dedup_skill",
            name="去重技能",
            description="去重測試技能",
            trigger_keywords=["測試", "test"],  # 兩個關鍵字都會匹配
            target_channels=["channel_dedup"],
            priority=10,
        )
        
        import asyncio
        asyncio.run(self.router.register_skill(manifest))
        
        event = NostrEventInput(
            event_id="evt_dedup",
            pubkey="pubkey_dedup",
            kind=40002,
            content="測試 test 內容",
            created_at=1700000006,
            tags=[["h", "channel_dedup"]],
            sig="sig_dedup",
        )
        
        input = RouterInput(
            input_type=RouterInputType.NOSTR_EVENT,
            nostr_event=event,
        )
        
        decision = asyncio.run(self.router.route(input))
        
        # 只應觸發一次
        self.assertEqual(len(decision.trigger_skills), 1)
        self.assertEqual(decision.trigger_skills[0].skill_id, "dedup_skill")
    
    def test_channel_filtering(self):
        """測試目標頻道過濾"""
        manifest = SkillManifest(
            skill_id="channel_filter_skill",
            name="頻道過濾技能",
            description="頻道過濾測試技能",
            trigger_keywords=["內部"],
            target_channels=["channel_internal"],  # 只在這個頻道觸發
            priority=10,
        )
        
        import asyncio
        asyncio.run(self.router.register_skill(manifest))
        
        # 事件在正確頻道
        event_correct = NostrEventInput(
            event_id="evt_correct",
            pubkey="pubkey_correct",
            kind=40002,
            content="這是一條內部訊息",
            created_at=1700000007,
            tags=[["h", "channel_internal"]],
            sig="sig_correct",
        )
        
        input_correct = RouterInput(
            input_type=RouterInputType.NOSTR_EVENT,
            nostr_event=event_correct,
        )
        
        decision_correct = asyncio.run(self.router.route(input_correct))
        self.assertIn("channel_internal", decision_correct.target_channels)
        
        # 事件在錯誤頻道
        event_wrong = NostrEventInput(
            event_id="evt_wrong",
            pubkey="pubkey_wrong",
            kind=40002,
            content="這是一條內部訊息",
            created_at=1700000008,
            tags=[["h", "channel_public"]],
            sig="sig_wrong",
        )
        
        input_wrong = RouterInput(
            input_type=RouterInputType.NOSTR_EVENT,
            nostr_event=event_wrong,
        )
        
        decision_wrong = asyncio.run(self.router.route(input_wrong))
        self.assertTrue(decision_wrong.fallback_used)
    
    def test_health_check(self):
        """測試健康檢查"""
        import asyncio
        health = asyncio.run(self.router.health_check())
        
        self.assertIsInstance(health, RouterHealth)
        self.assertEqual(health.status, "healthy")
        self.assertEqual(health.registered_skills, 0)
        self.assertGreaterEqual(health.uptime_seconds, 0)
    
    def test_health_check_degraded(self):
        """測試健康檢查：降級狀態"""
        import asyncio
        
        # 觸發一個錯誤
        async def trigger_error():
            # 直接呼叫內部方法模擬錯誤
            self.router._record_error("Test error")
        
        asyncio.run(trigger_error())
        health = asyncio.run(self.router.health_check())
        
        self.assertEqual(health.status, "degraded")
        self.assertEqual(health.last_error, "Test error")
    
    def test_health_check_unhealthy_circuit_open(self):
        """測試健康檢查：熔斷開啟狀態"""
        import asyncio
        
        # 觸發多次錯誤超過閾值
        for _ in range(6):
            asyncio.run(self.router._record_error("Repeated error"))
        
        health = asyncio.run(self.router.health_check())
        
        self.assertEqual(health.status, "unhealthy")
    
    def test_circuit_breaker_fallback(self):
        """測試熔斷器開啟時返回 fallback"""
        import asyncio
        
        # 開啟熔斷器
        for _ in range(6):
            asyncio.run(self.router._record_error("Error"))
        
        event = NostrEventInput(
            event_id="evt_circuit",
            pubkey="pubkey_circuit",
            kind=40002,
            content="測試",
            created_at=1700000009,
            tags=[],
            sig="sig_circuit",
        )
        
        input = RouterInput(
            input_type=RouterInputType.NOSTR_EVENT,
            nostr_event=event,
        )
        
        decision = asyncio.run(self.router.route(input))
        
        self.assertTrue(decision.fallback_used)
        self.assertIn("Circuit breaker open", decision.reasoning)


if __name__ == "__main__":
    unittest.main()
