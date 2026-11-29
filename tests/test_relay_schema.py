"""
Relay Message Bus - Structured Envelope & qa-guard Contract Verification Tests
對應：後台架構進化項目 A2

驗收標準：
1. 錯誤格式信封拒收並回傳 400 錯誤。
2. 標準結構化信封 (mentions: string[], payload: object) 100% 決定性喚醒目標特工 (如 Honey2)。
3. Legacy 文字通知相容轉換。
"""

import unittest
import json
import uuid
import time
from typing import Dict, Any, List, Optional, Tuple

class RelayContractValidator:
    """qa-guard 訊息信封合約檢驗中間件"""

    REQUIRED_FIELDS = ["trace_id", "sender", "mentions", "intent", "payload"]

    @classmethod
    def validate_envelope(cls, raw: Any) -> Tuple[int, Dict[str, Any]]:
        """
        驗證訊息信封合約
        :return: (http_status, parsed_envelope_or_error)
        """
        if not isinstance(raw, dict):
            return 400, {"error": "Root must be a JSON object", "code": "INVALID_ROOT"}

        for field in cls.REQUIRED_FIELDS:
            if field not in raw:
                return 400, {"error": f"Missing required field: '{field}'", "code": "MISSING_FIELD", "field": field}

        # trace_id
        if not isinstance(raw["trace_id"], str) or not raw["trace_id"].strip():
            return 400, {"error": "'trace_id' must be a non-empty string", "code": "INVALID_TRACE_ID"}

        # sender
        if not isinstance(raw["sender"], str) or not raw["sender"].strip():
            return 400, {"error": "'sender' must be a non-empty string", "code": "INVALID_SENDER"}

        # mentions (must be list of strings)
        if not isinstance(raw["mentions"], list):
            return 400, {"error": "'mentions' must be an array of agent names", "code": "INVALID_MENTIONS"}

        clean_mentions = []
        for m in raw["mentions"]:
            if not isinstance(m, str) or not m.strip():
                return 400, {"error": "Each mention must be a valid non-empty string", "code": "INVALID_MENTION_ITEM"}
            clean_mentions.append(m.strip().lstrip("@"))

        # intent
        if not isinstance(raw["intent"], str) or not raw["intent"].strip():
            return 400, {"error": "'intent' must be a non-empty string", "code": "INVALID_INTENT"}

        # payload (must be dict)
        if not isinstance(raw["payload"], dict):
            return 400, {"error": "'payload' must be a JSON object", "code": "INVALID_PAYLOAD"}

        envelope = {
            "spec_version": str(raw.get("spec_version", "2.0")),
            "trace_id": raw["trace_id"].strip(),
            "sender": raw["sender"].strip(),
            "mentions": clean_mentions,
            "intent": raw["intent"].strip(),
            "channel_id": raw.get("channel_id"),
            "timestamp": int(raw.get("timestamp") or time.time()),
            "payload": raw["payload"]
        }
        return 200, envelope

    @classmethod
    def should_wake_agent(cls, envelope: Dict[str, Any], agent_name: str) -> bool:
        """決定性特工喚醒判定（淘汰弱脆弱自然語言 @ 正則）"""
        target = agent_name.strip().lstrip("@").lower()
        return any(m.lower() == target for m in envelope.get("mentions", []))

    @classmethod
    def wrap_legacy_text(cls, sender: str, text: str, channel_id: Optional[str] = None) -> Dict[str, Any]:
        """向後相容包裝"""
        mentions = []
        for word in text.split():
            if word.startswith("@") and len(word) > 1:
                clean = "".join(c for c in word if c.isalnum() or c == "_")
                if clean:
                    mentions.append(clean)

        return {
            "spec_version": "2.0",
            "trace_id": f"legacy-{uuid.uuid4().hex[:12]}",
            "sender": sender,
            "mentions": mentions,
            "intent": "LEGACY_TEXT_NOTIFICATION",
            "channel_id": channel_id,
            "timestamp": int(time.time()),
            "payload": {
                "raw_text": text,
                "legacy_fallback": True
            }
        }


class TestRelaySchemaContract(unittest.TestCase):
    """A2 合約測試套件"""

    def test_valid_structured_envelope(self):
        valid_input = {
            "spec_version": "2.0",
            "trace_id": "tr-20261129-001",
            "sender": "Honey",
            "mentions": ["Honey2", "@Fizz"],
            "intent": "TASK_NOTIFICATION",
            "channel_id": "5ca019f6-1a27-592a-b015-4baf0eb33572",
            "payload": {
                "task_id": "A2",
                "summary": "執行訊息信封架構升級"
            }
        }
        status, res = RelayContractValidator.validate_envelope(valid_input)
        self.assertEqual(status, 200)
        self.assertEqual(res["mentions"], ["Honey2", "Fizz"])
        # 100% 精準喚醒 Honey2
        self.assertTrue(RelayContractValidator.should_wake_agent(res, "Honey2"))
        self.assertTrue(RelayContractValidator.should_wake_agent(res, "@Honey2"))
        self.assertTrue(RelayContractValidator.should_wake_agent(res, "fizz"))
        self.assertFalse(RelayContractValidator.should_wake_agent(res, "Pollen"))

    def test_reject_missing_mentions_400(self):
        bad_input = {
            "trace_id": "tr-bad-1",
            "sender": "Honey",
            "intent": "BROADCAST",
            "payload": {"msg": "忘記寫 mentions"}
        }
        status, res = RelayContractValidator.validate_envelope(bad_input)
        self.assertEqual(status, 400)
        self.assertEqual(res["code"], "MISSING_FIELD")
        self.assertEqual(res["field"], "mentions")

    def test_reject_non_object_payload_400(self):
        bad_input = {
            "trace_id": "tr-bad-2",
            "sender": "Honey",
            "mentions": ["Honey2"],
            "intent": "BROADCAST",
            "payload": "純字串非物件"
        }
        status, res = RelayContractValidator.validate_envelope(bad_input)
        self.assertEqual(status, 400)
        self.assertEqual(res["code"], "INVALID_PAYLOAD")

    def test_legacy_text_graceful_upgrade(self):
        text = "主理人好！請 @Honey2 查核 A2 規格，並通知 @Sentry 進行門禁檢驗。"
        envelope = RelayContractValidator.wrap_legacy_text("Fizz", text)
        status, validated = RelayContractValidator.validate_envelope(envelope)
        self.assertEqual(status, 200)
        self.assertTrue(RelayContractValidator.should_wake_agent(validated, "Honey2"))
        self.assertTrue(RelayContractValidator.should_wake_agent(validated, "Sentry"))
        self.assertFalse(RelayContractValidator.should_wake_agent(validated, "Wax"))


if __name__ == "__main__":
    unittest.main()
