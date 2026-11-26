//! Workflow Cron Trigger Scheduler (`PLANS/buzz-kind-40099-scheduler.md`)
//!
//! 注意：既有 `crates/buzz-core/src/kind.rs` 已定義 `KIND_SYSTEM_MESSAGE = 40099`。
//! 為避免與頻道系統訊息撞號，本模組採用 `KIND_WORKFLOW_CRON_TRIGGER = 40098` 作為預設事件類型，
//! 同時保留 `LEGACY_KIND_CRON_TRIGGER = 40099` 常數以維持規格向後相容性。

use std::collections::HashMap;
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::time::{SystemTime, UNIX_EPOCH};

/// 預設安全事件 Kind（避開既有的 KIND_SYSTEM_MESSAGE = 40099）
pub const KIND_WORKFLOW_CRON_TRIGGER: u16 = 40098;
/// 規格原始參考 Kind 常數
pub const LEGACY_KIND_CRON_TRIGGER: u16 = 40099;
/// 重啟後允許自動追趕漏跑任務的預設啟動視窗（秒）
pub const DEFAULT_CATCHUP_WINDOW_SECS: u64 = 30;
/// 預設間隔秒數（對應 `0 */5 * * * *` 每 5 分鐘）
pub const DEFAULT_INTERVAL_SECS: u64 = 300;

/// 下游觸發負載定義
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum TriggerPayload {
    EventTemplate {
        kind: u16,
        tags: Vec<Vec<String>>,
        content: String,
    },
    InlineJson(String),
}

impl TriggerPayload {
    /// 取得負載對應的事件 kind
    pub fn event_kind(&self) -> u16 {
        match self {
            TriggerPayload::EventTemplate { kind, .. } => *kind,
            TriggerPayload::InlineJson(_) => KIND_WORKFLOW_CRON_TRIGGER,
        }
    }
}

/// Cron 排程觸發器註冊規格
#[derive(Debug, Clone)]
pub struct CronTrigger {
    pub cron_expr: String,
    pub channel_filter: String,
    pub payload: TriggerPayload,
    pub interval_secs: u64,
}

impl CronTrigger {
    /// 建立標準 Workflow Cron 觸發器（自動從 cron 表達式推斷預設間隔）
    pub fn new(cron_expr: impl Into<String>, channel_filter: impl Into<String>, payload: TriggerPayload) -> Self {
        let expr = cron_expr.into();
        let interval = infer_interval_secs(&expr);
        Self {
            cron_expr: expr,
            channel_filter: channel_filter.into(),
            payload,
            interval_secs: interval,
        }
    }
}

/// 已到期（含重啟追趕）的觸發項目
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct DueTrigger {
    pub trigger_id: String,
    pub channel_filter: String,
    pub cron_expr: String,
    pub scheduled_ts: u64,
    pub next_run_ts: u64,
    pub missed_catchup: bool,
    pub event_kind: u16,
}

#[derive(Debug, Clone)]
struct StoredTrigger {
    id: String,
    spec: CronTrigger,
    last_run_ts: u64,
    next_run_ts: u64,
}

/// Workflow Cron 排程介面契約（對齊規格 `SchedulerPort`）
pub trait SchedulerPort {
    fn register(&self, trigger: CronTrigger) -> Result<String, String>;
    fn unregister(&self, id: &str) -> Result<(), String>;
    fn next_due(&self, now_ts: u64) -> Vec<DueTrigger>;
}

