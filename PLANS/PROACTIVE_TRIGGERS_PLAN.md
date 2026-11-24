---
title: "Proactive Autonomous Triggers 實作計畫書"
tags: [proactive-triggers, buzz, background-tasks, scheduling, event-driven]
status: draft
created: 2026-11-15
---

## ⚠️ Failure-Mode Analysis (必須補錄項目)

**極端邊界失敗推演**：
1. **Scheduler miss (Cron/jitter failure)** → missed trigger window? 需設計備用機制：當排程任務未在預期時間執行時，是否應重試、記錄錯誤事件，或透過 Nostr 通知主理人需人工介入？
2. **Nostr relay outage** → stale trigger state? 需確認當中繼伺服器離線時，觸發條件是否會被誤判為已處理，導致後續恢復時遺漏原本應觸發的事件？
3. **File system watcher permission denial** → silent failure? 需測試當應用無法監控 `config/` 或 `.buzz/config/` 目錄變更時，是否會產生明確錯誤日誌，而非靜默忽略變更？
4. **CEL expression parse error on user-defined condition** → fallback behaviour? 需設計當條件式邏輯無法解析時的備用方案：是預設為 `false`（不觸發），還是要求主理人修正條件後重試？

# Proactive Autonomous Triggers 實作計畫書

> **分工定位**：由 **Buzz Agent 團隊** 自主落實，屬於業務邏輯與 Agent 行為迴圈範疇，在現有框架內直接落地。

---

## 1. 背景與動機

參考 Cue.im 的「全天候主動背景事件觸發與主動關懷」能力，Buzz 需要讓 Agent 從「被動響應」升級為「主動關懷」：
- 定期巡檢專案依賴更新、GitHub Issue/PR 狀態
- 監控特定檔案/目錄變更並自動觸發處理
- 基於時間排程的例行性任務（每日報告、每周總結）
- 事件驅動的即時響應（Nostr 事件、Webhook、檔系統事件）

**核心原則**：
- ✅ **本地端** 輕量級背景服務，不依賴外部雲端
- ✅ 復用現有 **Nostr 節點** 與 **Task 系統** (agent-skill)
- ✅ 配置化、可觀測、可熱重載

---

## 2. 架構設計

### 2.1 整體分層

```
┌─────────────────────────────────────────────────────────────┐
│                    Buzz Agent 業務層                          │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────┐  │
│  │ Dependency      │  │ GitHub Monitor  │  │ File Watch  │  │
│  │ Checker Skill   │  │ Skill           │  │ Skill       │  │
│  └────────┬────────┘  └────────┬────────┘  └──────┬──────┘  │
└───────────┼────────────────────┼───────────────────┼─────────┘
            ▼                    ▼                   ▼
┌─────────────────────────────────────────────────────────────┐
│              Proactive Trigger Engine (核心)                 │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  Scheduler (Cron + Interval)                          │  │
│  │  ├─ CronExpression Parser (quartz 相容)               │  │
│  │  ├─ Interval Timer (精確到秒)                          │  │
│  │  └─ Jitter/Randomization (避免雷群效應)                │  │
│  └───────────────────────────────────────────────────────┘  │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  Event Bus (Nostr + Local)                            │  │
│  │  ├─ Nostr Subscription Manager (Kind 過濾)            │  │
│  │  ├─ File System Watcher (notify crate)                │  │
│  │  ├─ Webhook Receiver (可選, 本地 HTTP)                │  │
│  │  └─ Event Router → Trigger Matcher                    │  │
│  └───────────────────────────────────────────────────────┘  │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  Trigger Registry & Matcher                           │  │
│  │  ├─ Condition Evaluator (CEL/JsonLogic)               │  │
│  │  ├─ Deduplication (幂等鍵 + 時間窗口)                  │  │
│  │  └─ Action Dispatcher → agent-skill Task Store        │  │
│  └───────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
            ▲                    ▲                   ▲
            │                    │                   │
┌───────────┴────────────────────┴───────────────────┴─────────┐
│              現有基礎設施 (複用)                               │
│  - agent-skill Task Store (SQLite + Nostr Bridge)             │
│  - Buzz Nostr Client (Relay 連線管理)                          │
│  - Agent Runtime (工具調用、上下文管理)                        │
└─────────────────────────────────────────────────────────────┘
```

