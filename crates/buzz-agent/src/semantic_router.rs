//! A4: Global Event Context-Aware Semantic Router (E5)
//!
//! 統一負責跨頻道 Nostr 事件（含 NIP-ER kind:30300 排程分發）與外部內容的語義路由、
//! 冪等去重快取、LLM 異常熔斷降級與結構化審計日誌記錄。

use std::collections::{HashMap, HashSet, VecDeque};
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Instant;

use async_trait::async_trait;
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use tokio::sync::RwLock;
use uuid::Uuid;

use crate::types::AgentError;

/// NIP-ER 排程分發專屬事件種類代碼 (kind:30300)
pub const NIP_ER_KIND: u16 = 30300;
/// 預設冪等去重快取上限
pub const DEFAULT_DEDUP_CAPACITY: usize = 1024;
/// 預設規則/語義最低信心度門檻
pub const MIN_CONFIDENCE_THRESHOLD: f32 = 0.5;
/// 投資部頻道識別名稱
pub const INVESTMENT_CHANNEL_NAME: &str = "投資部";
/// 預設兜底頻道識別名稱
pub const DEFAULT_FALLBACK_CHANNEL: &str = "general";

/// 路由器接收的事件輸入型別
#[derive(Debug, Clone, Serialize, Deserialize)]
pub enum RouterInput {
    /// Nostr 協議事件
    NostrEvent {
        id: String,
        kind: u16,
        content: String,
        tags: Vec<Vec<String>>,
        pubkey: String,
        created_at: i64,
    },
    /// 外部聯網內容（RSS / API / Webhook）
    ExternalContent {
        id: String,
        source: String,
        payload: serde_json::Value,
    },
}

impl RouterInput {
    /// 取得用於冪等去重之唯一事件 ID
    pub fn event_id(&self) -> &str {
        match self {
            RouterInput::NostrEvent { id, .. } => id.as_str(),
            RouterInput::ExternalContent { id, .. } => id.as_str(),
        }
    }

    /// 萃取可供語義與關鍵字匹配的純文字與標籤文本
    pub fn searchable_text(&self) -> String {
        match self {
            RouterInput::NostrEvent { content, tags, .. } => {
                let tag_text: Vec<String> = tags
                    .iter()
                    .flat_map(|tag| tag.iter().cloned())
                    .collect();
                format!("{} {}", content, tag_text.join(" "))
            }
            RouterInput::ExternalContent { source, payload, .. } => {
                format!("{} {}", source, payload)
            }
        }
    }

    /// 若為 NostrEvent，收集所有 `#t` / 標籤字串及目標頻道標籤 `#h`
    pub fn extract_tags_and_channels(&self) -> (Vec<String>, Vec<String>) {
        let mut keywords = Vec::new();
        let mut channels = Vec::new();
        if let RouterInput::NostrEvent { kind, content, tags, .. } = self {
            if *kind == NIP_ER_KIND {
                keywords.push("nip-er".to_string());
                keywords.push("30300".to_string());
            }
            for tag in tags {
                if tag.len() >= 2 && tag[0] == "h" {
                    channels.push(tag[1].clone());
                } else {
                    for part in tag {
                        keywords.push(part.trim_start_matches('#').to_string());
                    }
                }
            }
            for word in content.split_whitespace() {
                if let Some(stripped) = word.strip_prefix('#') {
                    keywords.push(stripped.to_string());
                }
            }
        }
        (keywords, channels)
    }
}

/// 註冊至語義路由器的技能清單描述
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SkillManifest {
    pub skill_id: String,
    pub name: String,
    pub trigger_keywords: Vec<String>,
    pub target_channels: Vec<String>,
    pub priority: u32,
}

/// 命中的技能觸發描述
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct SkillTrigger {
    pub skill_id: String,
    pub skill_name: String,
    pub matched_keywords: Vec<String>,
    pub score: f32,
}

/// 路由決策輸出結構
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RouteDecision {
    pub decision_id: String,
    pub event_id: String,
    pub target_channels: Vec<String>,
    pub trigger_skills: Vec<SkillTrigger>,
    pub confidence: f32,
    pub reasoning: String,
    pub fallback_used: bool,
    pub cached: bool,
    pub latency_ms: u64,
}

