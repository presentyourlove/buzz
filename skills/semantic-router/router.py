#!/usr/bin/env python3
"""
semantic-router MVP: Core Router Implementation
核心路由邏輯：關鍵字/標籤路由 + 可選 LLM 語義增強（特性旗標控制）
"""

import time
import re
from abc import ABC, abstractmethod
from typing import Optional
from dataclasses import dataclass, field

from models import (
    RouterInput,
    RouteDecision,
    SkillTrigger,
    SkillManifest,
    RouterHealth,
    ChannelId,
    RouterInputType,
    NostrEventInput,
    ExternalContentInput,
)


class SemanticRouter(ABC):
    """語義路由器抽象基類"""
    
    @abstractmethod
    async def route(self, input: RouterInput) -> RouteDecision:
        """核心路由決策"""
        pass
    
    @abstractmethod
    async def register_skill(self, manifest: SkillManifest) -> None:
        """註冊技能清單"""
        pass
    
    @abstractmethod
    async def health_check(self) -> RouterHealth:
        """健康檢查"""
        pass


@dataclass
class KeywordTagRouter(SemanticRouter):
    """
    MVP 實作：關鍵字/標籤路由器
    - 基於關鍵字匹配內容
    - 基於 Nostr 標籤匹配
    - 基於事件 kind 匹配
    - 支援優先級排序
    - 內建去重與熔斷機制
    """
    skills: dict[str, SkillManifest] = field(default_factory=dict)
    _request_count: int = 0
    _error_count: int = 0
    _start_time: float = field(default_factory=time.time)
    _last_latency_ms: Optional[float] = None
    _last_error: Optional[str] = None
    _circuit_breaker_threshold: int = 5  # 連續錯誤閾值
    _consecutive_errors: int = 0
    _circuit_open: bool = False
    
    # 特性旗標：LLM 語義增強（MVP 階段預設關閉）
    enable_llm_enhancement: bool = False
    
    def _check_circuit_breaker(self) -> bool:
        """檢查熔斷器狀態"""
        if self._consecutive_errors >= self._circuit_breaker_threshold:
            self._circuit_open = True
            return True
        return False
    
    def _record_success(self, latency_ms: float) -> None:
        """記錄成功"""
        self._request_count += 1
        self._consecutive_errors = 0
        self._circuit_open = False
        self._last_latency_ms = latency_ms
    
    async def _record_error(self, error: str) -> None:
        """記錄錯誤"""
        self._error_count += 1
        self._consecutive_errors += 1
        self._last_error = error
        self._check_circuit_breaker()
    
    async def register_skill(self, manifest: SkillManifest) -> None:
        """註冊技能清單"""
        if manifest.enabled:
            self.skills[manifest.skill_id] = manifest
    
    async def health_check(self) -> RouterHealth:
        """健康檢查"""
        status = "healthy"
        if self._circuit_open:
            status = "unhealthy"
        elif self._consecutive_errors > 0:
            status = "degraded"
        
        return RouterHealth(
            status=status,
            registered_skills=len(self.skills),
            last_route_latency_ms=self._last_latency_ms,
            last_error=self._last_error,
            uptime_seconds=time.time() - self._start_time,
        )
    
    def _extract_keywords_from_nostr(self, event: NostrEventInput) -> set[str]:
        """從 Nostr 事件提取關鍵字"""
        keywords = set()
        # 從 content 提取：支援中英文混合
        import re
        # 英文單詞提取
        en_words = re.findall(r'\b[a-zA-Z0-9]+\b', event.content.lower())
        keywords.update(en_words)
        # 中文字符提取（簡單按字符分割，保留所有中文字符）
        zh_chars = re.findall(r'[\u4e00-\u9fff]', event.content)
        keywords.update(zh_chars)
        # 中文詞組提取（2-gram 和 3-gram，用於匹配多字詞）
        zh_text = ''.join(zh_chars)
        for i in range(len(zh_text) - 1):
            keywords.add(zh_text[i:i+2])  # 2-gram
        for i in range(len(zh_text) - 2):
            keywords.add(zh_text[i:i+3])  # 3-gram
        # 從標籤提取
        for tag in event.tags:
            if len(tag) >= 2:
                en_words = re.findall(r'\b[a-zA-Z0-9]+\b', tag[1].lower())
                keywords.update(en_words)
                zh_chars = re.findall(r'[\u4e00-\u9fff]', tag[1])
                keywords.update(zh_chars)
                zh_text = ''.join(zh_chars)
                for i in range(len(zh_text) - 1):
                    keywords.add(zh_text[i:i+2])
                for i in range(len(zh_text) - 2):
                    keywords.add(zh_text[i:i+3])
        return keywords
    
    def _extract_keywords_from_external(self, content: ExternalContentInput) -> set[str]:
        """從外部內容提取關鍵字"""
        keywords = set()
        import re
        text = content.title + " " + content.content
        en_words = re.findall(r'\b[a-zA-Z0-9]+\b', text.lower())
        keywords.update(en_words)
        zh_chars = re.findall(r'[\u4e00-\u9fff]', text)
        keywords.update(zh_chars)
        zh_text = ''.join(zh_chars)
        for i in range(len(zh_text) - 1):
            keywords.add(zh_text[i:i+2])
        for i in range(len(zh_text) - 2):
            keywords.add(zh_text[i:i+3])
        return keywords
    
    def _match_skill(self, skill: SkillManifest, keywords: set[str], 
                     input: RouterInput) -> tuple[bool, int, dict]:
        """
        嘗試匹配技能
        Returns: (matched, priority, params)
        """
        matched = False
        params = {}
        
        # 1. 關鍵字匹配
        for kw in skill.trigger_keywords:
            kw_lower = kw.lower()
            # 精確匹配（適用於英文單詞、標籤值等）
            if kw_lower in keywords:
                matched = True
                params["matched_keyword"] = kw
                break
            # 子字串匹配（適用於中文關鍵字，在完整內容中查找）
            # 從 keywords 中找出非單字符、非單詞的長字串進行子字串匹配
            for k in keywords:
                if len(k) > 1 and kw_lower in k.lower():
                    matched = True
                    params["matched_keyword"] = kw
                    break
            if matched:
                break
        
        # 2. Nostr 標籤匹配（僅適用 Nostr 事件）
        if not matched and input.input_type == RouterInputType.NOSTR_EVENT:
            event = input.nostr_event
            for tag in skill.trigger_tags:
                for event_tag in event.tags:
                    if len(event_tag) >= 2 and event_tag[0] == tag:
                        matched = True
                        params["matched_tag"] = tag
                        params["tag_value"] = event_tag[1]
                        break
                if matched:
                    break
        
        # 3. Kind 匹配
        if not matched and input.input_type == RouterInputType.NOSTR_EVENT:
            event = input.nostr_event
            if event.kind in skill.trigger_kinds:
                matched = True
                params["matched_kind"] = event.kind
        
        # 4. 目標頻道匹配（如果技能指定了目標頻道，檢查事件是否在該頻道）
        if matched and skill.target_channels:
            if input.input_type == RouterInputType.NOSTR_EVENT:
                event = input.nostr_event
                event_channels = set()
                for tag in event.tags:
                    if tag[0] == "h" and len(tag) >= 2:
                        event_channels.add(tag[1])
                # 如果事件不在技能的目標頻道中，不匹配
                if not event_channels.intersection(set(skill.target_channels)):
                    matched = False
        
        return matched, skill.priority, params
    
    async def route(self, input: RouterInput) -> RouteDecision:
        """核心路由決策"""
        start_time = time.time()
        
        # 熔斷檢查
        if self._circuit_open:
            return RouteDecision(
                target_channels=[],
                trigger_skills=[],
                confidence=0.0,
                reasoning="Circuit breaker open - too many consecutive errors",
                fallback_used=True,
            )
        
        try:
            # 提取關鍵字
            if input.input_type == RouterInputType.NOSTR_EVENT:
                keywords = self._extract_keywords_from_nostr(input.nostr_event)
            else:
                keywords = self._extract_keywords_from_external(input.external_content)
            
            # 匹配所有技能
            matches = []
            for skill in self.skills.values():
                matched, priority, params = self._match_skill(skill, keywords, input)
                if matched:
                    matches.append((skill, priority, params))
            
            # 按優先級排序
            matches.sort(key=lambda x: x[1], reverse=True)
            
            # 構建決策
            if matches:
                # 去重：同一技能只觸發一次（取最高優先級）
                seen_skills = set()
                unique_matches = []
                for skill, priority, params in matches:
                    if skill.skill_id not in seen_skills:
                        seen_skills.add(skill.skill_id)
                        unique_matches.append((skill, priority, params))
                
                trigger_skills = [
                    SkillTrigger(
                        skill_id=skill.skill_id,
                        params=params,
                        priority=priority,
                    )
                    for skill, priority, params in unique_matches
                ]
                
                target_channels = []
                for skill, _, _ in unique_matches:
                    target_channels.extend(skill.target_channels)
                # 去重頻道
                target_channels = list(dict.fromkeys(target_channels))
                
                # 計算信心度（基於匹配數量和優先級）
                confidence = min(1.0, len(unique_matches) * 0.3 + 0.4)
                
                reasoning = f"Matched {len(unique_matches)} skill(s): " + ", ".join(
                    f"{s.skill_id}(p={p})" for s, p, _ in unique_matches
                )
                
                decision = RouteDecision(
                    target_channels=target_channels,
                    trigger_skills=trigger_skills,
                    confidence=confidence,
                    reasoning=reasoning,
                    fallback_used=False,
                )
            else:
                # 無匹配：fallback
                decision = RouteDecision(
                    target_channels=[],
                    trigger_skills=[],
                    confidence=0.0,
                    reasoning="No matching skills found",
                    fallback_used=True,
                )
            
            latency_ms = (time.time() - start_time) * 1000
            self._record_success(latency_ms)
            return decision
            
        except Exception as e:
            self._record_error(str(e))
            return RouteDecision(
                target_channels=[],
                trigger_skills=[],
                confidence=0.0,
                reasoning=f"Routing error: {str(e)}",
                fallback_used=True,
            )
