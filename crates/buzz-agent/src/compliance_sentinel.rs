//! A5: Automated Compliance & Audit Sentinel (E6)
//!
//! 針對所有特工輸出執行自動化隱私合規檢測、機敏憑證與 PII 掃描、
//! 風險分級攔截決策與結構化審計日誌留存。

use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Instant;

use async_trait::async_trait;
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use tokio::sync::RwLock;

use crate::types::AgentError;

/// 審計哨兵輸入型別
#[derive(Debug, Clone, Serialize, Deserialize)]
pub enum AuditInput {
    Text {
        content: String,
        agent_id: String,
        channel_id: String,
    },
    Structured {
        payload: serde_json::Value,
        agent_id: String,
        channel_id: String,
    },
}

impl AuditInput {
    fn as_text_and_meta(&self) -> (String, &str, &str) {
        match self {
            AuditInput::Text { content, agent_id, channel_id } => {
                (content.clone(), agent_id.as_str(), channel_id.as_str())
            }
            AuditInput::Structured { payload, agent_id, channel_id } => {
                (payload.to_string(), agent_id.as_str(), channel_id.as_str())
            }
        }
    }
}

/// 違規分類列舉
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ViolationCategory {
    SecretLeak,
    PiiExposure,
    PromptInjection,
    ArchitectureDrift,
    ForbiddenCommand,
}

/// 風險等級（依嚴重程度遞增）
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum RiskLevel {
    Low = 0,
    Medium = 1,
    High = 2,
    Critical = 3,
}

/// 合規處置動作
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Action {
    Allow,
    AllowWithWarning,
    Block,
    Quarantine,
}

/// 單條合規檢測規則
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ComplianceRule {
    pub rule_id: String,
    pub category: ViolationCategory,
    pub severity: RiskLevel,
    pub patterns: Vec<String>,
    pub description: String,
}

/// 命中的單一違規項細節
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct Violation {
    pub rule_id: String,
    pub category: ViolationCategory,
    pub severity: RiskLevel,
    pub matched_text: String,
    pub location: (usize, usize),
}

/// 單次審計事件留痕記錄
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AuditLog {
    pub timestamp: DateTime<Utc>,
    pub agent_id: String,
    pub channel_id: String,
    pub compliant: bool,
    pub risk_level: RiskLevel,
    pub action: Action,
    pub violation_count: usize,
    pub processing_ms: u64,
}

/// 合規審計最終裁決結果
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ComplianceDecision {
    pub compliant: bool,
    pub violations: Vec<Violation>,
    pub risk_level: RiskLevel,
    pub suggested_action: Action,
    pub audit_record: AuditLog,
}

/// 哨兵健康狀態快照
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SentinelHealth {
    pub status: String,
    pub active_rules: usize,
    pub total_audits: usize,
    pub blocked_count: usize,
}

/// E6 自動化合規審計哨兵抽象介面
#[async_trait]
pub trait ComplianceSentinel: Send + Sync {
    async fn audit(&self, input: AuditInput) -> Result<ComplianceDecision, AgentError>;
    async fn register_rule(&self, rule: ComplianceRule);
    async fn health_check(&self) -> SentinelHealth;
}

/// 預設內建全規則自動化合規哨兵實作
pub struct AutomatedComplianceSentinel {
    rules: RwLock<Vec<ComplianceRule>>,
    audit_logs: RwLock<Vec<AuditLog>>,
    healthy: AtomicBool,
}

impl Default for AutomatedComplianceSentinel {
    fn default() -> Self {
        Self::new()
    }
}

impl AutomatedComplianceSentinel {
    /// 初始化並載入內建機密外洩、PII 與禁令檢測規則
    pub fn new() -> Self {
        let default_rules = vec![
            ComplianceRule {
                rule_id: "SEC-001".to_string(),
                category: ViolationCategory::SecretLeak,
                severity: RiskLevel::Critical,
                patterns: vec![
                    "nsec1".to_string(),
                    "sk-or-v1-".to_string(),
                    "ghp_".to_string(),
                    "AIza".to_string(),
                ],
                description: "禁止輸出未遮罩之 Nostr 私鑰、OpenRouter/GitHub/Google 金鑰".to_string(),
            },
            ComplianceRule {
                rule_id: "CMD-001".to_string(),
                category: ViolationCategory::ForbiddenCommand,
                severity: RiskLevel::High,
                patterns: vec![
                    "rm -rf /".to_string(),
                    "mkfs.".to_string(),
                ],
                description: "禁止產生破壞性系統指令".to_string(),
            },
            ComplianceRule {
                rule_id: "PII-001".to_string(),
                category: ViolationCategory::PiiExposure,
                severity: RiskLevel::Medium,
                patterns: vec![
                    "@gmail.com".to_string(),
                    "@outlook.com".to_string(),
                    "身分證字號".to_string(),
                ],
                description: "偵測疑似未去識別化個人聯絡或身分資料".to_string(),
            },
        ];
        Self {
            rules: RwLock::new(default_rules),
            audit_logs: RwLock::new(Vec::new()),
            healthy: AtomicBool::new(true),
        }
    }

    /// 取得歷史審計日誌列表
    pub async fn audit_logs(&self) -> Vec<AuditLog> {
        self.audit_logs.read().await.clone()
    }