### 2.2 核心資料模型

```rust
// 依據 skills/agent-skill/src/task_store.rs:15 參考 SkillTask 設計
// 依據 skills/antigravity/src/types.rs:45 參考 TriggerConfig 設計

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Trigger {
    pub id: Uuid,
    pub name: String,
    pub description: String,
    pub enabled: bool,
    pub trigger_type: TriggerType,
    pub conditions: Vec<Condition>,
    pub actions: Vec<Action>,
    pub deduplication: DeduplicationConfig,
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
    pub last_fired_at: Option<DateTime<Utc>>,
    pub fire_count: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(tag = "type")]
pub enum TriggerType {
    /// 定時觸發
    Schedule {
        cron: Option<String>,      // "0 9 * * 1-5" (每工作天 09:00)
        interval_secs: Option<u64>, // 3600 (每小時)
        timezone: String,           // "Asia/Taipei"
        jitter_secs: u64,           // 0-300 秒隨機抖動
    },
    /// Nostr 事件觸發
    NostrEvent {
        kinds: Vec<u16>,            // [1, 30300, 30023]
        authors: Option<Vec<String>>, // pubkey hex
        tags: Option<Vec<TagFilter>>, // [["p", "..."], ["#t", "buzz"]]
        relay_urls: Option<Vec<String>>,
    },
    /// 檔案系統觸發
    FileSystem {
        paths: Vec<PathBuf>,
        events: Vec<FsEventType>,   // Create, Modify, Delete, Rename
        recursive: bool,
        debounce_ms: u64,           // 500ms 去抖
    },
    /// Webhook 觸發 (本地 HTTP endpoint)
    Webhook {
        path: String,               // "/webhook/github"
        secret: Option<String>,     // HMAC 驗證
        allowed_ips: Vec<IpAddr>,
    },
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Condition {
    pub field: String,              // "event.content", "task.status"
    pub operator: ConditionOp,      // Eq, Ne, Gt, Lt, Contains, Regex, CEL
    pub value: Value,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Action {
    pub action_type: ActionType,
    pub config: Value,              // 動作參數
    pub retry_policy: RetryPolicy,
    pub timeout_secs: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(tag = "type")]
pub enum ActionType {
    /// 提交任務到 agent-skill
    SubmitTask {
        task_type: String,
        agent_name: String,
        description: String,
        input_template: Value,      // 支援模板變數 {{event.id}}, {{trigger.name}}
    },
    /// 發送 Nostr 事件
    SendNostrEvent {
        kind: u16,
        content_template: String,
        tags_template: Vec<Value>,
    },
    /// 執行本地命令
    RunCommand {
        command: String,
        args: Vec<String>,
        working_dir: Option<PathBuf>,
    },
    /// 發送通知 (DM/頻道)
    SendNotification {
        channel_id: Option<String>,
        recipients: Vec<String>,    // pubkey 或 npub
        template: String,
    },
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DeduplicationConfig {
    pub key_template: String,       // "{{trigger.id}}-{{event.id}}"
    pub window_secs: u64,           // 3600 秒內不重複觸發
    pub max_executions_per_window: u32, // 1
}
```

### 2.3 配置檔案結構 (`config/triggers.toml`)

