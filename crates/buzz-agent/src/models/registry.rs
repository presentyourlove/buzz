use std::collections::HashMap;
use std::sync::{Arc, RwLock};
use tracing::{info, warn};

/// 候選模型定義
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ModelCandidate {
    pub provider: String,
    pub model_id: String,
    pub priority: u8,
    pub is_healthy: bool,
    pub failure_count: u32,
    pub last_error: Option<String>,
}

impl ModelCandidate {
    pub fn new(provider: impl Into<String>, model_id: impl Into<String>, priority: u8) -> Self {
        Self {
            provider: provider.into(),
            model_id: model_id.into(),
            priority,
            is_healthy: true,
            failure_count: 0,
            last_error: None,
        }
    }
}

/// 降級鏈實體
#[derive(Debug, Clone)]
pub struct ModelFallbackChain {
    pub role_or_alias: String,
    pub candidates: Vec<ModelCandidate>,
}

impl ModelFallbackChain {
    pub fn new(role_or_alias: impl Into<String>) -> Self {
        Self {
            role_or_alias: role_or_alias.into(),
            candidates: Vec::new(),
        }
    }

    pub fn with_candidate(mut self, candidate: ModelCandidate) -> Self {
        self.candidates.push(candidate);
        self.candidates.sort_by_key(|c| c.priority);
        self
    }

    /// 取得目前最高優先順序且健康的候選模型
    pub fn get_active_model(&self) -> Option<&ModelCandidate> {
        self.candidates.iter().find(|c| c.is_healthy)
    }

    /// 標記模型異常並自動觸發降級
    pub fn mark_failure(&mut self, model_id: &str, error_msg: &str) -> Option<&ModelCandidate> {
        if let Some(pos) = self.candidates.iter().position(|c| c.model_id == model_id) {
            self.candidates[pos].failure_count += 1;
            self.candidates[pos].last_error = Some(error_msg.to_string());
            
            // 若為 404 或連續失敗 2 次以上，標記為不健康
            if error_msg.contains("404") || error_msg.contains("NotFound") || self.candidates[pos].failure_count >= 2 {
                self.candidates[pos].is_healthy = false;
                warn!(
                    role = %self.role_or_alias,
                    failed_model = %model_id,
                    error = %error_msg,
                    "【A1 模型註冊表】模型被標記為不健康，啟動自動降級鏈"
                );
            }
        }

        // 返回降級後的下一個可用健康模型
        let next = self.get_active_model();
        if let Some(ref m) = next {
            info!(
                role = %self.role_or_alias,
                fallback_model = %m.model_id,
                fallback_provider = %m.provider,
                "【A1 模型註冊表】已切換至備援模型"
            );
        } else {
            warn!(role = %self.role_or_alias, "【A1 模型註冊表】降級鏈中所有候選模型均已耗盡！");
        }
        next
    }

    /// 重置健康狀態（用於定期探活恢復）
    pub fn reset_health(&mut self) {
        for c in &mut self.candidates {
            c.is_healthy = true;
            c.failure_count = 0;
            c.last_error = None;
        }
    }
}

/// 動態模型註冊表服務 (Thread-safe Singleton / Service)
#[derive(Debug, Clone)]
pub struct ModelRegistry {
    chains: Arc<RwLock<HashMap<String, ModelFallbackChain>>>,
}

impl Default for ModelRegistry {
    fn default() -> Self {
        Self::new()
    }
}

impl ModelRegistry {
    pub fn new() -> Self {
        let registry = Self {
            chains: Arc::new(RwLock::new(HashMap::new())),
        };
        registry.init_default_chains();
        registry
    }

    /// 預設載入 Honey2、Sentry、Fizz、Pollen 等特工之降級推薦鏈
    fn init_default_chains(&self) {
        let mut map = self.chains.write().unwrap();

        // Honey2 降級鏈：旗艦 550b -> Lightning -> Gemini 3.1 Flash Lite -> 本地代理
        let honey2_chain = ModelFallbackChain::new("Honey2")
            .with_candidate(ModelCandidate::new("nvidia", "nvidia/nemotron-3-ultra-550b-a55b:free", 1))
            .with_candidate(ModelCandidate::new("nvidia", "nvidia/nemotron-3.5-lightning:free", 2))
            .with_candidate(ModelCandidate::new("google", "models/gemini-3.1-flash-lite", 3))
            .with_candidate(ModelCandidate::new("local", "http://127.0.0.1:8888/v1", 4));
        map.insert("Honey2".to_string(), honey2_chain);

        // Sentry 降級鏈：Lightning -> Nemotron -> Gemini
        let sentry_chain = ModelFallbackChain::new("Sentry")
            .with_candidate(ModelCandidate::new("nvidia", "nvidia/nemotron-3.5-lightning:free", 1))
            .with_candidate(ModelCandidate::new("nvidia", "nvidia/nemotron-3-ultra-550b-a55b:free", 2))
            .with_candidate(ModelCandidate::new("google", "models/gemini-3.1-flash-lite", 3));
        map.insert("Sentry".to_string(), sentry_chain);

        // 通用預設降級鏈
        let default_chain = ModelFallbackChain::new("default")
            .with_candidate(ModelCandidate::new("google", "models/gemini-3.1-flash-lite", 1))
            .with_candidate(ModelCandidate::new("nvidia", "nvidia/nemotron-3.5-lightning:free", 2));
        map.insert("default".to_string(), default_chain);

        // Wax 與投資部三特工（Nectar, Comb, Royal）降級鏈：OpenRouter 首選 -> NIM 存活後備 -> Gemini Lite
        let extra_specs = [
            (
                "Wax",
                "nvidia/nemotron-3.5-super-vl:free",
                "nvidia/nemotron-3.5-super-vl-120b-a12b",
            ),
            (
                "Nectar",
                "inclusionai/ling-3.2-flash:free",
                "moonshotai/kimi-k3.1-pro",
            ),
            (
                "Comb",
                "baidu/ernie-5.5-flash-preview:free",
                "z-ai/glm-5.3-flash",
            ),
            (
                "Royal",
                "google/gemma-4-31b-it:free",
                "google/gemma-4-31b-it",
            ),
        ];
        for (role, primary, nim_fallback) in extra_specs {
            let chain = ModelFallbackChain::new(role)
                .with_candidate(ModelCandidate::new("openrouter", primary, 1))
                .with_candidate(ModelCandidate::new("nvidia", nim_fallback, 2))
                .with_candidate(ModelCandidate::new("google", "models/gemini-3.1-flash-lite", 3));
            map.insert(role.to_string(), chain);
        }
    }