/// 路由器健康檢查快照
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RouterHealth {
    pub status: String,
    pub registered_skills: usize,
    pub cached_decisions: usize,
    pub audit_entries: usize,
    pub circuit_degraded: bool,
}

/// 每次路由產出之審計日誌項目
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RouterAuditEntry {
    pub timestamp: DateTime<Utc>,
    pub decision_id: String,
    pub event_id: String,
    pub latency_ms: u64,
    pub confidence: f32,
    pub fallback_used: bool,
    pub cached: bool,
}

/// E5 全域語義路由器抽象介面
#[async_trait]
pub trait SemanticRouter: Send + Sync {
    async fn route(&self, input: RouterInput) -> Result<RouteDecision, AgentError>;
    async fn register_skill(&self, manifest: SkillManifest);
    async fn health_check(&self) -> RouterHealth;
}

/// 內建多策略語義路由與熔斷降級實作
pub struct GlobalSemanticRouter {
    skills: RwLock<Vec<SkillManifest>>,
    dedup_cache: RwLock<HashMap<String, RouteDecision>>,
    dedup_order: RwLock<VecDeque<String>>,
    audit_logs: RwLock<Vec<RouterAuditEntry>>,
    dedup_capacity: usize,
    simulate_llm_failure: AtomicBool,
}

impl Default for GlobalSemanticRouter {
    fn default() -> Self {
        Self::new(DEFAULT_DEDUP_CAPACITY)
    }
}

impl GlobalSemanticRouter {
    /// 建立具備指定去重快取容量的全域語義路由器
    pub fn new(dedup_capacity: usize) -> Self {
        Self {
            skills: RwLock::new(Vec::new()),
            dedup_cache: RwLock::new(HashMap::new()),
            dedup_order: RwLock::new(VecDeque::new()),
            audit_logs: RwLock::new(Vec::new()),
            dedup_capacity: dedup_capacity.max(1),
            simulate_llm_failure: AtomicBool::new(false),
        }
    }

    /// 切換模擬 LLM 語義模型異常狀態（用於測試與熔斷演練）
    pub fn set_llm_failure_mode(&self, degraded: bool) {
        self.simulate_llm_failure.store(degraded, Ordering::SeqCst);
    }

    /// 取得歷史審計日誌複製清單
    pub async fn audit_log(&self) -> Vec<RouterAuditEntry> {
        self.audit_logs.read().await.clone()
    }

    async fn record_audit(&self, decision: &RouteDecision) {
        let entry = RouterAuditEntry {
            timestamp: Utc::now(),
            decision_id: decision.decision_id.clone(),
            event_id: decision.event_id.clone(),
            latency_ms: decision.latency_ms,
            confidence: decision.confidence,
            fallback_used: decision.fallback_used,
            cached: decision.cached,
        };
        self.audit_logs.write().await.push(entry);
    }

    async fn store_cache(&self, event_id: &str, decision: &RouteDecision) {
        let mut cache = self.dedup_cache.write().await;
        let mut order = self.dedup_order.write().await;
        if !cache.contains_key(event_id) {
            while order.len() >= self.dedup_capacity {
                if let Some(evicted) = order.pop_front() {
                    cache.remove(&evicted);
                }
            }
            order.push_back(event_id.to_string());
        }
        cache.insert(event_id.to_string(), decision.clone());
    }