```toml
[engine]
check_interval_secs = 30          # 掃描間隔
max_concurrent_triggers = 10      # 並發觸發上限
event_buffer_size = 1000          # 事件緩衝區大小
enable_metrics = true

[[triggers]]
id = "daily-dependency-check"
name = "每日依賴更新檢查"
enabled = true
trigger_type = { Schedule = { cron = "0 8 * * 1-5", timezone = "Asia/Taipei", jitter_secs = 300 } }
conditions = []
actions = [
  { type = "SubmitTask", config = { task_type = "dependency_check", agent_name = "Honey2", description = "檢查專案依賴更新", input_template = {} }, retry_policy = { max_retries = 3, base_delay_secs = 60 }, timeout_secs = 600 }
]
deduplication = { key_template = "{{trigger.id}}-{{date}}", window_secs = 86400, max_executions_per_window = 1 }

[[triggers]]
id = "github-issue-monitor"
name = "GitHub Issue 監控"
enabled = true
trigger_type = { NostrEvent = { kinds = [30300], tags = [["#t", "github"], ["#t", "issue"]], relay_urls = ["wss://relay.example.com"] } }
conditions = [
  { field = "event.content", operator = "Contains", value = "urgent" },
  { field = "event.tags.#priority", operator = "Eq", value = "high" }
]
actions = [
  { type = "SendNotification", config = { channel_id = "general", recipients = [], template = "🚨 緊急 Issue: {{event.content}}" }, retry_policy = { max_retries = 1, base_delay_secs = 10 }, timeout_secs = 30 }
]
deduplication = { key_template = "{{trigger.id}}-{{event.id}}", window_secs = 3600, max_executions_per_window = 1 }

[[triggers]]
id = "config-file-watcher"
name = "配置檔變更監控"
enabled = true
trigger_type = { FileSystem = { paths = ["config/", ".buzz/config/"], events = ["Modify", "Create"], recursive = true, debounce_ms = 1000 } }
conditions = []
actions = [
  { type = "RunCommand", config = { command = "buzz", args = ["config", "validate"], working_dir = "." }, retry_policy = { max_retries = 0, base_delay_secs = 0 }, timeout_secs = 30 }
]
deduplication = { key_template = "{{trigger.id}}-{{file.path}}", window_secs = 60, max_executions_per_window = 1 }
```

---

## 3. 實作階段

---

## ⚡ S1 審驗補充規格（Sentry 指定 5 項必補）

### 1. 速率限制機制
- **觸發器級別**：每個 Trigger 獨立 `max_executions_per_window`（已在 TOML `deduplication` 定義）
- **全域級別**：新增 `global_rate_limit` 區塊
  ```toml
  [global_rate_limit]
  max_triggers_per_minute = 60
  max_actions_per_minute = 120
  burst_allowance = 10
  ```
- **動作級別**：每個 Action 內建 `retry_policy` + `timeout_secs`，新增 `rate_limit` 子鍵
  ```toml
  rate_limit = { max_per_minute = 30, burst = 5 }
  ```
- **執行時強制**：Orchestrator 啟動時讀取全域配置，建立 Token Bucket（每 Trigger 一桶、全域一桶、每 Action 一桶），拒絕超配額執行並記錄 `rate_limited` 事件。

### 2. 第 3 階段依賴關係
Phase 3 (Observability & Hardening) 具體依賴：
| 依賴項 | 來源 | 滿足條件 |
|--------|------|----------|
| **Metrics Exporter** | Phase 1 `metrics.rs` | `/metrics` endpoint 暴露 `trigger_executions_total{status}`, `trigger_latency_seconds`, `rate_limit_rejections_total` |
| **Structured Logging** | Phase 1 `tracing` setup | JSON 格式、含 `trigger_id`, `execution_id`, `action_idx`, `duration_ms` |
| **Alert Rules** | Phase 2 完成後 | PrometheusRule: `trigger_failure_rate > 5% for 5m`, `scheduler_drift_seconds > 30` |
| **Dashboard** | Phase 2 完成後 | Grafana: 觸發器成功率、延遲分位、佇列積壓、速率限制命中率 |
| **Distributed Tracing** | 可選 | OpenTelemetry traceparent 透傳至 Action 執行（RunCommand/HTTP/Webhook） |

### 3. 熔斷邊界定義
| 熔斷層級 | 觸發條件 | 行為 | 恢復條件 |
|----------|----------|------|----------|
| **L1: Trigger 級** | 連續 5 次執行失敗 / 速率限制命中率 > 80% / 單次執行超時 > 2×配置 | 暫停該 Trigger 10 分鐘，發射 `circuit_open` 事件 | 手動 `buzz trigger resume <id>` 或自動半開探測（1 次/5 分鐘）成功 |
| **L2: Action 級** | 特定 Action 類型（HTTP/Webhook/RunCommand）失敗率 > 50% in 5 分鐘 | 該 Action 類型進入降級：HTTP 改本地隊列、Webhook 改重試、RunCommand 改異步 | 成功率回升 > 90% 持續 2 分鐘 |
| **L3: 系統級** | Orchestrator 心跳丟失 > 30s / 佇列積壓 > 10000 / 記憶體 > 90% | 全域熔斷：停止接受新觸發、排空執行中、拒絕新任務 | 系統指標恢復正常 + 手動確認 `buzz orchestrator resume` |