    /// 註冊或更新指定角色之降級鏈
    pub fn register_chain(&self, chain: ModelFallbackChain) {
        let mut map = self.chains.write().unwrap();
        map.insert(chain.role_or_alias.clone(), chain);
    }

    /// 解析取得指定角色目前可用的模型
    pub fn resolve_model(&self, role_or_alias: &str) -> Option<ModelCandidate> {
        let map = self.chains.read().unwrap();
        if let Some(chain) = map.get(role_or_alias) {
            chain.get_active_model().cloned()
        } else if let Some(chain) = map.get("default") {
            chain.get_active_model().cloned()
        } else {
            None
        }
    }

    /// 回報模型呼叫失敗，執行自動降級
    pub fn report_failure(&self, role_or_alias: &str, model_id: &str, error_msg: &str) -> Option<ModelCandidate> {
        let mut map = self.chains.write().unwrap();
        if let Some(chain) = map.get_mut(role_or_alias) {
            chain.mark_failure(model_id, error_msg).cloned()
        } else if let Some(chain) = map.get_mut("default") {
            chain.mark_failure(model_id, error_msg).cloned()
        } else {
            None
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_fallback_chain_automatic_downgrade() {
        let registry = ModelRegistry::new();

        // 初始應解析為最高優先順序 550b
        let active = registry.resolve_model("Honey2").expect("should resolve Honey2 model");
        assert_eq!(active.model_id, "nvidia/nemotron-3-ultra-550b-a55b:free");

        // 模擬 404 報錯
        let next = registry
            .report_failure("Honey2", "nvidia/nemotron-3-ultra-550b-a55b:free", "HTTP 404: Model Not Found")
            .expect("should downgrade to next candidate");

        // 應自動降級至優先順序 2 的 lightning
        assert_eq!(next.model_id, "nvidia/nemotron-3.5-lightning:free");
        assert_eq!(next.priority, 2);

        // 再次解析應保持為 lightning
        let active_after = registry.resolve_model("Honey2").expect("should resolve active");
        assert_eq!(active_after.model_id, "nvidia/nemotron-3.5-lightning:free");
    }

    #[test]
    fn test_exhausted_fallback_chain() {
        let registry = ModelRegistry::new();
        // 快速把 default 的候選全數觸發 404
        registry.report_failure("default", "models/gemini-3.1-flash-lite", "HTTP 404");
        let last = registry.report_failure("default", "nvidia/nemotron-3.5-lightning:free", "HTTP 404");
        assert!(last.is_none());
        assert!(registry.resolve_model("default").is_none());
    }

    #[test]
    fn test_investment_agents_fallback_chains() {
        let registry = ModelRegistry::new();

        let nectar = registry.resolve_model("Nectar").expect("Nectar primary model");
        assert_eq!(nectar.model_id, "inclusionai/ling-3.2-flash:free");
        let nectar_fb = registry
            .report_failure("Nectar", "inclusionai/ling-3.2-flash:free", "HTTP 404")
            .expect("Nectar NIM fallback");
        assert_eq!(nectar_fb.model_id, "moonshotai/kimi-k3.1-pro");

        let comb = registry.resolve_model("Comb").expect("Comb primary model");
        assert_eq!(comb.model_id, "baidu/ernie-5.5-flash-preview:free");
        let comb_fb = registry
            .report_failure("Comb", "baidu/ernie-5.5-flash-preview:free", "HTTP 404")
            .expect("Comb NIM fallback");
        assert_eq!(comb_fb.model_id, "z-ai/glm-5.3-flash");

        let royal = registry.resolve_model("Royal").expect("Royal primary model");
        assert_eq!(royal.model_id, "google/gemma-4-31b-it:free");
        let royal_fb = registry
            .report_failure("Royal", "google/gemma-4-31b-it:free", "HTTP 404")
            .expect("Royal NIM fallback");
        assert_eq!(royal_fb.model_id, "google/gemma-4-31b-it");

        let wax = registry.resolve_model("Wax").expect("Wax primary model");
        assert_eq!(wax.model_id, "nvidia/nemotron-3.5-super-vl:free");
        let wax_fb = registry
            .report_failure("Wax", "nvidia/nemotron-3.5-super-vl:free", "HTTP 404")
            .expect("Wax NIM fallback");
        assert_eq!(wax_fb.model_id, "nvidia/nemotron-3.5-super-vl-120b-a12b");
    }
}
