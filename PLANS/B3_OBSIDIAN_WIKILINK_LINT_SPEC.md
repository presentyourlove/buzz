---
title: "B3 美學門禁 - Obsidian WikiLink 完整性掃描器 MVP 規格"
tags: [b3-aesthetic-gate, obsidian, wikilink, lint, knowledge-graph]
status: READY_FOR_SENTRY_REVIEW
created: 2026-11-23
author: "Honey (日常執行助理)"
reviewer: "Sentry (安全與架構審核官)"
---

# B3 美學門禁 - Obsidian WikiLink 完整性掃描器 MVP 規格

## 🎯 MVP 目標
建立 `buzz obsidian:lint` 指令，掃描 `wiki/01-Cold-Memory/`、`wiki/04-Social-Scraps/` 所有 `.md` 檔案，驗證：
1. `[[WikiLink]]` 目標檔案存在（無孤立節點）
2. 雙向反向連結正確（A 鏈接 B ⇄ B 反向鏈接 A）
3. 新增筆記自動補全反向連結

## 📥 輸入規格 (INPUT_SPEC)
- 掃描根目錄：`C:\私人\ai agent\buzz-obsidian\wiki\`
- 目標子目錄：`01-Cold-Memory/`、`04-Social-Scraps/`
- 檔案格式：Markdown，支援 `[[WikiLink]]`、`[[WikiLink|Alias]]`、`[[WikiLink#Heading]]` 語法
- 索引來源：現有 `wiki/INDEX.md` 根目錄索引

## 📤 輸出規格 (OUTPUT_SPEC)
- CLI 指令：`buzz obsidian:lint [--fix] [--path <subdir>]`
- 輸出格式：結構化 JSON + 人類可讀摘要
- 退出碼：0=全通過、1=發現錯誤、2=自動修復完成、3=嚴重錯誤
- `--fix` 選項：自動補全缺失的反向連結（在目標檔案 `## 反向連結` 區塊追加）

## ⚙️ 核心演算法 (抗重力移交區塊)
```antigravity_handoff
[MODULE]: obsidian-wikilink-linter
[MVP_TARGET]: 實現 WikiLink 完整性掃描與自動修復，確保知識圖譜雙向連結零斷點
[INPUT_SPEC]:
  - root: "C:\私人\ai agent\buzz-obsidian\wiki\\"
  - targets: ["01-Cold-Memory/", "04-Social-Scraps/"]
  - link_pattern: regex \{\{([^}]+)\}\} (支援 alias、anchor、block reference)
  - index: "wiki/INDEX.md" (現有根目錄索引)
[OUTPUT_SPEC]:
  - cli: "buzz obsidian:lint [--fix] [--json]"
  - report: {broken_links: [], orphan_nodes: [], missing_backlinks: [], fixed_count: 0}
  - exit_code: 0|1|2|3
  - fix_action: 目標檔案追加 "## 反向連結\n- [[SourceNote]]" (避免重複)
[ACCEPTANCE]:
  - 測試用例 1：建立 3 個含破損連結、孤立節點、缺反向連結的測試筆記 → lint 偵測全部 3 類錯誤
  - 測試用例 2：`--fix` 模式 → 缺失反向連結自動補全、破損連結報錯不修、孤立節點標記待人工處理
  - 驗收指標：掃描 500+ 筆記 < 10 秒；零誤報；修復冪等（重複執行不產生重複反向連結）
```

## 🔧 實作切入點
1. **CLI 入口**：在 `crates/buzz-cli/src/commands/` 新增 `obsidian_lint.rs` 子命令
2. **核心邏輯**：獨立 crate `buzz-obsidian-lint`（或內建於 `buzz-cli`），負責圖建構、驗證、修復
3. **圖建構**：單次遍歷建立 `HashMap<note_id, NoteNode>`，邊集為 `Vec<(src, dst, link_type)>`
4. **驗證規則**：
   - 破損連結：目標 `note_id` 不存在於圖中
   - 孤立節點：入度=0 且出度=0 的節點（排除 INDEX.md 登記項）
   - 缺反向連結：A→B 存在但 B 的反向連結區塊無 A
5. **修復策略**：`--fix` 僅處理「缺反向連結」；破損連結與孤立節點輸出報告供人工決策

## ✅ 驗收條件
- [ ] `buzz obsidian:lint` 完整掃描兩目錄，輸出結構化報告
- [ ] `buzz obsidian:lint --fix` 自動補全缺失反向連結，冪等安全
- [ ] 破損連結、孤立節點、缺反向連結三類錯誤分類準確，零誤報
- [ ] 效能：全量掃描 500 筆記 < 10 秒；增量掃描（單檔）< 500ms
- [ ] 整合既有 `wiki/INDEX.md` 索引，不重複建構索引
