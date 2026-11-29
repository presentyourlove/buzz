//! Structured Message Envelope Specification v2.0
//!
//! Eliminates fragile natural language `@` mentions with deterministic structured routing.
//! Validates event schema before dispatching on the Relay / EventBus.

use serde::{Deserialize, Serialize};
use serde_json::Value;

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct StructuredEnvelope {
    #[serde(default = "default_spec_version")]
    pub spec_version: String,

    pub trace_id: String,
    pub sender: String,
    pub mentions: Vec<String>,
    pub intent: String,

    #[serde(default)]
    pub channel_id: Option<String>,

    pub timestamp: u64,
    pub payload: Value,
}

fn default_spec_version() -> String {
    "2.0".to_string()
}

#[derive(Debug, Clone, PartialEq, Eq, thiserror::Error)]
pub enum EnvelopeError {
    #[error("Missing or invalid 'trace_id'")]
    MissingTraceId,
    #[error("Missing or invalid 'sender'")]
    MissingSender,
    #[error("Missing or invalid 'mentions' array (must contain target agent names)")]
    InvalidMentions,
    #[error("Missing or invalid 'intent'")]
    MissingIntent,
    #[error("Missing or non-object 'payload'")]
    InvalidPayload,
    #[error("JSON deserialization error: {0}")]
    JsonError(String),
}

impl StructuredEnvelope {
    /// Validates raw JSON Value against the mandatory Structured Envelope Contract
    pub fn validate(val: &Value) -> Result<Self, EnvelopeError> {
        let obj = val.as_object().ok_or(EnvelopeError::JsonError("Root must be a JSON object".into()))?;

        // 1. Validate trace_id
        let trace_id = obj.get("trace_id")
            .and_then(|v| v.as_str())
            .filter(|s| !s.trim().is_empty())
            .ok_or(EnvelopeError::MissingTraceId)?
            .to_string();

        // 2. Validate sender
        let sender = obj.get("sender")
            .and_then(|v| v.as_str())
            .filter(|s| !s.trim().is_empty())
            .ok_or(EnvelopeError::MissingSender)?
            .to_string();

        // 3. Validate mentions (must be array)
        let mentions_val = obj.get("mentions").ok_or(EnvelopeError::InvalidMentions)?;
        let mentions_arr = mentions_val.as_array().ok_or(EnvelopeError::InvalidMentions)?;
        let mut mentions = Vec::new();
        for m in mentions_arr {
            let m_str = m.as_str().ok_or(EnvelopeError::InvalidMentions)?;
            mentions.push(m_str.trim().trim_start_matches('@').to_string());
        }

        // 4. Validate intent
        let intent = obj.get("intent")
            .and_then(|v| v.as_str())
            .filter(|s| !s.trim().is_empty())
            .ok_or(EnvelopeError::MissingIntent)?
            .to_string();

        // 5. Validate payload (must be object)
        let payload = obj.get("payload").ok_or(EnvelopeError::InvalidPayload)?;
        if !payload.is_object() {
            return Err(EnvelopeError::InvalidPayload);
        }

        let channel_id = obj.get("channel_id").and_then(|v| v.as_str()).map(|s| s.to_string());
        let timestamp = obj.get("timestamp")
            .and_then(|v| v.as_u64())
            .unwrap_or_else(|| {
                std::time::SystemTime::now()
                    .duration_since(std::time::UNIX_EPOCH)
                    .unwrap_or_default()
                    .as_secs()
            });

        let spec_version = obj.get("spec_version")
            .and_then(|v| v.as_str())
            .unwrap_or("2.0")
            .to_string();

        Ok(Self {
            spec_version,
            trace_id,
            sender,
            mentions,
            intent,
            channel_id,
            timestamp,
            payload: payload.clone(),
        })
    }

    /// Checks if a specific agent is targeted in mentions
    pub fn is_mentioned(&self, agent_name: &str) -> bool {
        let clean_name = agent_name.trim().trim_start_matches('@').to_lowercase();
        self.mentions.iter().any(|m| m.to_lowercase() == clean_name)
    }

    /// Legacy compat: Converts old plain text into a structured envelope
    pub fn from_legacy_text(sender: &str, text: &str, channel_id: Option<String>) -> Self {
        // Extract @mentions
        let mut mentions = Vec::new();
        for word in text.split_whitespace() {
            if word.starts_with('@') && word.len() > 1 {
                let clean = word.trim_matches(|c: char| !c.is_alphanumeric() && c != '_');
                if !clean.is_empty() {
                    mentions.push(clean.to_string());
                }
            }
        }

        Self {
            spec_version: "2.0".to_string(),
            trace_id: uuid_simple(),
            sender: sender.to_string(),
            mentions,
            intent: "LEGACY_TEXT_NOTIFICATION".to_string(),
            channel_id,
            timestamp: std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap_or_default()
                .as_secs(),
            payload: serde_json::json!({
                "raw_text": text,
                "legacy_fallback": true
            }),
        }
    }
}

fn uuid_simple() -> String {
    let now = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    format!("trace-{:x}", now)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn test_valid_envelope() {
        let raw = json!({
            "trace_id": "test-123",
            "sender": "Honey",
            "mentions": ["Honey2", "@Fizz"],
            "intent": "EVOLUTION_PROPOSAL_DISPATCH",
            "payload": {
                "proposal_id": "20261129",
                "summary": "每日進化研報"
            }
        });

        let env = StructuredEnvelope::validate(&raw).expect("Valid envelope must parse");
        assert_eq!(env.spec_version, "2.0");
        assert_eq!(env.sender, "Honey");
        assert_eq!(env.mentions, vec!["Honey2", "Fizz"]);
        assert!(env.is_mentioned("Honey2"));
        assert!(env.is_mentioned("@Honey2"));
        assert!(env.is_mentioned("fizz"));
        assert!(!env.is_mentioned("Pollen"));
    }

    #[test]
    fn test_invalid_envelope_rejected() {
        // Missing mentions
        let raw = json!({
            "trace_id": "test-123",
            "sender": "Honey",
            "intent": "TEST",
            "payload": {}
        });
        assert_eq!(StructuredEnvelope::validate(&raw), Err(EnvelopeError::InvalidMentions));

        // Payload is not object
        let raw2 = json!({
            "trace_id": "test-123",
            "sender": "Honey",
            "mentions": ["Honey2"],
            "intent": "TEST",
            "payload": "invalid string payload"
        });
        assert_eq!(StructuredEnvelope::validate(&raw2), Err(EnvelopeError::InvalidPayload));
    }

    #[test]
    fn test_legacy_text_conversion() {
        let legacy = "報告主理人，@Honey2 請接手執行 A2 驗證任務，抄送 @Fizz。";
        let env = StructuredEnvelope::from_legacy_text("Honey", legacy, Some("chan-1".into()));
        assert!(env.is_mentioned("Honey2"));
        assert!(env.is_mentioned("Fizz"));
        assert!(!env.is_mentioned("Pollen"));
        assert_eq!(env.intent, "LEGACY_TEXT_NOTIFICATION");
    }
}
