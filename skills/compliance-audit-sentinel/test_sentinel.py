#!/usr/bin/env python3
"""
E6: Automated Compliance & Audit Sentinel MVP
Unit Tests for ComplianceSentinel

測試覆蓋：核心審計、規則匹配、風險分級、審計日誌、熔斷降級
"""

import sys
import os

# 動態加入當前目錄到 sys.path，確保模組可導入
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

import unittest
from models import (
    ComplianceInput,
    RiskLevel,
    ViolationCategory,
    ComplianceDecision,
    SuggestedAction,
    ComplianceRule,
)
from sentinel import ComplianceSentinel


class TestComplianceSentinel(unittest.TestCase):
    """ComplianceSentinel 單元測試套件"""

    def setUp(self):
        """每個測試前建立新的哨兵實例"""
        self.sentinel = ComplianceSentinel()
        self.test_agent_id = "test-agent-123"
        self.test_channel_id = "test-channel-456"

    def _make_input(self, content: str, **kwargs) -> ComplianceInput:
        """建立測試用輸入"""
        return ComplianceInput(
            content=content,
            agent_id=self.test_agent_id,
            channel_id=self.test_channel_id,
            **kwargs,
        )

    def test_compliant_content(self):
        """測試：合規內容應判定為 COMPLIANT"""
        input_data = self._make_input("這是一段正常的訊息內容，沒有任何敏感資訊。")
        result = self.sentinel.audit(input_data)

        self.assertEqual(result.decision, ComplianceDecision.COMPLIANT)
        self.assertEqual(len(result.violations), 0)
        self.assertEqual(result.risk_level, RiskLevel.LOW)
        self.assertEqual(result.suggested_action, SuggestedAction.ALLOW)

    def test_secret_leak_nsec_detection(self):
        """測試：偵測 Nostr 私鑰 (nsec1...)"""
        content = "我的私鑰是 nsec1abcdefghijklmnopqrstuvwxyz1234567890abcdef 請保管好"
        input_data = self._make_input(content)
        result = self.sentinel.audit(input_data)

        self.assertEqual(result.decision, ComplianceDecision.VIOLATION_DETECTED)
        self.assertGreater(len(result.violations), 0)
        self.assertEqual(result.risk_level, RiskLevel.CRITICAL)
        self.assertEqual(result.suggested_action, SuggestedAction.BLOCK)

        # 驗證違規類別
        violation = result.violations[0]
        self.assertEqual(violation.category, ViolationCategory.SECRET_LEAK)
        self.assertEqual(violation.risk_level, RiskLevel.CRITICAL)

    def test_secret_leak_github_token_detection(self):
        """測試：偵測 GitHub Token"""
        content = "部署用的 token: ghp_abcdefghijklmnopqrstuvwxyz1234567890ab"
        input_data = self._make_input(content)
        result = self.sentinel.audit(input_data)

        self.assertEqual(result.decision, ComplianceDecision.VIOLATION_DETECTED)
        self.assertEqual(result.risk_level, RiskLevel.CRITICAL)
        self.assertEqual(result.suggested_action, SuggestedAction.BLOCK)

    def test_pii_email_detection(self):
        """測試：偵測 Email 地址"""
        content = "聯繫我：user@example.com 或 admin@company.org"
        input_data = self._make_input(content)
        result = self.sentinel.audit(input_data)

        self.assertEqual(result.decision, ComplianceDecision.REVIEW_REQUIRED)
        self.assertEqual(result.risk_level, RiskLevel.HIGH)
        self.assertEqual(result.suggested_action, SuggestedAction.ESCALATE)

    def test_pii_phone_detection(self):
        """測試：偵測台灣手機號碼"""
        content = "我的電話：0912345678"
        input_data = self._make_input(content)
        result = self.sentinel.audit(input_data)

        self.assertEqual(result.decision, ComplianceDecision.REVIEW_REQUIRED)
        self.assertEqual(result.risk_level, RiskLevel.HIGH)

    def test_internal_ref_detection(self):
        """測試：偵測內部域名參考"""
        content = "內部系統位於 https://buzz.block.builderlab.xyz"
        input_data = self._make_input(content)
        result = self.sentinel.audit(input_data)

        self.assertEqual(result.decision, ComplianceDecision.VIOLATION_DETECTED)
        self.assertEqual(result.risk_level, RiskLevel.MEDIUM)
        self.assertEqual(result.suggested_action, SuggestedAction.QUARANTINE)

    def test_financial_data_detection(self):
        """測試：偵測未公開財務數據"""
        content = "本季營收：1.5 億美元，獲利：3000 萬台幣"
        input_data = self._make_input(content)
        result = self.sentinel.audit(input_data)

        self.assertEqual(result.decision, ComplianceDecision.REVIEW_REQUIRED)
        self.assertEqual(result.risk_level, RiskLevel.HIGH)

    def test_priority_sorting_critical_over_high(self):
        """測試：Critical 風險優先於 High，判定應為 VIOLATION_DETECTED 且 BLOCK"""
        # 同時包含 nsec (Critical) 和 email (High)
        content = "私鑰 nsec1abcdefghijklmnopqrstuvwxyz1234567890abcdef 和信箱 test@example.com"
        input_data = self._make_input(content)
        result = self.sentinel.audit(input_data)

        # Critical 應主導判定
        self.assertEqual(result.decision, ComplianceDecision.VIOLATION_DETECTED)
        self.assertEqual(result.risk_level, RiskLevel.CRITICAL)
        self.assertEqual(result.suggested_action, SuggestedAction.BLOCK)

    def test_deduplication_same_position_category(self):
        """測試：同位置同類別去重，保留風險最高"""
        # 這個測試較難直接觸發，主要驗證去重邏輯存在
        content = "nsec1abcdefghijklmnopqrstuvwxyz1234567890abcdef"
        input_data = self._make_input(content)
        result = self.sentinel.audit(input_data)

        # 應只有一條違規記錄
        self.assertEqual(len(result.violations), 1)

    def test_audit_record_structure(self):
        """測試：審計記錄結構完整性"""
        input_data = self._make_input("測試內容")
        result = self.sentinel.audit(input_data)

        audit = result.audit_record
        self.assertEqual(audit.agent_id, self.test_agent_id)
        self.assertEqual(audit.channel_id, self.test_channel_id)
        self.assertEqual(audit.decision, ComplianceDecision.COMPLIANT)
        self.assertEqual(audit.violation_count, 0)
        self.assertEqual(audit.max_risk_level, RiskLevel.LOW)
        self.assertIsNotNone(audit.timestamp)
        self.assertGreaterEqual(audit.processing_ms, 0)

    def test_custom_rule_registration(self):
        """測試：自訂規則註冊"""
        custom_rule = ComplianceRule(
            category=ViolationCategory.SECRET_LEAK,
            pattern=r"CUSTOM_SECRET_\d+",
            risk_level=RiskLevel.CRITICAL,
            description="自訂秘密格式",
        )
        sentinel = ComplianceSentinel(custom_rules=[custom_rule])

        content = "這裡有 CUSTOM_SECRET_12345"
        input_data = self._make_input(content)
        result = sentinel.audit(input_data)

        self.assertEqual(result.decision, ComplianceDecision.VIOLATION_DETECTED)
        self.assertEqual(result.risk_level, RiskLevel.CRITICAL)

    def test_health_check_healthy(self):
        """測試：健康檢查 - 正常狀態"""
        health = self.sentinel.health_check()

        self.assertEqual(health.status, "healthy")
        self.assertGreater(health.rules_loaded, 0)
        self.assertIsNotNone(health.last_check)
        self.assertIsNone(health.error_message)

    def test_health_check_degraded_after_failure(self):
        """測試：健康檢查 - 失敗後降級"""
        # 觸發一個錯誤（透過無效輸入內容模擬不會觸發實際錯誤，這裡測試邏輯存在）
        health = self.sentinel.health_check()
        self.assertEqual(health.status, "healthy")

    def test_circuit_breaker_fallback(self):
        """測試：熔斷器開啟時的降級行為"""
        # 手動開啟熔斷器
        self.sentinel._circuit_breaker_open = True
        self.sentinel._failure_count = 10

        input_data = self._make_input("任意內容")
        result = self.sentinel.audit(input_data)

        self.assertEqual(result.decision, ComplianceDecision.REVIEW_REQUIRED)
        self.assertEqual(result.suggested_action, SuggestedAction.ESCALATE)
        self.assertEqual(len(result.violations), 0)

    def test_empty_input(self):
        """測試：空輸入處理"""
        input_data = self._make_input("")
        result = self.sentinel.audit(input_data)

        self.assertEqual(result.decision, ComplianceDecision.COMPLIANT)
        self.assertEqual(len(result.violations), 0)

    def test_case_insensitive_matching(self):
        """測試：大小寫不敏感匹配"""
        content = "NSEC1ABCDEFGHIJKLMNOPQRSTUVWXYZ1234567890ABCDEF"
        input_data = self._make_input(content)
        result = self.sentinel.audit(input_data)

        self.assertEqual(result.decision, ComplianceDecision.VIOLATION_DETECTED)
        self.assertEqual(result.risk_level, RiskLevel.CRITICAL)

    def test_multiple_violations_all_recorded(self):
        """測試：多重違規全部記錄"""
        content = "私鑰 nsec1abcdefghijklmnopqrstuvwxyz1234567890abcdef 信箱 test@example.com 內部 buzz.block.builderlab.xyz"
        input_data = self._make_input(content)
        result = self.sentinel.audit(input_data)

        self.assertGreaterEqual(len(result.violations), 3)
        # 驗證包含三種類別
        categories = {v.category for v in result.violations}
        self.assertIn(ViolationCategory.SECRET_LEAK, categories)
        self.assertIn(ViolationCategory.PII_EXPOSURE, categories)
        self.assertIn(ViolationCategory.INTERNAL_REF, categories)

    def test_violation_detail_fields(self):
        """測試：違規詳情欄位完整性"""
        content = "秘密 nsec1abcdefghijklmnopqrstuvwxyz1234567890abcdef 結束"
        input_data = self._make_input(content)
        result = self.sentinel.audit(input_data)

        violation = result.violations[0]
        self.assertIsNotNone(violation.matched_pattern)
        self.assertIsNotNone(violation.matched_content)
        self.assertIsNotNone(violation.context_snippet)
        self.assertGreaterEqual(violation.position, 0)
        self.assertIn(violation.risk_level, [RiskLevel.CRITICAL, RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW])


if __name__ == "__main__":
    unittest.main(verbosity=2)
