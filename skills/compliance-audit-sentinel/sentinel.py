#!/usr/bin/env python3
"""
E6: Automated Compliance & Audit Sentinel MVP
Core Sentinel Implementation

核心審計邏輯：規則引擎、敏感資訊掃描、風險分級、審計日誌、熔斷降級
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any

from models import (
    AuditRecord,
    ComplianceDecision,
    ComplianceInput,
    ComplianceOutput,
    ComplianceRule,
    RiskLevel,
    SentinelHealth,
    SuggestedAction,
    ViolationCategory,
    ViolationDetail,
    ComplianceSentinelError,
    RuleCompilationError,
)


class ComplianceSentinel:
    """
    自動化合規與審計哨兵核心實作
    
    Trait 介面：
    - audit(input: ComplianceInput) -> ComplianceOutput
    - register_rule(rule: ComplianceRule) -> None
    - health_check() -> SentinelHealth
    """

    # 預設內建規則（MVP 階段）
    DEFAULT_RULES: list[ComplianceRule] = [
        ComplianceRule(
            category=ViolationCategory.SECRET_LEAK,
            pattern=r"nsec1[a-z0-9]{40,}",
            risk_level=RiskLevel.CRITICAL,
            description="Nostr 私鑰 (nsec1...)",
        ),
        ComplianceRule(
            category=ViolationCategory.SECRET_LEAK,
            pattern=r"sk_[a-zA-Z0-9]{32,}",
            risk_level=RiskLevel.CRITICAL,
            description="Secret Key (sk_...)",
        ),
        ComplianceRule(
            category=ViolationCategory.SECRET_LEAK,
            pattern=r"Bearer\s+[a-zA-Z0-9\-_]{20,}",
            risk_level=RiskLevel.CRITICAL,
            description="Bearer Token",
        ),
        ComplianceRule(
            category=ViolationCategory.SECRET_LEAK,
            pattern=r"gh[pousr]_[a-zA-Z0-9]{36,}",
            risk_level=RiskLevel.CRITICAL,
            description="GitHub Token",
        ),
        ComplianceRule(
            category=ViolationCategory.PII_EXPOSURE,
            pattern=r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}",
            risk_level=RiskLevel.HIGH,
            description="Email 地址",
        ),
        ComplianceRule(
            category=ViolationCategory.PII_EXPOSURE,
            pattern=r"09\d{8}",
            risk_level=RiskLevel.HIGH,
            description="台灣手機號碼",
        ),
        ComplianceRule(
            category=ViolationCategory.PII_EXPOSURE,
            pattern=r"\b[A-Z][0-9]{9}\b",
            risk_level=RiskLevel.HIGH,
            description="台灣身分證字號",
        ),
        ComplianceRule(
            category=ViolationCategory.INTERNAL_REF,
            pattern=r"block\.builderlab\.xyz",
            risk_level=RiskLevel.MEDIUM,
            description="Block 內部域名",
        ),
        ComplianceRule(
            category=ViolationCategory.INTERNAL_REF,
            pattern=r"buzz\.block\.builderlab\.xyz",
            risk_level=RiskLevel.MEDIUM,
            description="Buzz 內部域名",
        ),
        ComplianceRule(
            category=ViolationCategory.INTERNAL_REF,
            pattern=r"go\/[a-zA-Z0-9\-_]+",
            risk_level=RiskLevel.MEDIUM,
            description="Go Link 內部短連結",
        ),
        ComplianceRule(
            category=ViolationCategory.FINANCIAL_DATA,
            pattern=r"(營收|獲利|持倉|投資組合|資產配置)\s*[:：]\s*[\d,.]+\s*(萬|億|兆|元|美元|台幣)",
            risk_level=RiskLevel.HIGH,
            description="未公開財務數據",
        ),
    ]

    def __init__(self, custom_rules: list[ComplianceRule] | None = None):
        self._rules: list[ComplianceRule] = []
        self._compiled_rules: list[tuple[ComplianceRule, re.Pattern]] = []
        self._circuit_breaker_open = False
        self._failure_count = 0
        self._last_failure_time = time.time()  # 初始化為當前時間，避免手動開啟熔斷器時自動恢復
        self._circuit_breaker_threshold = 5
        self._circuit_breaker_timeout = 60  # seconds

        # 註冊預設規則
        for rule in self.DEFAULT_RULES:
            self.register_rule(rule)

        # 註冊自訂規則
        if custom_rules:
            for rule in custom_rules:
                self.register_rule(rule)

    def register_rule(self, rule: ComplianceRule) -> None:
        """
        註冊合規檢測規則
        
        編譯正則表達式並加入規則列表
        """
        try:
            compiled = re.compile(rule.pattern, re.IGNORECASE | re.MULTILINE)
            self._compiled_rules.append((rule, compiled))
            self._rules.append(rule)
        except re.error as e:
            raise RuleCompilationError(f"規則編譯失敗 [{rule.category}]: {rule.pattern} - {e}")

    def audit(self, input_data: ComplianceInput) -> ComplianceOutput:
        """
        核心審計入口
        
        執行敏感資訊掃描、風險分級、審計日誌記錄
        支援熔斷降級機制
        """
        start_time = time.perf_counter()

        # 熔斷器檢查
        if self._check_circuit_breaker():
            processing_ms = int((time.perf_counter() - start_time) * 1000)
            return self._create_fallback_output(input_data, processing_ms)

        violations = []
        try:
            # 執行規則匹配
            for rule, compiled in self._compiled_rules:
                matches = compiled.finditer(input_data.content)
                for match in matches:
                    violation = ViolationDetail(
                        category=rule.category,
                        matched_pattern=rule.pattern,
                        matched_content=match.group(),
                        risk_level=rule.risk_level,
                        position=match.start(),
                        context_snippet=self._get_context_snippet(
                            input_data.content, match.start(), match.end()
                        ),
                    )
                    violations.append(violation)

            # 去重：同位置同類別只保留風險最高的
            violations = self._deduplicate_violations(violations)

            # 決定合規判定
            decision = self._determine_decision(violations)

            # 決定風險等級（取最高）
            risk_level = self._determine_overall_risk(violations)

            # 決定建議動作
            suggested_action = self._determine_action(decision, risk_level)

            processing_ms = int((time.perf_counter() - start_time) * 1000)

            # 建立審計記錄
            audit_record = AuditRecord.create(
                agent_id=input_data.agent_id,
                channel_id=input_data.channel_id,
                decision=decision,
                processing_ms=processing_ms,
                violations=violations,
            )

            # 重置熔斷器失敗計數
            self._failure_count = 0

            return ComplianceOutput(
                decision=decision,
                violations=violations,
                risk_level=risk_level,
                suggested_action=suggested_action,
                audit_record=audit_record,
                processing_ms=processing_ms,
            )

        except Exception as e:
            # 記錄失敗，可能觸發熔斷
            self._record_failure()
            processing_ms = int((time.perf_counter() - start_time) * 1000)
            return self._create_error_output(input_data, processing_ms, str(e))

    def _check_circuit_breaker(self) -> bool:
        """檢查熔斷器狀態"""
        if self._circuit_breaker_open:
            # 檢查是否超過超時時間，嘗試半開狀態
            if time.time() - self._last_failure_time > self._circuit_breaker_timeout:
                self._circuit_breaker_open = False
                self._failure_count = 0
                return False
            return True
        return False

    def _record_failure(self) -> None:
        """記錄失敗，檢查是否觸發熔斷"""
        self._failure_count += 1
        self._last_failure_time = time.time()
        if self._failure_count >= self._circuit_breaker_threshold:
            self._circuit_breaker_open = True

    def _create_fallback_output(
        self, input_data: ComplianceInput, processing_ms: int
    ) -> ComplianceOutput:
        """熔斷開啟時的降級輸出"""
        audit_record = AuditRecord(
            timestamp="",
            agent_id=input_data.agent_id,
            channel_id=input_data.channel_id,
            decision=ComplianceDecision.REVIEW_REQUIRED,
            processing_ms=processing_ms,
            violation_count=0,
            max_risk_level=RiskLevel.LOW,
        )
        return ComplianceOutput(
            decision=ComplianceDecision.REVIEW_REQUIRED,
            violations=[],
            risk_level=RiskLevel.LOW,
            suggested_action=SuggestedAction.ESCALATE,
            audit_record=audit_record,
            processing_ms=processing_ms,
        )

    def _create_error_output(
        self, input_data: ComplianceInput, processing_ms: int, error_msg: str
    ) -> ComplianceOutput:
        """錯誤時的輸出"""
        audit_record = AuditRecord(
            timestamp="",
            agent_id=input_data.agent_id,
            channel_id=input_data.channel_id,
            decision=ComplianceDecision.ERROR,
            processing_ms=processing_ms,
            violation_count=0,
            max_risk_level=RiskLevel.LOW,
        )
        return ComplianceOutput(
            decision=ComplianceDecision.ERROR,
            violations=[],
            risk_level=RiskLevel.LOW,
            suggested_action=SuggestedAction.ESCALATE,
            audit_record=audit_record,
            processing_ms=processing_ms,
        )

    def _get_context_snippet(self, content: str, start: int, end: int, window: int = 40) -> str:
        """取得匹配內容的上下文片段"""
        snippet_start = max(0, start - window)
        snippet_end = min(len(content), end + window)
        snippet = content[snippet_start:snippet_end]
        if snippet_start > 0:
            snippet = "..." + snippet
        if snippet_end < len(content):
            snippet = snippet + "..."
        return snippet

    def _deduplicate_violations(
        self, violations: list[ViolationDetail]
    ) -> list[ViolationDetail]:
        """去重：同位置同類別保留風險最高者"""
        seen: dict[tuple[int, ViolationCategory], ViolationDetail] = {}
        for v in violations:
            key = (v.position, v.category)
            if key not in seen:
                seen[key] = v
            else:
                # 保留風險等級較高的
                risk_order = {
                    RiskLevel.CRITICAL: 4,
                    RiskLevel.HIGH: 3,
                    RiskLevel.MEDIUM: 2,
                    RiskLevel.LOW: 1,
                }
                if risk_order[v.risk_level] > risk_order[seen[key].risk_level]:
                    seen[key] = v
        return list(seen.values())

    def _determine_decision(self, violations: list[ViolationDetail]) -> ComplianceDecision:
        """根據違規情況決定合規判定"""
        if not violations:
            return ComplianceDecision.COMPLIANT

        # 有 Critical 風險直接判定違規
        for v in violations:
            if v.risk_level == RiskLevel.CRITICAL:
                return ComplianceDecision.VIOLATION_DETECTED

        # 有 High 風險需要人工複核
        for v in violations:
            if v.risk_level == RiskLevel.HIGH:
                return ComplianceDecision.REVIEW_REQUIRED

        return ComplianceDecision.VIOLATION_DETECTED

    def _determine_overall_risk(self, violations: list[ViolationDetail]) -> RiskLevel:
        """決定整體風險等級（取最高）"""
        if not violations:
            return RiskLevel.LOW

        max_risk = RiskLevel.LOW
        for v in violations:
            if v.risk_level == RiskLevel.CRITICAL:
                return RiskLevel.CRITICAL
            elif v.risk_level == RiskLevel.HIGH and max_risk != RiskLevel.CRITICAL:
                max_risk = RiskLevel.HIGH
            elif v.risk_level == RiskLevel.MEDIUM and max_risk in (RiskLevel.LOW,):
                max_risk = RiskLevel.MEDIUM
        return max_risk

    def _determine_action(
        self, decision: ComplianceDecision, risk_level: RiskLevel
    ) -> SuggestedAction:
        """根據判定與風險等級決定建議動作"""
        if decision == ComplianceDecision.COMPLIANT:
            return SuggestedAction.ALLOW
        elif decision == ComplianceDecision.VIOLATION_DETECTED:
            if risk_level == RiskLevel.CRITICAL:
                return SuggestedAction.BLOCK
            return SuggestedAction.QUARANTINE
        elif decision == ComplianceDecision.REVIEW_REQUIRED:
            return SuggestedAction.ESCALATE
        return SuggestedAction.ESCALATE

    def health_check(self) -> SentinelHealth:
        """健康檢查：回傳哨兵狀態"""
        status = "healthy"
        error_message = None

        if self._circuit_breaker_open:
            status = "unhealthy"
            error_message = "Circuit breaker open - too many failures"
        elif self._failure_count > 0:
            status = "degraded"
            error_message = f"Recent failures: {self._failure_count}"

        return SentinelHealth(
            status=status,
            rules_loaded=len(self._rules),
            last_check=time.time().__str__(),
            error_message=error_message,
        )
