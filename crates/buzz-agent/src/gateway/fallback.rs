//! 降級備援引擎模組 (Graceful Degradation & Fallback Chain)
//! 當主模型遇 429 或連線中斷時，依序降級至備用端點或本地 GGUF 節點

use serde::{Deserialize, Serialize};
use std::sync::atomic::{AtomicU32, Ordering};
use std::sync::Arc;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum ModelTier {
    /// 第一級：主模型 (Primary: OpenRouter 旗艦模型)
    Primary,
    /// 第二級：快速備援 (Secondary: Google Gemini / NVIDIA Integrate)
    Secondary,
    /// 第三級：本機輕量模型 (Local GGUF via llama.cpp / Ollama)
    LocalGguf,
    /// 第四級：離線降級純文字總結模式 (Offline Fallback Echo)
    OfflineSafe,
}

#[derive(Debug, Clone)]
pub struct FallbackNode {
    pub tier: ModelTier,
    pub name: String,
    pub endpoint: String,
    pub model_id: String,
}

#[derive(Debug, Clone)]
pub struct FallbackEngine {
    nodes: Vec<FallbackNode>,
    consecutive_failures: Arc<AtomicU32>,
    failure_threshold: u32,
}

impl FallbackEngine {
    pub fn new(nodes: Vec<FallbackNode>, failure_threshold: u32) -> Self {
        Self {
            nodes,
            consecutive_failures: Arc::new(AtomicU32::new(0)),
            failure_threshold: failure_threshold.max(1),
        }
    }

    /// 根據目前失敗累積次數，自動判定當前推薦的 ModelTier
    pub fn select_active_node(&self) -> Option<&FallbackNode> {
        if self.nodes.is_empty() {
            return None;
        }

        let fails = self.consecutive_failures.load(Ordering::SeqCst);
        let tier_index = (fails / self.failure_threshold) as usize;

        if tier_index < self.nodes.len() {
            Some(&self.nodes[tier_index])
        } else {
            // 超過所有備用端點時，停留在最後一層 (通常為 Local GGUF 或 Offline)
            self.nodes.last()
        }
    }

    /// 記錄呼叫成功，重置失敗計數器並切回 Primary
    pub fn record_success(&self) {
        self.consecutive_failures.store(0, Ordering::SeqCst);
    }

    /// 記錄呼叫失敗，遞增連續失敗計數器
    pub fn record_failure(&self) -> u32 {
        self.consecutive_failures.fetch_add(1, Ordering::SeqCst) + 1
    }

    pub fn current_failures(&self) -> u32 {
        self.consecutive_failures.load(Ordering::SeqCst)
    }

    /// 產生預設的多層級備援清單
    pub fn default_chain() -> Self {
        let nodes = vec![
            FallbackNode {
                tier: ModelTier::Primary,
                name: "OpenRouter-Primary".to_string(),
                endpoint: "https://openrouter.ai/api/v1".to_string(),
                model_id: "nvidia/nemotron-3-ultra-550b-a55b:free".to_string(),
            },
            FallbackNode {
                tier: ModelTier::Secondary,
                name: "Gemini-Fallback".to_string(),
                endpoint: "https://generativelanguage.googleapis.com/v1beta".to_string(),
                model_id: "models/gemini-2.5-flash".to_string(),
            },
            FallbackNode {
                tier: ModelTier::LocalGguf,
                name: "Local-GGUF-Runner".to_string(),
                endpoint: "http://127.0.0.1:11434/v1".to_string(),
                model_id: "qwen2.5-coder:7b".to_string(),
            },
            FallbackNode {
                tier: ModelTier::OfflineSafe,
                name: "Offline-Safe-Mock".to_string(),
                endpoint: "http://127.0.0.1:18888/offline-echo".to_string(),
                model_id: "offline-mock".to_string(),
            },
        ];

        Self::new(nodes, 3)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_fallback_progression() {
        let engine = FallbackEngine::default_chain();

        // 初始狀態為 Primary
        assert_eq!(engine.select_active_node().unwrap().tier, ModelTier::Primary);

        // 失敗 1~2 次仍處於 Primary
        engine.record_failure();
        engine.record_failure();
        assert_eq!(engine.select_active_node().unwrap().tier, ModelTier::Primary);

        // 達到第 3 次失敗，自動降級至 Secondary
        engine.record_failure();
        assert_eq!(engine.select_active_node().unwrap().tier, ModelTier::Secondary);

        // 再累積 3 次失敗，降級至 LocalGguf
        engine.record_failure();
        engine.record_failure();
        engine.record_failure();
        assert_eq!(engine.select_active_node().unwrap().tier, ModelTier::LocalGguf);

        // 一旦成功，立即自癒恢復至 Primary
        engine.record_success();
        assert_eq!(engine.select_active_node().unwrap().tier, ModelTier::Primary);
    }
}