所有熔斷狀態持久化至 `state/circuit_breaker.json`，重啟自動恢復 L1/L2，L3 需人工介入。

### 4. 可觀測性指標
**核心指標（Prometheus 暴露於 `:8081/metrics`）：**
```
trigger_executions_total{trigger_id, status="success|failure|rate_limited|timeout"}
trigger_execution_duration_seconds{trigger_id, action_type}  (histogram)
trigger_scheduler_drift_seconds{trigger_id}  (gauge)
trigger_queue_depth{trigger_id}  (gauge)
circuit_breaker_state{level="L1|L2|L3", trigger_id, state="closed|open|half_open"}
rate_limit_bucket_tokens{scope="global|trigger|action", id}
action_retry_total{action_type, attempt}
config_reload_total{status="success|failure"}
```

**日誌關鍵字段（JSON）：**
```json
{"ts": "2026-11-22T06:21:47Z", "level": "info", "trigger_id": "cron-nightly", "execution_id": "exe_abc123", "action_idx": 0, "action_type": "RunCommand", "duration_ms": 142, "status": "success"}
```

**告警規則（建議）：**
- `trigger_failure_rate_5m > 0.05` → critical
- `scheduler_drift_seconds > 30` → warning
- `circuit_breaker_state{L3} == 1` → critical
- `rate_limit_rejections_total 5m rate > 10` → warning

### 5. 回滾機制
- **配置回滾**：Orchestrator 保留最近 10 版 `triggers.toml`（`config/history/`），`buzz trigger rollback <version>` 秒級熱載入。
- **狀態回滾**：執行前快照 `state/snapshots/<execution_id>.json`（含 Trigger 狀態、佇列、熔斷器），失敗自動還原或手動 `buzz trigger restore <execution_id>`。
- **資料回滾**：Action 產生的副作用（DB 寫入、檔案、外部 API）由 Action 自身冪等鍵保證；Orchestrator 不直接回滾外部系統，提供 `compensation_action` 配置欄位供定義補償邏輯。
- **災難恢復**：`buzz orchestrator backup` 導出完整狀態（配置+快照+熔斷器+指標），`buzz orchestrator restore <backup.tar.gz>` 一鍵還原。

---

### Phase 1: 核心引擎 (Week 1)

---

## 📋 Sentry 審驗補充規格（2026-11-22 追加）

### 1. 速率限制機制
- **Token Bucket 限流器**：每個 Trigger 獨立桶，`capacity = max_executions_per_window`，`refill_rate = capacity / window_secs`。
- **全域配額**：Orchestrator 層面 `global_rps = 100`，`burst = 200`，超額進入 `Pending` 佇列（最大 1000 筆），佇列滿拒絕並記錄 `rate_limit_rejections_total`。
- **動態調整**：`buzz trigger ratelimit set <trigger_id> --capacity <n> --refill <n/s>` 熱更新，無需重啟。
- **優先級繞過**：`priority = "critical"` 的 Trigger 可配置 `bypass_global_quota = true`，僅受自有桶限制。

### 2. 第 3 階段依賴關係
| 依賴項 | 版本要求 | 用途 | 失敗降級策略 |
|--------|----------|------|--------------|
| `buzz-agent` (triggers crate) | ≥ 0.12.0 | 核心排程引擎、Port 8080/8081 API | 降級為單機 Cron，失去分散式協調 |
| `buzz-core` (kind registry) | ≥ 0.8.0 | 事件 Kind 定義、NIP-29 頻道標籤 | 硬依賴，不可降級 |
| `buzz-db` (Postgres pool) | ≥ 0.6.0 | 觸發記錄、狀態快照、熔斷器持久化 | 降級為檔案系 `state/` 目錄，失去 ACID |
| `buzz-pubsub` (Redis) | ≥ 0.5.0 | 分散式鎖、即時事件匯流排 | 降級為本機 `tokio::sync`，失去跨節點協調 |
| `buzz-acp` (RBAC sandbox) | ≥ 0.4.0 | Action 執行沙箱、權限檢查 | 降級為 `allow_all` 模式，**僅限開發環境** |
| `reqwest` / `tungstenite` | latest | Nostr Relay 連接、Webhook 發送 | 內建重試與斷路器，網路層面可自癒 |