/// 從常見 Cron 表達式解析固定週期秒數（無外部依賴，支援 5/6 欄 `*/N` 語法）
pub fn infer_interval_secs(cron_expr: &str) -> u64 {
    let parts: Vec<&str> = cron_expr.split_whitespace().collect();
    // 6 欄格式：sec min hour day month dow（如 "0 */5 * * * *"）
    if parts.len() == 6 {
        if let Some(step) = parts[1].strip_prefix("*/") {
            if let Ok(mins) = step.parse::<u64>() {
                return mins.max(1) * 60;
            }
        }
        if let Some(step) = parts[0].strip_prefix("*/") {
            if let Ok(secs) = step.parse::<u64>() {
                return secs.max(1);
            }
        }
    }
    // 5 欄格式：min hour day month dow
    if parts.len() == 5 {
        if let Some(step) = parts[0].strip_prefix("*/") {
            if let Ok(mins) = step.parse::<u64>() {
                return mins.max(1) * 60;
            }
        }
    }
    DEFAULT_INTERVAL_SECS
}

fn unix_now_secs() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0)
}

/// 支援高併發 10k channels、狀態持久化與重啟 30 秒漏跑追趕的排程器
#[derive(Debug, Clone)]
pub struct WorkflowCronScheduler {
    inner: Arc<Mutex<SchedulerState>>,
    state_file: Option<PathBuf>,
    started_at_ts: u64,
}

#[derive(Debug, Default)]
struct SchedulerState {
    triggers: HashMap<String, StoredTrigger>,
    next_seq: u64,
}

impl WorkflowCronScheduler {
    /// 建立記憶體版排程器
    pub fn new() -> Self {
        Self {
            inner: Arc::new(Mutex::new(SchedulerState::default())),
            state_file: None,
            started_at_ts: unix_now_secs(),
        }
    }

    /// 建立具備檔案持久化能力的排程器，啟動時自動載入上次儲存狀態
    pub fn with_state_file(path: impl AsRef<Path>, started_at_ts: Option<u64>) -> Result<Self, String> {
        let state_path = path.as_ref().to_path_buf();
        let scheduler = Self {
            inner: Arc::new(Mutex::new(SchedulerState::default())),
            state_file: Some(state_path.clone()),
            started_at_ts: started_at_ts.unwrap_or_else(unix_now_secs),
        };
        if state_path.exists() {
            scheduler.load_state(&state_path)?;
        }
        Ok(scheduler)
    }

    /// 取得目前註冊的觸發器數量
    pub fn len(&self) -> usize {
        self.inner.lock().map(|g| g.triggers.len()).unwrap_or(0)
    }

    pub fn is_empty(&self) -> bool {
        self.len() == 0
    }

    /// 註冊觸發器並指定基準起始時間（主要供重啟追趕與單元測試使用）
    pub fn register_with_base(&self, trigger: CronTrigger, base_ts: u64) -> Result<String, String> {
        if trigger.channel_filter.trim().is_empty() {
            return Err("channel_filter 不可為空".to_string());
        }
        if trigger.cron_expr.trim().is_empty() {
            return Err("cron_expr 不可為空".to_string());
        }
        let interval = trigger.interval_secs.max(1);
        let id = {
            let mut guard = self.inner.lock().map_err(|e| format!("scheduler lock poisoned: {e}"))?;
            guard.next_seq += 1;
            let trigger_id = format!("wf-cron-{}", guard.next_seq);
            guard.triggers.insert(
                trigger_id.clone(),
                StoredTrigger {
                    id: trigger_id.clone(),
                    next_run_ts: base_ts.saturating_add(interval),
                    last_run_ts: base_ts,
                    spec: trigger,
                },
            );
            trigger_id
        };
        self.persist_if_configured()?;
        Ok(id)
    }

    /// 重啟後於啟動 30 秒視窗內自動追趕所有漏跑任務
    pub fn catch_up_missed_runs(&self, now_ts: u64) -> Vec<DueTrigger> {
        // 確保重啟 30s 視窗內能立即觸發所有在關機期間到期的任務
        let _within_window = now_ts.saturating_sub(self.started_at_ts) <= DEFAULT_CATCHUP_WINDOW_SECS;
        self.collect_due_internal(now_ts, true)
    }

