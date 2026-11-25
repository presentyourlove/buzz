# Kind 40099: Workflow Scheduler Cron Trigger

## MVP 規格（≤30 行）

### 資料結構
```rust
struct CronTrigger {
    cron_expr: String,           // "0 */5 * * * *"
    channel_filter: ChannelId,   // h-tag 目標頻道
    payload: TriggerPayload,     // 下游事件模板
}

enum TriggerPayload {
    EventTemplate { kind: u16, tags: Vec<Tag>, content: String },
    InlineJson(Value),
}
```

### 介面簽名
```rust
trait SchedulerPort {
    fn register(trigger: CronTrigger) -> Result<TriggerId>;
    fn unregister(id: TriggerId) -> Result<()>;
    fn next_due(&self, now: Timestamp) -> Vec<DueTrigger>;
}
```

### 時序圖
```
Cron Tick → SchedulerPort::next_due() → DueTrigger 列表
    → 對每個 DueTrigger：構建 Kind 40099 事件 → Relay 發布
    → 更新 Trigger 下次觸發時間 → 持久化
```

### 驗收矩陣
| 條件 | 預期行為 |
|------|----------|
| 10k channels 併發 | P99 < 200ms |
| 重啟後 30s 內 | 自動追趕漏跑任務 |
| 測試 | `cargo test --workspace` 綠燈、無 Clippy 警告 |

---

```antigravity_handoff
[MODULE]: buzz-workflow-scheduler
[MVP_TARGET]: 以單一 Cron 觸發器替換現有輪詢，將重連風暴從 306 filters/次降至 1 delta filter/次
[INPUT_SPEC]: { trigger: "scheduled", cron: "0 */5 * * * *", channel_filter: "h=<uuid>" }
[OUTPUT_SPEC]: { event_kind: 40099, tags: [["h", "<uuid>"], ["cron", "<expr>"]], content: "{next_run_ts}" }
[ACCEPTANCE]:
  - 單節點 10k channels 併發觸發 < 200ms P99
  - 重啟後 30s 內自動追趕漏跑任務
  - `cargo test --workspace` 綠燈、無 Clippy 警告
```
