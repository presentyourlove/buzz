---
name: state-reconciler
description: "基於 Git Notes (refs/buzz/state/*) 的分散式狀態權威協調技能，消滅多看板雙寫漂移"
argument-hint: "[--reconcile] [--set-task <id> --status <status> --assignee <name>] [--verify]"
user-invocable: true
allowed-tools:
  - read_file
  - write_file
  - edit_file
  - shell
metadata:
  version: "1.0.0"
  author: "Antigravity"
  category: "governance"
  tags: [git-notes, state-reconciliation, kanban, single-source-of-truth]
---

# state-reconciler 狀態協調技能

## 概述
將專案中分散式待辦事項與看板狀態下沉至 Git Notes（命名空間 `refs/buzz/state/*`）作為唯一權威資料來源（Single Source of Truth），並提供單向渲染引擎自動編譯產出 Markdown 看板，從架構層根治狀態漂移。

## 使用方式

```bash
# 1. 執行全量狀態對齊與看板渲染
python skills/state_reconciler/reconciler_cli.py --reconcile

# 2. 寫入或更新任務狀態（原子化寫入 Git Notes）
python skills/state_reconciler/reconciler_cli.py --set-task 2.1 --status "completed" --assignee "Antigravity" --evidence "RESEARCH/RCA_BUZZ_RECENT_FAILURES.md 已就緒"

# 3. 驗證看板與 Git Notes 是否一致（零漂移校驗）
python skills/state_reconciler/reconciler_cli.py --verify
```

## DoD 驗收準則
- [ ] 支援 `git notes --ref=refs/buzz/state` 原子讀寫。
- [ ] 具備單向 Markdown 看板自動生成能力（覆蓋 `DAILY_EVOLUTION_TODO_LIST` 與 `ACTION_ITEMS_KANBAN`）。
- [ ] 模擬 10 次併發寫入時零資料損毀、延遲 < 5 秒。
