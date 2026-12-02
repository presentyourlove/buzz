//! `buzz-llm-gateway` 統一模型網關核心模組
//! 整合請求排隊限流 (Token Bucket)、指數退避重試 (Exponential Backoff) 與多級降級備援 (Fallback Chain)

pub mod backoff;
pub mod fallback;
pub mod queue;

pub use backoff::{BackoffConfig, ExponentialBackoff};
pub use fallback::{FallbackEngine, FallbackNode, ModelTier};
pub use queue::{QueueConfig, QueuePermit, TokenBucketQueue};

use std::sync::Arc;
use std::time::Duration;

#[derive(Clone)]
pub struct LlmGateway {
    queue: Arc<TokenBucketQueue>,
    backoff: Arc<ExponentialBackoff>,
    fallback: Arc<FallbackEngine>,
}

impl LlmGateway {
    pub fn new(
        queue_cfg: QueueConfig,
        backoff_cfg: BackoffConfig,
        fallback_engine: FallbackEngine,
    ) -> Self {
        Self {
            queue: Arc::new(TokenBucketQueue::new(queue_cfg)),
            backoff: Arc::new(ExponentialBackoff::new(backoff_cfg)),
            fallback: Arc::new(fallback_engine),
        }
    }

    /// 取得預設企業級韌性網關
    pub fn default_enterprise() -> Self {
        Self::new(
            QueueConfig::default(),
            BackoffConfig::default(),
            FallbackEngine::default_chain(),
        )
    }

    pub fn queue(&self) -> &TokenBucketQueue {
        &self.queue
    }

    pub fn backoff(&self) -> &ExponentialBackoff {
        &self.backoff
    }

    pub fn fallback(&self) -> &FallbackEngine {
        &self.fallback
    }

    /// 執行具備佇列與指數退避之彈性請求
    pub async fn execute_with_resilience<F, Fut, T, E>(&self, mut action: F) -> Result<T, String>
    where
        F: FnMut(&FallbackNode) -> Fut,
        Fut: std::future::Future<Output = Result<T, (u16, E)>>,
        E: std::fmt::Display,
    {
        let max_retries = self.backoff.max_retries();
        let mut attempt = 0;

        loop {
            // 1. 取得當前活躍的模型節點 (若持續失敗則自動切換備援)
            let current_node = self
                .fallback
                .select_active_node()
                .cloned()
                .ok_or_else(|| "無可用模型節點".to_string())?;

            // 2. 進入 Token Bucket 佇列排隊
            let _permit = self.queue.acquire().await?;

            // 3. 執行發送
            match action(&current_node).await {
                Ok(val) => {
                    self.fallback.record_success();
                    return Ok(val);
                }
                Err((status_code, err_msg)) => {
                    attempt += 1;
                    self.fallback.record_failure();

                    let is_retryable = ExponentialBackoff::is_retryable_status(status_code);
                    if !is_retryable || attempt > max_retries {
                        return Err(format!(
                            "模型調用失敗 [HTTP {status_code}] (嘗試 {attempt} 次): {err_msg}"
                        ));
                    }

                    let delay = self.backoff.calculate_delay(attempt);
                    tokio::time::sleep(delay).await;
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn test_gateway_resilience_success() {
        let gateway = LlmGateway::default_enterprise();
        let mut calls = 0;

        let result = gateway
            .execute_with_resilience(|node| {
                calls += 1;
                let node_name = node.name.clone();
                let current_calls = calls;
                async move {
                    if current_calls < 2 {
                        Err((429, "Rate limit hit"))
                    } else {
                        Ok(format!("Success from {}", node_name))
                    }
                }
            })
            .await;

        assert!(result.is_ok());
        assert_eq!(calls, 2);
    }
}
