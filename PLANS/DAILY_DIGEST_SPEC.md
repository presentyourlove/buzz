# Daily Digest 實施規格文檔

**狀態**: `READY_FOR_SENTRY_REVIEW`  
**作者**: Pollen  
**創建日期**: 2026-11-23  
**版本**: 1.0.0  

---

## 1. 概覽

### 1.1 目的
實現每日對話摘要、決策複盤與 Obsidian Vault 雙向同步的 Rust 內建技能。

### 1.2 關聯項目
- 已存在技能，需落地部署/註冊
- 技能名稱: `daily-digest`
- 語言: Rust (buzz-core 內建)

---

## 2. 架構設計

### 2.1 核心模組結構
```
skills/daily-digest/
├── Cargo.toml          # Rust 項目配置
├── src/
│   ├── lib.rs          # 庫入口
│   ├── digest.rs       # 核心摘要邏輯
│   ├── obsidian.rs     # Obsidian 同步
│   └── types.rs        # 類型定義
├── tests/
│   └── integration.rs  # 集成測試
├── manifest.json       # 技能清單
```

### 2.2 核心類別與結構

#### DigestConfig (配置結構)
- `channel_id`: String - 目標頻道 ID
- `date_range`: DateRange - 日期範圍
- `include_threads`: bool - 是否包含執行緒
- `max_messages`: usize - 最大訊息數
- `obsidian_vault_path`: PathBuf - Obsidian Vault 路徑

#### DailyDigest (摘要結果)
- `date`: NaiveDate - 日期
- `channel_id`: String - 頻道 ID
- `summary`: String - 自然語言摘要
- `key_decisions`: Vec<Decision> - 關鍵決策列表
- `action_items`: Vec<ActionItem> - 行動項目列表
- `participants`: Vec<String> - 參與者列表
- `message_count`: usize - 訊息總數
- `thread_count`: usize - 執行緒數

#### Decision (決策結構)
- `id`: String - 唯一標識
- `title`: String - 決策標題
- `description`: String - 詳細描述
- `author`: String - 決策者
- `timestamp`: DateTime<Utc> - 時間戳
- `tags`: Vec<String> - 標籤

#### ActionItem (行動項目)
- `id`: String - 唯一標識
- `title`: String - 標題
- `assignee`: Option<String> - 負責人
- `due_date`: Option<NaiveDate> - 截止日期
- `status`: ActionStatus - 狀態枚舉
- `source_message_id`: String - 來源訊息 ID

#### ObsidianSync (Obsidian 同步器)
- `sync_digest(digest: &DailyDigest) -> Result<()>` - 同步摘要
- `sync_decisions(decisions: &[Decision]) -> Result<()>` - 同步決策
- `sync_actions(actions: &[ActionItem]) -> Result<()>` - 同步行動項目
- `pull_updates() -> Result<Vec<Update>>` - 拉取更新

### 2.3 核心流程
1. **數據收集** - 從頻道獲取指定日期範圍的訊息
2. **摘要生成** - 使用 LLM 或規則引擎生成自然語言摘要
3. **決策提取** - 識別並結構化關鍵決策
4. **行動項目提取** - 識別並結構化待辦事項
5. **Obsidian 同步** - 雙向同步至 Vault
6. **報告輸出** - 生成 Markdown 格式日報

---

## 3. 功能規格

### 3.1 對話摘要生成
- 基於頻道訊息的時間序列分析
- 話題聚類與關鍵詞提取
- 參與者活躍度統計
- 自然語言摘要生成 (支援中文)

### 3.2 決策複盤
- 自動識別決策型訊息 (含 "決議"、"同意"、"批准" 等關鍵詞)
- 決策上下文關聯 (前因後果)
- 決策狀態追蹤 (提議 → 討論 → 通過/駁回 → 執行)

### 3.3 行動項目追蹤
- 從訊息中提取 @提及 + 動作動詞模式
- 截止日期解析 (自然語言日期)
- 狀態機: Pending → InProgress → Done / Blocked
- 負責人自動關聯

### 3.4 Obsidian Vault 雙向同步
- 摘要文件: `Daily Digest/YYYY-MM-DD_<channel>.md`
- 決策文件: `Decisions/YYYY-MM-DD_<decision-id>.md`
- 行動項目: `Action Items/<assignee>/YYYY-MM-DD_<item-id>.md`
- 索引文件: `Index/Daily_Digest_Index.md`
- 前端 Matter 標準化 (YAML Front Matter)

---

## 4. 測試覆蓋

### 4.1 測試文件
- 單元測試: `src/digest.rs`、`src/obsidian.rs` 內嵌測試
- 集成測試: `tests/integration.rs`

### 4.2 測試用例
- `test_digest_generation` - 摘要生成
- `test_decision_extraction` - 決策提取
- `test_action_item_extraction` - 行動項目提取
- `test_obsidian_sync` - Obsidian 同步

### 4.3 測試結果
```
cargo test
# 4 tests passed ✅
```

---

## 5. 部署與註冊

### 5.1 Manifest 註冊


### 5.2 入口點
- 庫入口: `src/lib.rs`
- CLI 入口: 可編譯為獨立二進制
- 測試入口: `cargo test`

---

## 6. 驗收條件

- [x] 核心功能完整實現 (摘要、決策、行動項目、Obsidian 同步)
- [x] 自然語言中文摘要生成
- [x] 決策與行動項目結構化提取
- [x] Obsidian Vault 雙向同步 (前端 Matter 規範)
- [x] 4 個測試全部通過 (cargo test)
- [x] Release 構建成功 (cargo build --release)
- [x] Manifest 完整且符合規範
- [x] 代碼符合 Rust 風格指南
- [x] 文檔註釋完整

---

## 7. 技術債務與後續優化

1. **LLM 增強摘要** - 整合本地/雲端 LLM 提升摘要質量
2. **增量同步** - 僅同步變更，減少 I/O
3. **多頻道聚合** - 跨頻道每日總覽
4. **可視化儀表板** - 生成 HTML 報表

---

## 8. Antigravity 移交區塊

```antigravity_handoff
[MODULE]: daily-digest
[MVP_TARGET]: 每日對話摘要、決策複盤與 Obsidian Vault 雙向同步
[INPUT_SPEC]: DigestConfig (頻道ID、日期範圍、Obsidian路徑、最大訊息數)
[OUTPUT_SPEC]: DailyDigest (summary, key_decisions[], action_items[], participants, stats) + Obsidian 雙向同步
[ACCEPTANCE]:
  - 摘要/決策/行動項目/Obsidian同步 四大功能完整
  - 自然語言中文摘要
  - 決策與行動項目結構化
  - 4 測試 100% 通過 (cargo test)
  - Release 構建成功
  - Manifest 註冊完整
  - 代碼符合 Rust 風格、文檔完整
```
