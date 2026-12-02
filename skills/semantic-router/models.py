#!/usr/bin/env python3
"""
semantic-router MVP: Data Models
定義核心資料結構：RouterInput, RouteDecision, SkillTrigger, SkillManifest, RouterHealth, ChannelId
"""

from dataclasses import dataclass, field
from typing import Literal, Optional
from enum import Enum
import json


class ChannelId(str):
    """頻道唯一識別碼（UUID 字串）"""
    pass


class RouterInputType(Enum):
    NOSTR_EVENT = "nostr_event"
    EXTERNAL_CONTENT = "external_content"


@dataclass
class NostrEventInput:
    """Nostr 原始事件輸入"""
    event_id: str
    pubkey: str
    kind: int
    content: str
    created_at: int
    tags: list[list[str]] = field(default_factory=list)
    sig: str = ""


@dataclass
class ExternalContentInput:
    """外部聯網內容輸入"""
    source_url: str
    title: str
    content: str
    fetched_at: int
    metadata: dict = field(default_factory=dict)


@dataclass
class RouterInput:
    """統一路由輸入：Nostr 事件或外部內容"""
    input_type: RouterInputType
    nostr_event: Optional[NostrEventInput] = None
    external_content: Optional[ExternalContentInput] = None
    routing_context: dict = field(default_factory=dict)  # 技能與 Agent 註冊表等上下文


@dataclass
class SkillTrigger:
    """技能觸發決策"""
    skill_id: str
    params: dict = field(default_factory=dict)
    priority: int = 0  # 0-255, 數值越大優先級越高


@dataclass
class RouteDecision:
    """路由決策輸出"""
    target_channels: list[ChannelId] = field(default_factory=list)
    trigger_skills: list[SkillTrigger] = field(default_factory=list)
    confidence: float = 0.0  # 0.0-1.0
    reasoning: str = ""
    fallback_used: bool = False


@dataclass
class SkillManifest:
    """技能註冊清單"""
    skill_id: str
    name: str
    description: str
    trigger_keywords: list[str] = field(default_factory=list)
    trigger_tags: list[str] = field(default_factory=list)  # Nostr 標籤（如 h, t, etc.）
    trigger_kinds: list[int] = field(default_factory=list)
    target_channels: list[ChannelId] = field(default_factory=list)
    priority: int = 0
    enabled: bool = True


@dataclass
class RouterHealth:
    """路由器健康狀態"""
    status: Literal["healthy", "degraded", "unhealthy"] = "healthy"
    registered_skills: int = 0
    last_route_latency_ms: Optional[float] = None
    last_error: Optional[str] = None
    uptime_seconds: float = 0.0