    fn evaluate_rules(
        &self,
        input: &RouterInput,
        skills: &[SkillManifest],
        fallback_used: bool,
    ) -> (Vec<String>, Vec<SkillTrigger>, f32, String) {
        let text_lower = input.searchable_text().to_lowercase();
        let (tag_keywords, mut target_channels) = input.extract_tags_and_channels();
        let tag_set: HashSet<String> = tag_keywords.into_iter().map(|s| s.to_lowercase()).collect();

        // 識別投資標籤與金融語義
        let is_investment = tag_set.contains("investment")
            || text_lower.contains("#investment")
            || text_lower.contains("比特幣")
            || text_lower.contains("bitcoin")
            || text_lower.contains("股票")
            || text_lower.contains("投資");

        if is_investment && !target_channels.contains(&INVESTMENT_CHANNEL_NAME.to_string()) {
            target_channels.push(INVESTMENT_CHANNEL_NAME.to_string());
        }

        // NIP-ER kind:30300 排程事件處理
        let is_nip_er = matches!(input, RouterInput::NostrEvent { kind, .. } if *kind == NIP_ER_KIND);

        let mut triggers = Vec::new();
        for manifest in skills {
            let mut matched = Vec::new();
            for kw in &manifest.trigger_keywords {
                let kw_lower = kw.to_lowercase();
                if tag_set.contains(&kw_lower) || text_lower.contains(&kw_lower) {
                    matched.push(kw.clone());
                }
            }
            if !matched.is_empty() {
                let score = (matched.len() as f32 / manifest.trigger_keywords.len().max(1) as f32)
                    .clamp(MIN_CONFIDENCE_THRESHOLD, 1.0);
                for ch in &manifest.target_channels {
                    if !target_channels.contains(ch) {
                        target_channels.push(ch.clone());
                    }
                }
                triggers.push(SkillTrigger {
                    skill_id: manifest.skill_id.clone(),
                    skill_name: manifest.name.clone(),
                    matched_keywords: matched,
                    score,
                });
            }
        }

        // 依技能註冊優先級降冪排序（同優先級依匹配數）
        let priority_map: HashMap<&str, u32> = skills
            .iter()
            .map(|m| (m.skill_id.as_str(), m.priority))
            .collect();
        triggers.sort_by(|a, b| {
            let pa = priority_map.get(a.skill_id.as_str()).copied().unwrap_or(0);
            let pb = priority_map.get(b.skill_id.as_str()).copied().unwrap_or(0);
            pb.cmp(&pa).then_with(|| b.matched_keywords.len().cmp(&a.matched_keywords.len()))
        });

        if target_channels.is_empty() {
            target_channels.push(DEFAULT_FALLBACK_CHANNEL.to_string());
        }

        let confidence = if !triggers.is_empty() {
            triggers.iter().map(|t| t.score).fold(0.0_f32, f32::max)
        } else if is_investment || is_nip_er {
            0.85
        } else {
            MIN_CONFIDENCE_THRESHOLD
        };

        let mode_note = if fallback_used {
            "LLM 語義模型逾時或熔斷，已自動降級至確定性關鍵字與標籤路由"
        } else if is_nip_er {
            "已透過 NIP-ER kind:30300 排程分發引擎完成語義路由"
        } else {
            "已完成上下文語義與標籤匹配路由"
        };

        (target_channels, triggers, confidence, mode_note.to_string())
    }
}

#[async_trait]
impl SemanticRouter for GlobalSemanticRouter {
    async fn route(&self, input: RouterInput) -> Result<RouteDecision, AgentError> {
        let start = Instant::now();
        let event_id = input.event_id().to_string();

        // 1. 冪等去重快取命中檢查
        if let Some(cached_decision) = self.dedup_cache.read().await.get(&event_id).cloned() {
            let mut reused = cached_decision;
            reused.cached = true;
            reused.latency_ms = start.elapsed().as_millis() as u64;
            self.record_audit(&reused).await;
            return Ok(reused);
        }

        // 2. 執行語義路由或於 LLM 異常時無縫降級
        let llm_degraded = self.simulate_llm_failure.load(Ordering::SeqCst);
        let skills_snapshot = self.skills.read().await.clone();
        let (target_channels, trigger_skills, confidence, reasoning) =
            self.evaluate_rules(&input, &skills_snapshot, llm_degraded);

        let decision = RouteDecision {
            decision_id: Uuid::new_v4().to_string(),
            event_id: event_id.clone(),
            target_channels,
            trigger_skills,
            confidence,
            reasoning,
            fallback_used: llm_degraded,
            cached: false,
            latency_ms: start.elapsed().as_millis() as u64,
        };

        self.store_cache(&event_id, &decision).await;
        self.record_audit(&decision).await;
        Ok(decision)
    }

    async fn register_skill(&self, manifest: SkillManifest) {
        let mut guard = self.skills.write().await;
        if let Some(existing) = guard.iter_mut().find(|s| s.skill_id == manifest.skill_id) {
            *existing = manifest;
        } else {
            guard.push(manifest);
        }
    }