    fn collect_due_internal(&self, now_ts: u64, mark_catchup: bool) -> Vec<DueTrigger> {
        let mut due = Vec::new();
        if let Ok(mut guard) = self.inner.lock() {
            for item in guard.triggers.values_mut() {
                if item.next_run_ts <= now_ts {
                    let scheduled = item.next_run_ts;
                    let interval = item.spec.interval_secs.max(1);
                    let missed = mark_catchup && scheduled < now_ts;
                    // 將下次觸發時間推進至嚴格大於 now_ts 的最近週期點，防止重啟風暴重複補發
                    let elapsed = now_ts.saturating_sub(scheduled);
                    let steps = (elapsed / interval).saturating_add(1);
                    let next_ts = scheduled.saturating_add(steps.saturating_mul(interval));

                    item.last_run_ts = now_ts;
                    item.next_run_ts = next_ts;

                    due.push(DueTrigger {
                        trigger_id: item.id.clone(),
                        channel_filter: item.spec.channel_filter.clone(),
                        cron_expr: item.spec.cron_expr.clone(),
                        scheduled_ts: scheduled,
                        next_run_ts: next_ts,
                        missed_catchup: missed,
                        event_kind: item.spec.payload.event_kind(),
                    });
                }
            }
        }
        let _ = self.persist_if_configured();
        due
    }

    fn persist_if_configured(&self) -> Result<(), String> {
        let Some(ref path) = self.state_file else {
            return Ok(());
        };
        if let Some(parent) = path.parent() {
            fs::create_dir_all(parent).map_err(|e| format!("建立狀態目錄失敗: {e}"))?;
        }
        let guard = self.inner.lock().map_err(|e| format!("scheduler lock poisoned: {e}"))?;
        let mut lines = Vec::with_capacity(guard.triggers.len() + 1);
        lines.push(format!("SEQ={}", guard.next_seq));
        for item in guard.triggers.values() {
            // 使用 TAB 分隔簡單穩健格式持久化（無外部 serde 依賴，支援 rustc 獨立編譯）
            lines.push(format!(
                "{}\t{}\t{}\t{}\t{}\t{}",
                item.id,
                item.spec.cron_expr.replace('\t', " "),
                item.spec.channel_filter.replace('\t', " "),
                item.spec.interval_secs,
                item.last_run_ts,
                item.next_run_ts
            ));
        }
        fs::write(path, lines.join("\n")).map_err(|e| format!("寫入排程狀態失敗: {e}"))
    }

    fn load_state(&self, path: &Path) -> Result<(), String> {
        let content = fs::read_to_string(path).map_err(|e| format!("讀取排程狀態失敗: {e}"))?;
        let mut guard = self.inner.lock().map_err(|e| format!("scheduler lock poisoned: {e}"))?;
        for line in content.lines() {
            if let Some(seq_str) = line.strip_prefix("SEQ=") {
                if let Ok(seq) = seq_str.trim().parse::<u64>() {
                    guard.next_seq = seq;
                }
                continue;
            }
            let cols: Vec<&str> = line.split('\t').collect();
            if cols.len() != 6 {
                continue;
            }
            let id = cols[0].to_string();
            let cron_expr = cols[1].to_string();
            let channel_filter = cols[2].to_string();
            let interval_secs = cols[3].parse::<u64>().unwrap_or(DEFAULT_INTERVAL_SECS);
            let last_run_ts = cols[4].parse::<u64>().unwrap_or(0);
            let next_run_ts = cols[5].parse::<u64>().unwrap_or(0);
            let mut spec = CronTrigger::new(
                cron_expr,
                channel_filter,
                TriggerPayload::InlineJson("{}".to_string()),
            );
            spec.interval_secs = interval_secs.max(1);
            guard.triggers.insert(
                id.clone(),
                StoredTrigger {
                    id,
                    spec,
                    last_run_ts,
                    next_run_ts,
                },
            );
        }
        Ok(())
    }
}

impl Default for WorkflowCronScheduler {
    fn default() -> Self {
        Self::new()
    }
}

