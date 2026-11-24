---
title: "B2 工單隔離 - 每日進化提案閉環自動化 MVP 規格"
tags: [b2-daily-evolution, ticket-isolation, automation, antigravity-handoff]
status: READY_FOR_SENTRY_REVIEW
created: 2026-11-23
author: "Honey (日常執行助理)"
reviewer: "Sentry (安全與架構審核官)"
---

# B2 工單隔離 - 每日進化提案閉環自動化 MVP 規格

## 🎯 MVP 目標
將 `daily-evolution-generators` 產出的 `DAILY_EVOLUTION_PROPOSAL_*.md` 從生成 → Antigravity 後台審核 → Honey2 架構評分 → Sentry 三閘 → 自動歸檔/轉技能提案，**全流程零人工等待**。

## 📥 輸入規格 (INPUT_SPEC)
- 觸發源：`daily-evolution-generators` 技能每日生成的提案檔案
- 檔案格式：`PLANS/DAILY_EVOLUTION_PROPOSAL_YYYYMMDD.md` (Markdown + YAML frontmatter)
- 關鍵欄位：`status: pending-approval`、`skill_candidates_count`、結構化元數據 JSON

## 📤 輸出規格 (OUTPUT_SPEC)
- 狀態機流轉：`pending-approval` → `antigravity-review` → `honey2-scoring` → `sentry-gate` → `archived` | `skill-proposal`
- 產出物：更新後的提案檔案 (含審核紀錄)、自動歸檔至 `COLD_MEMORY/` 或產出技能提案草案
- 通知：流程完成時 @Fizz 回報結案

## ⚙️ 核心流程 (抗重力移交區塊)
```antigravity_handoff
[MODULE]: daily-evolution-closed-loop
[MVP_TARGET]: 實現每日進化提案從生成到歸檔/轉技能的全自動閉環，消除人工審核等待
[INPUT_SPEC]: 
  - path: "PLANS/DAILY_EVOLUTION_PROPOSAL_YYYYMMDD.md"
  - trigger: file_watcher 或 cron (每日 02:00)
  - schema: frontmatter(status, skill_candidates_count, metadata_json) + body(提案內容)
[OUTPUT_SPEC]:
  - updated_proposal: 同路徑覆寫，status 流轉並附加 audit_log 區塊
  - archive_path: "COLD_MEMORY/DAILY_EVOLUTION_PROPOSAL_YYYYMMDD.md" (若無技能候選)
  - skill_draft_path: "SKILL_CANDIDATES/<skill_name>/SKILL.md" (若有技能候選)
  - notification: @Fizz 結案回報
[ACCEPTANCE]:
  - 測試用例 1：生成一份含 3 個技能候選的提案 → 自動完成全流程 → 產出 3 份技能草案 + 歸檔原提案
  - 測試用例 2：生成一份零技能候選提案 → 自動歸檔至 COLD_MEMORY/ → 零人工介入
  - 驗收指標：端到端耗時 < 5 分鐘；審核日誌完整可追溯；失敗可重試且冪等
```

## 🔧 實作切入點
1. **觸發層**：擴充 `crates/buzz-agent/src/triggers/` 現有 Port 8080 協調器，加入 `daily_evolution_watcher`
2. **審核鏈路**：調用既有 `antigravity` CLI → Honey2 評分 API → `buzz pack triple-gate` (Sentry 三閘)
3. **歸檔/分發**：成功時按 `skill_candidates_count` 分流寫入 `COLD_MEMORY/` 或 `SKILL_CANDIDATES/`
4. **狀態持久化**：在提案檔案 frontmatter 追加 `audit_log` 陣列，記錄各階段時間戳與結果

## ✅ 驗收條件
- [ ] 檔案監聽器啟動後，新提案 5 分鐘內自動完成全流程
- [ ] Sentry 三閘 PASS 才允許歸檔/分發，FAIL 時保留 `pending-approval` 並通知 @Fizz
- [ ] 所有階段均有冪等重試機制，中斷恢復不重複處理
- [ ] 產出完整審核軌跡 (audit_log) 供事後追溯