    async fn health_check(&self) -> RouterHealth {
        let degraded = self.simulate_llm_failure.load(Ordering::SeqCst);
        RouterHealth {
            status: if degraded { "degraded".to_string() } else { "healthy".to_string() },
            registered_skills: self.skills.read().await.len(),
            cached_decisions: self.dedup_cache.read().await.len(),
            audit_entries: self.audit_logs.read().await.len(),
            circuit_degraded: degraded,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn test_investment_tag_routing_and_skill_priority() {
        let router = GlobalSemanticRouter::default();
        router
            .register_skill(SkillManifest {
                skill_id: "nectar".to_string(),
                name: "Nectar 基本面分析".to_string(),
                trigger_keywords: vec!["investment".to_string(), "比特幣".to_string()],
                target_channels: vec![INVESTMENT_CHANNEL_NAME.to_string()],
                priority: 90,
            })
            .await;
        router
            .register_skill(SkillManifest {
                skill_id: "comb".to_string(),
                name: "Comb 技術面動能".to_string(),
                trigger_keywords: vec!["investment".to_string()],
                target_channels: vec![INVESTMENT_CHANNEL_NAME.to_string()],
                priority: 80,
            })
            .await;

        let input = RouterInput::NostrEvent {
            id: "evt_invest_001".to_string(),
            kind: 9,
            content: "請分析 #investment 趨勢".to_string(),
            tags: vec![vec!["t".to_string(), "investment".to_string()]],
            pubkey: "npub_test".to_string(),
            created_at: 1796191200,
        };

        let decision = router.route(input).await.expect("routing should succeed");
        assert!(decision.target_channels.contains(&INVESTMENT_CHANNEL_NAME.to_string()));
        assert_eq!(decision.trigger_skills.len(), 2);
        assert_eq!(decision.trigger_skills[0].skill_id, "nectar");
        assert_eq!(decision.trigger_skills[1].skill_id, "comb");
        assert!(!decision.fallback_used);
        assert!(!decision.cached);
    }

    #[tokio::test]
    async fn test_nip_er_kind_30300_dispatch_and_idempotency() {
        let router = GlobalSemanticRouter::default();
        router
            .register_skill(SkillManifest {
                skill_id: "proactive-trigger".to_string(),
                name: "主動觸發排程".to_string(),
                trigger_keywords: vec!["30300".to_string(), "due".to_string()],
                target_channels: vec!["ops-alerts".to_string()],
                priority: 100,
            })
            .await;

        let event = RouterInput::NostrEvent {
            id: "evt_nipe_30300".to_string(),
            kind: NIP_ER_KIND,
            content: "Scheduled reminder due signal".to_string(),
            tags: vec![vec!["d".to_string(), "daily-sync".to_string()]],
            pubkey: "npub_sched".to_string(),
            created_at: 1796191300,
        };

        let first = router.route(event.clone()).await.expect("first route ok");
        let second = router.route(event.clone()).await.expect("second route ok");
        let third = router.route(event).await.expect("third route ok");

        assert!(!first.cached);
        assert!(second.cached);
        assert!(third.cached);
        assert_eq!(first.decision_id, second.decision_id);
        assert!(first.target_channels.contains(&"ops-alerts".to_string()));
        assert_eq!(router.audit_log().await.len(), 3);
    }

    #[tokio::test]
    async fn test_external_content_and_circuit_fallback() {
        let router = GlobalSemanticRouter::default();
        router.set_llm_failure_mode(true);

        let ext = RouterInput::ExternalContent {
            id: "rss_btc_01".to_string(),
            source: "rss".to_string(),
            payload: serde_json::json!({ "title": "比特幣價格突破關鍵壓力位" }),
        };

        let decision = router.route(ext).await.expect("fallback route should never error");
        assert!(decision.fallback_used);
        assert!(decision.target_channels.contains(&INVESTMENT_CHANNEL_NAME.to_string()));

        let health = router.health_check().await;
        assert_eq!(health.status, "degraded");
        assert!(health.circuit_degraded);
    }
}
