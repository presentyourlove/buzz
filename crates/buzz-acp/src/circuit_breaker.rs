use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};
use tracing::{info, warn, error};

/// 錯誤分類定義
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ErrorClassification {
    /// 1. 暫態網路錯誤（網路逾時、連線重置）➔ 應重試
    TransientNetwork(String),
    /// 2. 上游過載（HTTP 503 / 429 速率限制）➔ 帶 Jitter 退避重試
    Overloaded(String),
    /// 3. 模型層異常（HTTP 404 模型下架、格式解析失敗）➔ 標記降級
    ModelError(String),
    /// 4. 工具執行一般失敗（工具回傳非零、路徑錯誤）➔ 計數累計
    ToolExecutionFailure(String),
    /// 5. 致命系統錯誤（記憶體耗盡、權限不足、安全違規）➔ 立即熔斷
    FatalSystemError(String),
}

impl ErrorClassification {
    /// 是否為致命不可重試錯誤
    pub fn is_fatal(&self) -> bool {
        matches!(self, Self::FatalSystemError(_))
    }

    /// 是否建議立即執行指數退避重試
    pub fn should_retry(&self) -> bool {
        matches!(self, Self::TransientNetwork(_) | Self::Overloaded(_))
    }
}

/// 熔斷器狀態機
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CircuitState {
    /// 正常運作
    Closed,
    /// 熔斷阻斷中
    Open,
    /// 探測恢復中
    HalfOpen,
}

/// 熔斷器參數配置
#[derive(Debug, Clone)]
pub struct CircuitBreakerConfig {
    /// 連續失敗熔斷閾值（預設 5 次，可依特工或場景客製）
    pub max_consecutive_failures: u32,
    /// 熔斷阻斷時長（毫秒）
    pub reset_timeout: Duration,
    /// 指數退避基底時長（毫秒）
    pub base_backoff: Duration,
    /// 指數退避最大上限（毫秒）
    pub max_backoff: Duration,
}

impl Default for CircuitBreakerConfig {
    fn default() -> Self {
        Self {
            max_consecutive_failures: 5,
            reset_timeout: Duration::from_millis(30_000),
            base_backoff: Duration::from_millis(500),
            max_backoff: Duration::from_millis(5_000),
        }
    }
}

#[derive(Debug)]
struct InnerState {
    state: CircuitState,
    consecutive_failures: u32,
    last_failure_time: Option<Instant>,
    consecutive_successes: u32,
}

/// A3: 進程級分類熔斷器與可配置退避守護
#[derive(Debug, Clone)]
pub struct ProcessCircuitBreaker {
    config: CircuitBreakerConfig,
    state: Arc<Mutex<InnerState>>,
}

impl ProcessCircuitBreaker {
    pub fn new(config: CircuitBreakerConfig) -> Self {
        Self {
            config,
            state: Arc::new(Mutex::new(InnerState {
                state: CircuitState::Closed,
                consecutive_failures: 0,
                last_failure_time: None,
                consecutive_successes: 0,
            })),
        }
    }

    /// 檢查當前是否允許發起操作
    pub fn allow_request(&self) -> bool {
        let mut inner = self.state.lock().unwrap();
        match inner.state {
            CircuitState::Closed => true,
            CircuitState::Open => {
                if let Some(last_failure) = inner.last_failure_time {
                    if last_failure.elapsed() >= self.config.reset_timeout {
                        inner.state = CircuitState::HalfOpen;
                        inner.consecutive_successes = 0;
                        info!("【A3 熔斷器】冷卻超時已屆滿，進入 HalfOpen 探測模式");
                        return true;
                    }
                }
                false
            }
            CircuitState::HalfOpen => true,
        }
    }

    /// 計算給定重試次數之指數退避時長 (帶抖動 Jitter)
    pub fn calculate_backoff(&self, attempt: u32) -> Duration {
        let exp = 2u32.saturating_pow(attempt.min(6));
        let raw_millis = self.config.base_backoff.as_millis() as u64 * (exp as u64);
        let capped = Duration::from_millis(raw_millis).min(self.config.max_backoff);
        
        // 抖動防雷擊
        let jitter = Duration::from_millis((attempt as u64 * 37) % 150);
        (capped + jitter).min(self.config.max_backoff)
    }

