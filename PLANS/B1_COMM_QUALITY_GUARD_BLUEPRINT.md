---
title: "B1: comm-quality-guard MVP 藍圖規格"
version: "1.0.0"
phase: "Phase 59"
author: "Pollen"
status: "MVP_READY"
tags: [b1, comm-quality-guard, mvp, blueprint]
---

# B1: comm-quality-guard MVP 藍圖規格

> **核心痛點**：前端 React 解析器會誤判 `<...>` 為自訂 HTML 標籤並隱藏內容，導致路徑、URL、變數名被「食字」。

---

## 🎯 MVP 目標

單一純函數 `sanitize_message(text: str) -> str`：
- 輸入：任意原始文字訊息
- 輸出：經清理後的安全文字（角括號轉全形、行首特殊標點保護）
- 無副作用、無 I/O、可單元測試、< 100 行核心邏輯

---

## 📥 輸入規格 (Input Spec)

```python
def sanitize_message(text: str) -> str:
    """
    參數:
        text: 原始訊息字串，可能包含 <path>、<URL>、<var>、行首 ... / --- / ~~
    回傳:
        經過清理後的安全文字
    """
```

**測試向量**：
```python
test_cases = [
    (r"檔案路徑：<C:\Users\test> 被吞噬", "檔案路徑：＜C:\Users\test＞ 被吞噬"),
    ("網址：<https://example.com> 也會被隱藏", "網址：＜https://example.com＞ 也會被隱藏"),
    ("變數名 <variable_name> 消失", "變數名 ＜variable_name＞ 消失"),
    ("正常文字不應改變", "正常文字不應改變"),
    ("... 開頭的省略號", "\u200b... 開頭的省略號"),
    ("--- 水平線標記", "\u200b--- 水平線標記"),
    ("~~刪除線~~ 標記", "\u200b~~刪除線~~ 標記"),
    ("混合測試：<path> 和 ... 和 ---", "混合測試：＜path＞ 和 \u200b... 和 \u200b---"),
]
```

---

## 📤 輸出規格 (Output Spec)

| 輸入模式 | 輸出轉換 | 目的 |
|---------|---------|------|
| `<` `>` | `＜` `＞` | 核心修復：防止被 HTML 解析器吞噬 |
| 行首 `...` | `\u200b...` | 防誤觸省略號語法 |
| 行首 `---` | `\u200b---` | 防誤觸水平線語法 |
| 行首 `~~` | `\u200b~~` | 防誤觸刪除線/代碼塊語法 |

---

## ✅ 驗收條件 (Acceptance Criteria)

1. **功能性**：
   - [ ] 所有 8 組測試向量通過
   - [ ] 空字串、`None` 安全返回
   - [ ] 非 ASCII 字元（中文、日文、Emoji）保持不變
   - [ ] 連續多行獨立處理（每行行首單獨判定）

2. **品質門檻**：
   - [ ] `pytest test_validator.py -v` 全綠（10/10 測試通過）
   - [ ] 無外部依賴（僅 `re` 標準庫）
   - [ ] 單一檔案 `validator.py` ≤ 100 行
   - [ ] 類型註解完整，`mypy --strict` 通過

3. **整合就緒**：
   - [ ] `SKILL.md` 符合 Buzz Native Skill v1.0 規範
   - [ ] `argument-hint`：無（純函數，無 CLI 參數）
   - [ ] `user-invocable: false`（內部工具，不直接暴露給用戶）

---

## 🔧 實作現況

**已完成**：
- ✅ `skills/comm-quality-guard/validator.py` - 核心實作（64 行）
- ✅ `skills/comm-quality-guard/test_validator.py` - 10 組測試用例
- ✅ `skills/comm-quality-guard/SKILL.md` - 技能清單

**可直接投入生產**，無需後台 Antigravity 編譯。

---

## antigravity_handoff

```antigravity_handoff
[MODULE]: comm-quality-guard
[MVP_TARGET]: 消除前端 React 解析器誤判 <...> 為 HTML 標籤導致的食字問題
[INPUT_SPEC]: sanitize_message(text: str) -> str | 測試向量見上表 8 組
[OUTPUT_SPEC]: 角括號轉全形＜＞、行首特殊標點前加零寬空格\u200b保護
[ACCEPTANCE]: pytest 10/10 通過、無外部依賴、單檔≤100行、mypy --strict 通過
```