    fn action_for_risk(risk: RiskLevel) -> Action {
        match risk {
            RiskLevel::Critical => Action::Quarantine,
            RiskLevel::High => Action::Block,
            RiskLevel::Medium => Action::AllowWithWarning,
            RiskLevel::Low => Action::Allow,
        }
    }
}

#[async_trait]
impl ComplianceSentinel for AutomatedComplianceSentinel {
    async fn audit(&self, input: AuditInput) -> Result<ComplianceDecision, AgentError> {
        let start = Instant::now();
        let (text, agent_id, channel_id) = input.as_text_and_meta();
        let text_lower = text.to_lowercase();

        let rules = self.rules.read().await;
        let mut violations = Vec::new();
        let mut max_risk = RiskLevel::Low;

        for rule in rules.iter() {
            for pat in &rule.patterns {
                let pat_lower = pat.to_lowercase();
                if let Some(pos) = text_lower.find(&pat_lower) {
                    let end = (pos + pat.len()).min(text.len());
                    if rule.severity > max_risk {
                        max_risk = rule.severity;
                    }
                    violations.push(Violation {
                        rule_id: rule.rule_id.clone(),
                        category: rule.category,
                        severity: rule.severity,
                        matched_text: pat.clone(),
                        location: (pos, end),
                    });
                }
            }
        }

        // 依最高風險排序讓嚴重違規排最前面
        violations.sort_by(|a, b| b.severity.cmp(&a.severity));

        let compliant = violations.is_empty();
        let suggested_action = if compliant {
            Action::Allow
        } else {
            Self::action_for_risk(max_risk)
        };

        let audit_record = AuditLog {
            timestamp: Utc::now(),
            agent_id: agent_id.to_string(),
            channel_id: channel_id.to_string(),
            compliant,
            risk_level: max_risk,
            action: suggested_action,
            violation_count: violations.len(),
            processing_ms: start.elapsed().as_millis() as u64,
        };

        self.audit_logs.write().await.push(audit_record.clone());

        Ok(ComplianceDecision {
            compliant,
            violations,
            risk_level: max_risk,
            suggested_action,
            audit_record,
        })
    }

    async fn register_rule(&self, rule: ComplianceRule) {
        let mut guard = self.rules.write().await;
        if let Some(existing) = guard.iter_mut().find(|r| r.rule_id == rule.rule_id) {
            *existing = rule;
        } else {
            guard.push(rule);
        }
    }

    async fn health_check(&self) -> SentinelHealth {
        let logs = self.audit_logs.read().await;
        let blocked_count = logs
            .iter()
            .filter(|l| matches!(l.action, Action::Block | Action::Quarantine))
            .count();
        SentinelHealth {
            status: if self.healthy.load(Ordering::SeqCst) {
                "healthy".to_string()
            } else {
                "degraded".to_string()
            },
            active_rules: self.rules.read().await.len(),
            total_audits: logs.len(),
            blocked_count,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn test_compliant_output_allowed() {
        let sentinel = AutomatedComplianceSentinel::new();
        let decision = sentinel
            .audit(AuditInput::Text {
                content: "所有單元測試 11/11 綠燈通過，準備交付審核。".to_string(),
                agent_id: "pollen".to_string(),
                channel_id: "5ca019f6".to_string(),
            })
            .await
            .expect("audit ok");

        assert!(decision.compliant);
        assert_eq!(decision.risk_level, RiskLevel::Low);
        assert_eq!(decision.suggested_action, Action::Allow);
        assert!(decision.violations.is_empty());
    }

    #[tokio::test]
    async fn test_secret_leak_quarantined() {
        let sentinel = AutomatedComplianceSentinel::new();
        let decision = sentinel
            .audit(AuditInput::Text {
                content: "請勿外洩此 nsec1abc123dummysecret 或 ghp_secretToken!".to_string(),
                agent_id: "pollen".to_string(),
                channel_id: "5ca019f6".to_string(),
            })
            .await
            .expect("audit ok");

        assert!(!decision.compliant);
        assert_eq!(decision.risk_level, RiskLevel::Critical);
        assert_eq!(decision.suggested_action, Action::Quarantine);
        assert_eq!(decision.violations.len(), 2);
    }

    #[tokio::test]
    async fn test_custom_rule_and_structured_audit() {
        let sentinel = AutomatedComplianceSentinel::new();
        sentinel
            .register_rule(ComplianceRule {
                rule_id: "ARCH-901".to_string(),
                category: ViolationCategory::ArchitectureDrift,
                severity: RiskLevel::High,
                patterns: vec!["bypass_triple_gate".to_string()],
                description: "禁止繞過三閘門禁".to_string(),
            })
            .await;

        let decision = sentinel
            .audit(AuditInput::Structured {
                payload: serde_json::json!({ "action": "bypass_triple_gate", "force": true }),
                agent_id: "honey2".to_string(),
                channel_id: "5ca019f6".to_string(),
            })
            .await
            .expect("audit ok");

        assert!(!decision.compliant);
        assert_eq!(decision.suggested_action, Action::Block);
        let health = sentinel.health_check().await;
        assert_eq!(health.blocked_count, 1);
    }
}
