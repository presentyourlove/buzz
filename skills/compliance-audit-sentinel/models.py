#!/usr/bin/env python3
"""
E6: Automated Compliance & Audit Sentinel MVP
Data Models for Compliance Sentinel

資料模型：ComplianceDecision、ViolationDetail、RiskLevel、SuggestedAction、AuditRecord
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any
import json


class RiskLevel(str, Enum):
    """風險等級四級分類"""
    CRITICAL = "Critical"
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


class ViolationCategory(str, Enum):
    """違規類別矩陣"""
    SECRET_LEAK = "SECRET_LEAK"
    PII_EXPOSURE = "PII_EXPOSURE"
    INTERNAL_REF = "INTERNAL_REF"
    FINANCIAL_DATA = "FINANCIAL_DATA"


class ComplianceDecision(str, Enum):
    """合規判定結果"""
    COMPLIANT = "COMPLIANT"
    VIOLATION_DETECTED = "VIOLATION_DETECTED"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    ERROR = "ERROR"


class SuggestedAction(str, Enum):
    """建議動作四態"""
    ALLOW = "ALLOW"
    BLOCK = "BLOCK"
    QUARANTINE = "QUARANTINE"
    ESCALATE = "ESCALATE"


@dataclass
class ViolationDetail:
    """違規詳情"""
    category: ViolationCategory
    matched_pattern: str
    matched_content: str
    risk_level: RiskLevel
    position: int
    context_snippet: str


@dataclass
class ComplianceInput:
    """審計輸入結構"""
    content: str
    agent_id: str
    channel_id: str
    context_tags: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> str:
        return json.dumps({
            "content": self.content,
            "agent_id": self.agent_id,
            "channel_id": self.channel_id,
            "context_tags": self.context_tags,
            "metadata": self.metadata
        }, ensure_ascii=False)


@dataclass
class ComplianceOutput:
    """審計輸出結構"""
    decision: ComplianceDecision
    violations: list[ViolationDetail]
    risk_level: RiskLevel
    suggested_action: SuggestedAction
    audit_record: "AuditRecord"
    processing_ms: int


@dataclass
class AuditRecord:
    """審計日誌記錄"""
    timestamp: str
    agent_id: str
    channel_id: str
    decision: ComplianceDecision
    processing_ms: int
    violation_count: int
    max_risk_level: RiskLevel

    @classmethod
    def create(cls, agent_id: str, channel_id: str, decision: ComplianceDecision,
               processing_ms: int, violations: list[ViolationDetail]) -> "AuditRecord":
        max_risk = RiskLevel.LOW
        for v in violations:
            if v.risk_level == RiskLevel.CRITICAL:
                max_risk = RiskLevel.CRITICAL
                break
            elif v.risk_level == RiskLevel.HIGH and max_risk != RiskLevel.CRITICAL:
                max_risk = RiskLevel.HIGH
            elif v.risk_level == RiskLevel.MEDIUM and max_risk == RiskLevel.LOW:
                max_risk = RiskLevel.MEDIUM

        return cls(
            timestamp=datetime.utcnow().isoformat() + "Z",
            agent_id=agent_id,
            channel_id=channel_id,
            decision=decision,
            processing_ms=processing_ms,
            violation_count=len(violations),
            max_risk_level=max_risk
        )


@dataclass
class ComplianceRule:
    """合規檢測規則"""
    category: ViolationCategory
    pattern: str
    risk_level: RiskLevel
    description: str
    is_regex: bool = True


@dataclass
class SentinelHealth:
    """哨兵健康狀態"""
    status: str  # "healthy", "degraded", "unhealthy"
    rules_loaded: int
    last_check: str
    error_message: str | None = None


class ComplianceSentinelError(Exception):
    """合規哨兵基礎異常"""
    pass


class RuleCompilationError(ComplianceSentinelError):
    """規則編譯失敗"""
    pass


class AuditWriteError(ComplianceSentinelError):
    """審計寫入失敗"""
    pass