    /// 記錄操作成功
    pub fn record_success(&self) {
        let mut inner = self.state.lock().unwrap();
        match inner.state {
            CircuitState::HalfOpen => {
                inner.consecutive_successes += 1;
                if inner.consecutive_successes >= 2 {
                    inner.state = CircuitState::Closed;
                    inner.consecutive_failures = 0;
                    inner.last_failure_time = None;
                    info!("【A3 熔斷器】探測成功，熔斷器恢復至 Closed 正常狀態");
                }
            }
            CircuitState::Closed => {
                inner.consecutive_failures = 0;
            }
            CircuitState::Open => {}
        }
    }

    /// 記錄操作失敗並依分類處理
    pub fn record_failure(&self, err: &ErrorClassification) {
        let mut inner = self.state.lock().unwrap();
        inner.last_failure_time = Some(Instant::now());

        // 致命錯誤直接拉閘熔斷
        if err.is_fatal() {
            inner.state = CircuitState::Open;
            inner.consecutive_failures = self.config.max_consecutive_failures;
            error!(error = ?err, "【A3 熔斷器】遭遇致命系統錯誤，立即觸發硬熔斷 (Open)");
            return;
        }

        inner.consecutive_failures += 1;
        warn!(
            error = ?err,
            failures = inner.consecutive_failures,
            max = self.config.max_consecutive_failures,
            "【A3 熔斷器】操作失敗計數累計"
        );

        if inner.consecutive_failures >= self.config.max_consecutive_failures {
            inner.state = CircuitState::Open;
            error!(
                failures = inner.consecutive_failures,
                "【A3 熔斷器】連續失敗達閾值，觸發進程熔斷煞車 (Open)！"
            );
        }
    }

    /// 獲取當前狀態
    pub fn current_state(&self) -> CircuitState {
        self.state.lock().unwrap().state
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_error_classification_handling() {
        let cfg = CircuitBreakerConfig {
            max_consecutive_failures: 3,
            reset_timeout: Duration::from_millis(50),
            base_backoff: Duration::from_millis(100),
            max_backoff: Duration::from_millis(1000),
        };
        let breaker = ProcessCircuitBreaker::new(cfg);

        // 1. 暫態錯誤重試與指數退避
        let transient = ErrorClassification::TransientNetwork("connection timed out".to_string());
        assert!(transient.should_retry());
        let backoff = breaker.calculate_backoff(1);
        assert!(backoff >= Duration::from_millis(200));

        // 2. 一般工具失敗累計至 3 次觸發熔斷
        let tool_err = ErrorClassification::ToolExecutionFailure("exit code 1".to_string());
        breaker.record_failure(&tool_err);
        assert_eq!(breaker.current_state(), CircuitState::Closed);
        assert!(breaker.allow_request());

        breaker.record_failure(&tool_err);
        assert_eq!(breaker.current_state(), CircuitState::Closed);

        breaker.record_failure(&tool_err);
        assert_eq!(breaker.current_state(), CircuitState::Open);
        assert!(!breaker.allow_request());

        // 3. 致命錯誤直接拉閘
        let breaker2 = ProcessCircuitBreaker::new(CircuitBreakerConfig::default());
        let fatal_err = ErrorClassification::FatalSystemError("Out of Memory".to_string());
        assert!(fatal_err.is_fatal());
        breaker2.record_failure(&fatal_err);
        assert_eq!(breaker2.current_state(), CircuitState::Open);
        assert!(!breaker2.allow_request());
    }

    #[test]
    fn test_concurrent_failures_no_deadlock_or_leak() {
        use std::thread;

        let cfg = CircuitBreakerConfig {
            max_consecutive_failures: 5,
            ..Default::default()
        };
        let breaker = ProcessCircuitBreaker::new(cfg);
        let mut handles = Vec::new();

        // 模擬 100 次並發失敗呼叫
        for i in 0..100 {
            let b = breaker.clone();
            handles.push(thread::spawn(move || {
                let err = ErrorClassification::Overloaded(format!("HTTP 503 instance {}", i));
                b.record_failure(&err);
                let _ = b.allow_request();
            }));
        }

        for h in handles {
            h.join().unwrap();
        }

        // 100 次並發完畢，狀態確定為 Open，且無任何資源洩漏或死鎖
        assert_eq!(breaker.current_state(), CircuitState::Open);
    }
}
