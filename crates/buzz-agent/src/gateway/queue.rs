//! 請求佇列與速率限制模組 (Token Bucket Request Queue)
//! 針對每分鐘請求數 (RPM) 與最大並發連線實作非阻塞平滑排隊

use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Arc;
use std::time::{Duration, Instant};
use tokio::sync::{Mutex, Semaphore};

#[derive(Debug, Clone)]
pub struct QueueConfig {
    /// 每分鐘最大允許請求數 (Requests Per Minute)
    pub max_rpm: u32,
    /// 最大同時在飛請求數 (Max In-flight Concurrency)
    pub max_concurrency: usize,
    /// 佇列等待逾時時間
    pub queue_timeout: Duration,
}

impl Default for QueueConfig {
    fn default() -> Self {
        Self {
            max_rpm: 30, // 預設適配 OpenRouter 免費模型 20~30 RPM 門檻
            max_concurrency: 2,
            queue_timeout: Duration::from_secs(30),
        }
    }
}

pub struct TokenBucketQueue {
    config: QueueConfig,
    concurrency_semaphore: Arc<Semaphore>,
    token_state: Arc<Mutex<TokenState>>,
    in_flight_count: Arc<AtomicUsize>,
}

struct TokenState {
    available_tokens: f64,
    last_refill: Instant,
}

impl TokenBucketQueue {
    pub fn new(config: QueueConfig) -> Self {
        let max_tokens = config.max_rpm as f64;
        let concurrency = config.max_concurrency.max(1);

        Self {
            config,
            concurrency_semaphore: Arc::new(Semaphore::new(concurrency)),
            token_state: Arc::new(Mutex::new(TokenState {
                available_tokens: max_tokens,
                last_refill: Instant::now(),
            })),
            in_flight_count: Arc::new(AtomicUsize::new(0)),
        }
    }

    /// 取得發送許可證 (非同步等待直至有 Token 與 Concurrency Slot)
    pub async fn acquire(&self) -> Result<QueuePermit, String> {
        let timeout = self.config.queue_timeout;
        let start = Instant::now();

        // 1. 等待並發槽位 (Concurrency Permit)
        let sem_permit = tokio::time::timeout(timeout, self.concurrency_semaphore.clone().acquire_owned())
            .await
            .map_err(|_| "佇列等待逾時：並發連線數已滿".to_string())?
            .map_err(|e| format!("信號量關閉: {e}"))?;

        // 2. 補充並扣減 Token Bucket
        loop {
            if start.elapsed() >= timeout {
                return Err("佇列等待逾時：RPM 速率限制等待過久".to_string());
            }

            let mut state = self.token_state.lock().await;
            let now = Instant::now();
            let elapsed_secs = now.duration_since(state.last_refill).as_secs_f64();
            let refill_rate = (self.config.max_rpm as f64) / 60.0;

            // 補充 Token，最多不超過上限
            state.available_tokens = (state.available_tokens + elapsed_secs * refill_rate)
                .min(self.config.max_rpm as f64);
            state.last_refill = now;

            if state.available_tokens >= 1.0 {
                state.available_tokens -= 1.0;
                break;
            }

            // Token 不足，計算需等待時間
            let needed = 1.0 - state.available_tokens;
            let wait_secs = (needed / refill_rate).max(0.05).min(1.0);
            drop(state);

            tokio::time::sleep(Duration::from_secs_f64(wait_secs)).await;
        }

        self.in_flight_count.fetch_add(1, Ordering::SeqCst);

        Ok(QueuePermit {
            _permit: sem_permit,
            in_flight: self.in_flight_count.clone(),
        })
    }

    pub fn current_in_flight(&self) -> usize {
        self.in_flight_count.load(Ordering::SeqCst)
    }
}

pub struct QueuePermit {
    _permit: tokio::sync::OwnedSemaphorePermit,
    in_flight: Arc<AtomicUsize>,
}

impl Drop for QueuePermit {
    fn drop(&mut self) {
        self.in_flight.fetch_sub(1, Ordering::SeqCst);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn test_queue_concurrency_limit() {
        let config = QueueConfig {
            max_rpm: 600,
            max_concurrency: 2,
            queue_timeout: Duration::from_millis(500),
        };
        let queue = TokenBucketQueue::new(config);

        let p1 = queue.acquire().await.expect("p1 acquire");
        let p2 = queue.acquire().await.expect("p2 acquire");
        assert_eq!(queue.current_in_flight(), 2);

        // 第 3 個請求應超時或等待
        let p3_res = queue.acquire().await;
        assert!(p3_res.is_err(), "第三個請求應受到並發限制超時");

        drop(p1);
        assert_eq!(queue.current_in_flight(), 1);

        let p4 = queue.acquire().await.expect("釋放後可重新 acquire");
        assert_eq!(queue.current_in_flight(), 2);
        drop(p2);
        drop(p4);
    }
}
