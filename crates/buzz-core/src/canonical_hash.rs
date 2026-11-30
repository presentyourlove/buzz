//! Canonical Event Hash (CEH) 規格化事件雜湊模組
//! 為所有輸入事件計算決定性 (Deterministic) 的 SHA-256 唯一指紋，杜絕重複投遞與語意衝突
#![allow(missing_docs)]

use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

/// 規範化事件負載 (僅包含決定性業務欄位，排除非同步接收時間與本地元資料)
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct CanonicalEventPayload<'a> {
    pub sender: &'a str,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub channel_id: Option<&'a str>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub thread_id: Option<&'a str>,
    pub kind: u64,
    pub content: &'a str,
    pub created_at: u64,
}

impl<'a> CanonicalEventPayload<'a> {
    /// 計算 Canonical Event Hash (CEH)
    /// 回傳 64 字元的十六進位 SHA-256 字串
    pub fn compute_ceh(&self) -> String {
        let mut hasher = Sha256::new();
        // 嚴格規範化序列化 (Canonical Serialization)
        hasher.update(b"CEH_V1:");
        hasher.update(self.sender.as_bytes());
        hasher.update(b"|");
        if let Some(ch) = self.channel_id {
            hasher.update(ch.as_bytes());
        }
        hasher.update(b"|");
        if let Some(th) = self.thread_id {
            hasher.update(th.as_bytes());
        }
        hasher.update(b"|");
        hasher.update(self.kind.to_string().as_bytes());
        hasher.update(b"|");
        hasher.update(self.created_at.to_string().as_bytes());
        hasher.update(b"|");
        hasher.update(self.content.as_bytes());

        hex::encode(hasher.finalize())
    }

    /// 驗證給定的 CEH 是否與內容完全相符
    pub fn verify_ceh(&self, expected_ceh: &str) -> bool {
        self.compute_ceh().eq_ignore_ascii_case(expected_ceh)
    }
}

/// 從 nostr::Event 計算 CEH
pub fn compute_nostr_ceh(event: &nostr::Event) -> String {
    // 提取 channel_id 或 thread_id (從 tags)
    let mut channel_id = None;
    let mut thread_id = None;

    for tag in event.tags.iter() {
        let tag_slice = tag.as_slice();
        if tag_slice.len() >= 2 {
            if tag_slice[0] == "h" || tag_slice[0] == "channel" {
                channel_id = Some(tag_slice[1].as_str());
            } else if tag_slice[0] == "e" && tag_slice.len() >= 4 && tag_slice[3] == "root" {
                thread_id = Some(tag_slice[1].as_str());
            } else if tag_slice[0] == "e" && thread_id.is_none() {
                thread_id = Some(tag_slice[1].as_str());
            }
        }
    }

    let payload = CanonicalEventPayload {
        sender: &event.pubkey.to_hex(),
        channel_id,
        thread_id,
        kind: event.kind.as_u16() as u64,
        content: &event.content,
        created_at: event.created_at.as_secs(),
    };

    payload.compute_ceh()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_ceh_determinism() {
        let p1 = CanonicalEventPayload {
            sender: "pubkey_123",
            channel_id: Some("chan_abc"),
            thread_id: Some("thread_xyz"),
            kind: 1,
            content: "Hello Buzz",
            created_at: 1795841000,
        };

        let p2 = CanonicalEventPayload {
            sender: "pubkey_123",
            channel_id: Some("chan_abc"),
            thread_id: Some("thread_xyz"),
            kind: 1,
            content: "Hello Buzz",
            created_at: 1795841000,
        };

        let ceh1 = p1.compute_ceh();
        let ceh2 = p2.compute_ceh();

        assert_eq!(ceh1, ceh2);
        assert_eq!(ceh1.len(), 64);
        assert!(p1.verify_ceh(&ceh1));
    }

    #[test]
    fn test_ceh_difference_on_tampering() {
        let p1 = CanonicalEventPayload {
            sender: "pubkey_123",
            channel_id: Some("chan_abc"),
            thread_id: Some("thread_xyz"),
            kind: 1,
            content: "Original Content",
            created_at: 1795841000,
        };

        let p2 = CanonicalEventPayload {
            sender: "pubkey_123",
            channel_id: Some("chan_abc"),
            thread_id: Some("thread_xyz"),
            kind: 1,
            content: "Tampered Content",
            created_at: 1795841000,
        };

        assert_ne!(p1.compute_ceh(), p2.compute_ceh());
    }
}
