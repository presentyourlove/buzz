//! 指數退避重試演算法模組 (Exponential Backoff Engine)
//! 針對 429 Too Many Requests 與 5xx 伺服器錯誤實作動態抖動與延遲退避

use std::time::Duration;

#[derive(Debug, Clone)]
pub struct BackoffConfig {
    pub base_ms: u64,
    pub max_ms: u64,
    pub max_retries: u32,
    pub enable_jitter: bool,
}

impl Default for BackoffConfig {
    fn default() -> Self {
        Self {
            base_ms: 500,
            max_ms: 10000,
            max_retries: 4,
            enable_jitter: true,
        }
    }
}

#[derive(Debug, Clone)]
pub struct ExponentialBackoff {
    config: BackoffConfig,
}

impl ExponentialBackoff {
    pub fn new(config: BackoffConfig) -> Self {
        Self { config }
    }

    /// 依據重試次數計算延遲時間
    /// 公式: delay = min(max_ms, base_ms * 2^attempt) + jitter
    pub fn calculate_delay(&self, attempt: u32) -> Duration {
        if attempt == 0 {
            return Duration::from_millis(0);
        }

        let shift = attempt.saturating_sub(1).min(10);
        let exp_factor = 1u64.checked_shl(shift).unwrap_or(1024);
        let raw_delay = self.config.base_ms.saturating_mul(exp_factor);
        let capped_delay = raw_delay.min(self.config.max_ms);

        let final_delay_ms = if self.config.enable_jitter {
            // 偽隨機抖動 (Jitter): [0.8 * delay, 1.2 * delay]
            let jitter_range = (capped_delay / 5).max(1);
            let pseudo_jitter = (attempt as u64 * 37) % (jitter_range * 2);
            capped_delay.saturating_sub(jitter_range).saturating_add(pseudo_jitter)
        } else {
            capped_delay
        };

        Duration::from_millis(final_delay_ms)
    }

    /// 判斷 HTTP 狀態碼是否屬於可重試之暫態異常 (Transient Errors)
    pub fn is_retryable_status(status_code: u16) -> bool {
        matches!(
            status_code,
            429 // Too Many Requests (Rate limit hit)
            | 500 // Internal Server Error
            | 502 // Bad Gateway
            | 503 // Service Unavailable
            | 504 // Gateway Timeout
        )
    }

    pub fn max_retries(&self) -> u32 {
        self.config.max_retries
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_backoff_progression() {
        let config = BackoffConfig {
            base_ms: 100,
            max_ms: 2000,
            max_retries: 4,
            enable_jitter: false,
        };
        let backoff = ExponentialBackoff::new(config);

        assert_eq!(backoff.calculate_delay(0), Duration::from_millis(0));
        assert_eq!(backoff.calculate_delay(1), Duration::from_millis(100)); // 100 * 2^0
        assert_eq!(backoff.calculate_delay(2), Duration::from_millis(200)); // 100 * 2^1
        assert_eq!(backoff.calculate_delay(3), Duration::from_millis(400)); // 100 * 2^2
        assert_eq!(backoff.calculate_delay(4), Duration::from_millis(800)); // 100 * 2^3
        assert_eq!(backoff.calculate_delay(10), Duration::from_millis(2000)); // capped
    }

    #[test]
    fn test_retryable_statuses() {
        assert!(ExponentialBackoff::is_retryable_status(429));
        assert!(ExponentialBackoff::is_retryable_status(502));
        assert!(ExponentialBackoff::is_retryable_status(503));
        assert!(!ExponentialBackoff::is_retryable_status(400));
        assert!(!ExponentialBackoff::is_retryable_status(401));
        assert!(!ExponentialBackoff::is_retryable_status(404));
    }
}
