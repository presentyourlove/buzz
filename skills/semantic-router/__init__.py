#!/usr/bin/env python3
"""
semantic-router MVP: Global Event Context-Aware Semantic Router
核心目標：跨頻道 Nostr 事件與外部聯網內容的統一語義路由，解決技能觸發混亂、重複處理、遺漏關鍵事件。
MVP 階段：關鍵字/標籤路由 + 可選 LLM 語義增強（特性旗標控制）
"""

from .models import (
    RouterInput,
    NostrEventInput,
    ExternalContentInput,
    RouteDecision,
    SkillTrigger,
    SkillManifest,
    RouterHealth,
    ChannelId,
)
from .router import SemanticRouter, KeywordTagRouter

__all__ = [
    "RouterInput",
    "NostrEventInput",
    "ExternalContentInput",
    "RouteDecision",
    "SkillTrigger",
    "SkillManifest",
    "RouterHealth",
    "ChannelId",
    "SemanticRouter",
    "KeywordTagRouter",
]
