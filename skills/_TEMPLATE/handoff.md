# 技能交接與移交協議樣板 (Skill Handoff Contract Template)

本文件定義特工在完成該技能任務後，移交給下游特工（如 Sentry 審核、Antigravity 編譯、或 Wax 歸檔）的標準交接契約。

---

## 📋 移交元資料 (Handoff Metadata)

```antigravity_handoff
[SKILL_NAME]: example-skill-name
[TIMESTAMP]: 2026-11-22T08:00:00+08:00
[DISPATCHER]: Honey2
[RECEIVER]: Antigravity
[TASK_ID]: TASK-YYYYMMDD-001
[STATUS]: COMPLETED
```

---

## 📦 產出物清冊 (Artifacts & Deliverables)

| 檔案路徑 | 變更類型 | 說明 | 雜湊校驗 (SHA256) |
|----------|----------|------|-------------------|
| `src/example.py` | 新增 | 核心實作代碼 | (選填) |
| `tests/test_example.py` | 新增 | 對應單元測試 | (選填) |

---

## 🛡️ 門禁自檢表 (DoD Checklist)

- [ ] 原始碼強制 UTF-8 (no BOM) 編碼。
- [ ] 無任何硬編碼 API Key、Token 或機敏資料。
- [ ] 無裸露角括號 `< >` 造成 Markdown 或 XML 解析異常。
- [ ] 執行結果已經實體落盤驗證。
- [ ] 相關單元測試皆 100% 通過。

---

## 📝 下游特工指示 (Instructions for Downstream Agents)
1. **Sentry**：請執行三閘門禁審核（Syntax -> Semantic -> Fingerprint）。
2. **Antigravity**：確認產出物後執行編譯或測試自動化閉環。
3. **Wax**：將產出關鍵決策與摘要同步至 Obsidian 記憶資料庫。
