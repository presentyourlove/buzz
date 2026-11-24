---
title: "B2: proactive-trigger-orchestrator MVP 藍圖規格"
version: "1.0.0"
phase: "Phase 59"
author: "Pollen"
status: "MVP_READY"
tags: [b2, proactive-trigger-orchestrator, mvp, blueprint]
---

# B2: proactive-trigger-orchestrator MVP 藍圖規格

> **核心痛點**：特工需要一個「主動觸發器協調層」，提供觸發器全生命週期 CRUD REST API、CircuitBreaker 熔斷機制、健康檢查與手動觸發介面，整合現有的 TriggerRuntime 背景服務（Port 8080 已運行）。

---

## 🎯 MVP 目標

在現有 `crates/buzz-agent/src/triggers/` 底層之上，暴露 **REST API 介面層**（Orchestrator），實現：
1. **觸發器 CRUD**：`POST/GET/PUT/DELETE /triggers`
2. **熔斷器管理**：`GET/POST /triggers/{id}/circuit-breaker`
3. **手動觸發**：`POST /triggers/{id}/fire`
4. **健康檢查**：`GET /health`

**架構定位**：Orchestrator = REST API 介面層，Runtime = 背景排程執行引擎（已就緒）

---

## 📥 輸入規格 (Input Spec)

### 1. 建立觸發器 `POST /triggers`

```json
{
  "name": "daily-digest",
  "description": "每日對話摘要收割",
  "schedule": "0 2 * * *",           // Cron 表達式（UTC）
  "timezone": "UTC",
  "enabled": true,
  "conditions": [
    {"type": "channel_has_messages", "channel_id": "general", "since_hours": 24}
  ],
  "actions": [
    {"type": "run_skill", "skill": "daily-digest", "args": {"channel": "general"}}
  ],
  "circuit_breaker": {
    "threshold": 3,
    "auto_reset_after_secs": 300
  }
}
```

### 2. 更新觸發器 `PUT /triggers/{id}` - 同建立格式（部分字段可選）

### 3. 手動觸發 `POST /triggers/{id}/fire`

```json
{}  // 空 body，立即評估條件並執行 actions
```

### 4. 熔斷器操作
- `GET /triggers/{id}/circuit-breaker` - 查詢狀態
- `POST /triggers/{id}/circuit-breaker/reset` - 手動重置

---

## 📤 輸出規格 (Output Spec)

### 觸發器物件
```json
{
  "id": "uuid-v4",
  "name": "daily-digest",
  "description": "每日對話摘要收割",
  "schedule": "0 2 * * *",
  "timezone": "UTC",
  "enabled": true,
  "conditions": [...],
  "actions": [...],
  "circuit_breaker": {
    "component": "trigger:daily-digest",
    "tripped": false,
    "failure_count": 0,
    "threshold": 3,
    "auto_reset_after_secs": 300
  },
  "created_at": "2026-11-22T05:49:28Z",
  "updated_at": "2026-11-22T05:49:28Z",
  "last_fired_at": null,
  "fire_count": 0,
  "next_fire": "2026-11-23T02:00:00Z"
}
```

### 熔斷器狀態
```json
{
  "component": "trigger:daily-digest",
  "tripped": false,
  "tripped_at": null,
  "reason": null,
  "failure_count": 0,
  "last_failure": null,
  "threshold": 3,
  "auto_reset_after_secs": 300
}
```

### 健康檢查
```json
{
  "status": "healthy",
  "uptime_secs": 3600,
  "trigger_count": 5,
  "enabled_count": 4,
  "circuit_breakers": {"open": 0, "half_open": 0, "closed": 5}
}
```

---

## ✅ 驗收條件 (Acceptance Criteria)

1. **API 完整性**：
   - [ ] `POST/GET/PUT/DELETE /triggers` 全部通過測試
   - [ ] `GET/POST /triggers/{id}/circuit-breaker` 通過測試
   - [ ] `POST /triggers/{id}/fire` 通過測試
   - [ ] `GET /health` 回傳 `{"status": "healthy"}`

2. **整合 Runtime**：
   - [ ] 建立觸發器 → 自動註冊到 `TriggerRuntime` 排程器
   - [ ] 更新觸發器 → 熱重載（停用舊排程 → 註冊新排程）
   - [ ] 刪除觸發器 → 從 Runtime 移除
   - [ ] 啟用/停用 → 同步 Runtime 排程狀態

3. **熔斷器行為**：
   - [ ] Action 執行失敗 → `failure_count++`，達閾值 → `tripped=true`
   - [ ] `tripped=true` 時 → 自動跳過該觸發器的排程執行
   - [ ] `auto_reset_after_secs` 到期 → 自動半開 → 成功則關閉
   - [ ] 手動重置 → 立即恢復 `closed` 狀態

4. **品質門檻**：
   - [ ] `cargo test -p buzz-agent test_orchestrator` 全綠
   - [ ] 無 `unwrap()`/`expect()` 在生產路徑
   - [ ] 結構化日誌（`tracing` JSON 格式）
   - [ ] 優雅關機：SIGTERM 10 秒內完成

5. **部署就緒**：
   - [ ] `ORCHESTRATOR_PORT` 環境變數可配置（預設 8081）
   - [ ] `ORCHESTRATOR_STORAGE_DIR` 可配置
   - [ ] 單一二進位 `buzz-orchestrator` 可獨立運行

---

## 🔧 實作現況

**底層已就緒（Runtime，Phase 3-4 完成）**：
- ✅ `crates/buzz-agent/src/triggers/runtime.rs` - `TriggerRuntime` 背景服務
- ✅ `crates/buzz-agent/src/triggers/scheduler.rs` - Cron 排程器
- ✅ `crates/buzz-agent/src/triggers/trigger_registry.rs` - 觸發器註冊表
- ✅ `crates/buzz-agent/src/triggers/condition.rs` - 條件求值器
- ✅ `crates/buzz-agent/src/triggers/event_bus.rs` - 事件總線
- ✅ `crates/buzz-agent/src/triggers/orchestrator/` - Orchestrator REST API 層
  - ✅ `api.rs` - Axum 路由與處理器
  - ✅ `circuit_breaker.rs` - 熔斷器（復用 `health_guardian.rs` 模式）
  - ✅ `state.rs` - 共享狀態
  - ✅ `routes.rs` - 路由定義

**Port 8080 Runtime 已在背景運行**，Orchestrator API 需暴露在 **Port 8081**（避免衝突）。

---

## antigravity_handoff

```antigravity_handoff
[MODULE]: proactive-trigger-orchestrator
[MVP_TARGET]: 暴露觸發器全生命週期 CRUD REST API、CircuitBreaker 熔斷、手動觸發、健檢介面，整合現有 TriggerRuntime (Port 8080)
[INPUT_SPEC]: POST/PUT /triggers {name, schedule, conditions[], actions[], circuit_breaker} | POST /triggers/{id}/fire {} | POST /triggers/{id}/circuit-breaker/reset {}
[OUTPUT_SPEC]: Trigger 物件含 id/next_fire/fire_count/circuit_breaker 狀態 | Health {status, uptime, counts}
[ACCEPTANCE]: cargo test test_orchestrator 全綠、熱重載驗證、熔斷自動/手動重置驗證、SIGTERM 10s 優雅關機
```