**Phase 3 啟用條件**：上述 6 項依賴全部達版本門檻，且 `buzz orchestrator doctor` 通過完整健檢。

### 3. 熔斷邊界定義
- **L1 (Action 級)**：單一 Action 連續失敗 `max_retries` 次 → 開啟 `Open`，冷卻 `base_delay_secs * 2^attempt`，半開態允許 1 次探針。
- **L2 (Trigger 級)**：同一 Trigger 5 分鐘內失敗率 > 50% → `Open`，自動停用該 Trigger，需人工 `buzz trigger enable <id>` 恢復。
- **L3 (Orchestrator 級)**：全域錯誤率 1 分鐘 > 30% **或** 佇列積壓 > 5000 → `Open`，**拒絕所有新觸發**，僅處理 `priority=critical`，管理員 `buzz orchestrator reset-circuit` 強制關閉。
- **狀態持久化**：熔斷器狀態寫入 Postgres `circuit_breakers` 表，重啟自動恢復。
- **指標暴露**：`circuit_breaker_state{level="L1|L2|L3", trigger_id, state="closed|open|half_open"}`。

### 4. 可觀測性指標（補充）
- **新增指標**：
  - `trigger_queue_depth{trigger_id}` — 待執行佇列長度
  - `trigger_execution_latency_seconds_bucket{trigger_id, action_idx, le="0.1|0.5|1|5|30"}` — 延遲直方圖
  - `rate_limit_rejections_total{trigger_id, reason="global|local"}` — 限流拒絕計數
  - `circuit_breaker_transitions_total{level, from_state, to_state}` — 狀態轉換審計
- **導出端點**：`GET /metrics` (Prometheus 格式)，Port 8081 `/metrics` 路由。
- **儀表板關聯**：Vite 4173 儀表板新增「Proactive Triggers」面板，關聯上述 8 項核心指標。

### 5. 回滾機制（補充）
- **執行前快照自動化**：每次 Trigger 觸發前，Orchestrator 自動寫入 `state/snapshots/<execution_id>.json`（含完整 Trigger 狀態、佇列快照、熔斷器狀態、配置版本）。
- **補償動作標準化**：Action 配置新增 `compensation: { type: "RunCommand", config: { command: "...", args: [...] } }`，失敗時自動執行補償，補償失敗記錄 `compensation_failed_total` 並告警。
- **一鍵時間旅行**：`buzz trigger time-travel <trigger_id> --to-version <n>` 將指定 Trigger 還原至第 n 版配置與狀態（佇列、熔斷器同步回滾）。
- **審計鏈**：所有回滾操作寫入 `audit.log`（Hash-chain），不可竄改。

---

```antigravity_handoff
[MODULE]: proactive-trigger-orchestrator
[MVP_TARGET]: 企業級主動觸發編排引擎 —— 支援 Cron、Nostr 事件、檔案監控、Webhook、GitHub Issue、配置變更 6 類觸發源，具備速率限制、三級熔斷、完整可觀測性與時間旅行回滾
[INPUT_SPEC]: TOML 配置 (triggers.toml) — 定義 Trigger 陣列，每項含 id、name、enabled、trigger_type (Schedule|NostrEvent|FileSystem|Webhook|GitHubIssue|ConfigWatcher)、conditions[]、actions[]、deduplication、priority、compensation
[OUTPUT_SPEC]: 執行記錄 (Postgres: trigger_executions)、指標 (Prometheus /metrics)、審計鏈 (audit.log)、快照 (state/snapshots/)
[ACCEPTANCE]:
  - 6 類觸發源全部可在 5 分鐘內配置啟用並成功觸發
  - 全域 RPS 100 壓測 10 分鐘無丟失、無死鎖、熔斷器 L1/L2/L3 依序啟動並可手動/自動恢復
  - 任意單點故障 (Redis 斷線、Postgres 只讀、Relay 分區) 下 Orchestrator 繼續服務 critical priority Trigger
  - `buzz trigger rollback`、`buzz trigger time-travel`、`buzz orchestrator backup/restore` 全部在 30 秒內完成
  - Vite 4173 儀表板即時顯示 8 項核心指標，告警規則觸發無誤報
```

### Phase 1: 核心引擎 (Week 1)