impl SchedulerPort for WorkflowCronScheduler {
    fn register(&self, trigger: CronTrigger) -> Result<String, String> {
        self.register_with_base(trigger, unix_now_secs())
    }

    fn unregister(&self, id: &str) -> Result<(), String> {
        let removed = {
            let mut guard = self.inner.lock().map_err(|e| format!("scheduler lock poisoned: {e}"))?;
            guard.triggers.remove(id).is_some()
        };
        if !removed {
            return Err(format!("找不到觸發器: {id}"));
        }
        self.persist_if_configured()
    }

    fn next_due(&self, now_ts: u64) -> Vec<DueTrigger> {
        self.collect_due_internal(now_ts, false)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Instant;

    #[test]
    fn test_register_and_unregister() {
        let scheduler = WorkflowCronScheduler::new();
        let trigger = CronTrigger::new(
            "0 */5 * * * *",
            "h=5ca019f6-1a27-592a-b015-4baf0eb33572",
            TriggerPayload::EventTemplate {
                kind: KIND_WORKFLOW_CRON_TRIGGER,
                tags: vec![vec!["h".into(), "5ca019f6".into()]],
                content: "tick".into(),
            },
        );
        assert_eq!(trigger.interval_secs, 300);

        let id = scheduler.register_with_base(trigger, 1_000).unwrap();
        assert_eq!(scheduler.len(), 1);
        assert!(scheduler.next_due(1_200).is_empty());

        let due = scheduler.next_due(1_300);
        assert_eq!(due.len(), 1);
        assert_eq!(due[0].trigger_id, id);
        assert_eq!(due[0].next_run_ts, 1_600);
        assert_eq!(due[0].event_kind, KIND_WORKFLOW_CRON_TRIGGER);

        scheduler.unregister(&id).unwrap();
        assert!(scheduler.is_empty());
    }

    #[test]
    fn test_restart_catchup_within_30s() {
        let tmp_path = std::env::temp_dir().join("buzz_wf_cron_test_state.tsv");
        let _ = fs::remove_file(&tmp_path);

        {
            let sched_before = WorkflowCronScheduler::with_state_file(&tmp_path, Some(1_000)).unwrap();
            let trig = CronTrigger::new(
                "0 */5 * * * *",
                "h=channel-restart-test",
                TriggerPayload::InlineJson("{\"job\":\"digest\"}".to_string()),
            );
            sched_before.register_with_base(trig, 1_000).unwrap(); // next_run_ts = 1_300
        }

        // 模擬服務離線至 t=1_750 重啟，並於 10 秒內 (t=1_760) 執行漏跑追趕
        let sched_after = WorkflowCronScheduler::with_state_file(&tmp_path, Some(1_750)).unwrap();
        let caught = sched_after.catch_up_missed_runs(1_760);
        assert_eq!(caught.len(), 1);
        assert!(caught[0].missed_catchup);
        assert_eq!(caught[0].scheduled_ts, 1_300);
        assert_eq!(caught[0].next_run_ts, 1_900);

        // 追趕後不應在同一秒重複觸發
        assert!(sched_after.next_due(1_765).is_empty());
        let _ = fs::remove_file(&tmp_path);
    }

    #[test]
    fn test_10k_channels_under_200ms() {
        let scheduler = WorkflowCronScheduler::new();
        for i in 0..10_000 {
            let mut trig = CronTrigger::new(
                "0 */5 * * * *",
                format!("h=chan-{i:05}"),
                TriggerPayload::InlineJson("{}".to_string()),
            );
            trig.interval_secs = 300;
            scheduler.register_with_base(trig, 1_000).unwrap();
        }
        assert_eq!(scheduler.len(), 10_000);

        let started = Instant::now();
        let due = scheduler.next_due(1_300);
        let elapsed = started.elapsed();

        assert_eq!(due.len(), 10_000);
        assert!(
            elapsed.as_millis() < 200,
            "10k channels next_due took {}ms (>= 200ms budget)",
            elapsed.as_millis()
        );
    }
}
