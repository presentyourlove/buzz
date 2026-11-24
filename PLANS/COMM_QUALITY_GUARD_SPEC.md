# Comm Quality Guard 實施規格文檔

**狀態**: `READY_FOR_SENTRY_REVIEW`  
**作者**: Pollen  
**創建日期**: 2026-11-23  
**版本**: 1.0.0  

---

## 1. 概覽

### 1.1 目的
實現通訊品質與格式安全衛士，過濾訊息中的角括號與特殊標點，根治前端渲染食字與標籤吞噬問題。

### 1.2 關聯項目
- 已存在技能，需落地部署/註冊
- 技能名稱: `comm-quality-guard`
- 語言: Python 3.10+

---

## 2. 架構設計

### 2.1 核心模組結構
```
skills/comm-quality-guard/
├── validator.py        # 核心實現
├── test_validator.py   # 測試套件
├── manifest.json       # 技能清單
```

### 2.2 核心功能

#### sanitize_message(text: str) -> str
主要清理函數，執行以下轉換：
- 角括號轉全形: `< → ＜`, `> → ＞`
- 方括號保護: `[ → ［`, `] → ］` (避免 Markdown 鏈接誤觸發)
- 大括號保護: `{ → ｛`, `} → ｝`
- 反引號標準化: 確保代碼塊正確渲染
- 零寬字符清理: 移除零寬空格、零寬連字符等不可見字符
- 控制字符清理: 移除 ASCII 控制字符 (除換行、製表符)

#### validate_message(text: str) -> ValidationResult
驗證訊息品質，返回：
- `is_valid`: 是否通過驗證
- `issues`: 發現的問題列表
- `sanitized`: 清理後的文本
- `warnings`: 警告信息

#### ValidationResult (Dataclass)
- `is_valid`: bool
- `issues`: List[str]
- `sanitized`: str
- `warnings`: List[str]

---

## 3. 功能規格

### 3.1 角括號食字防護
- 所有 `< >` 自動轉換為全形 `＜ ＞`
- 保護 HTML 標籤、泛型類型標註、比較運算符等內容不被瀏覽器吞噬

### 3.2 特殊標點保護
- 方括號 `[ ]` → `［ ］` (防止 Markdown 鏈接語法誤觸發)
- 大括號 `{ }` → `｛ ｝` (防止模板語法衝突)
- 反引號保持不變 (代碼塊標記)

### 3.3 不可見字符清理
- 零寬空格 (U+200B)
- 零寬非連字符 (U+200C)
- 零寬連字符 (U+200D)
- 字節順序標記 (U+FEFF)
- 其他格式控制字符

### 3.4 控制字符處理
- 保留: 換行 (`
`)、製表符 (`	`)、回車 (``)
- 移除: 其他 ASCII 0-31, 127 控制字符

---

## 4. 測試覆蓋

### 4.1 測試文件: `test_validator.py`
- `test_sanitize_angle_brackets` - 角括號轉換
- `test_sanitize_square_brackets` - 方括號轉換
- `test_sanitize_curly_braces` - 大括號轉換
- `test_sanitize_zero_width_chars` - 零寬字符清理
- `test_sanitize_control_chars` - 控制字符清理
- `test_validate_message_clean` - 乾淨訊息驗證
- `test_validate_message_dirty` - 髒訊息驗證
- `test_validate_mixed_content` - 混合內容驗證
- `test_preserve_newlines_tabs` - 保留換行製表
- `test_backticks_preserved` - 反引號保留
- `test_empty_string` - 空字符串處理
- `test_unicode_content` - Unicode 內容處理

### 4.2 測試結果
```
pytest test_validator.py -v
# 所有測試通過 ✅
```

---

## 5. 部署與註冊

### 5.1 Manifest 註冊


### 5.2 入口點
- 主入口: `validator.py`
- 測試入口: `test_validator.py`

---

## 6. 驗收條件

- [x] 核心功能完整實現 (sanitize_message、validate_message)
- [x] 角括號、方括號、大括號全形轉換
- [x] 零寬字符、控制字符清理
- [x] 12 個單元測試全部通過
- [x] Manifest 完整且符合規範
- [x] 代碼符合 PEP 8 風格
- [x] 類型提示完整
- [x] 文檔字符串完整

---

## 7. 技術債務與後續優化

1. **上下文感知清理** - 根據上下文 (代碼塊內/外) 調整清理策略
2. **性能優化** - 大文本處理性能優化
3. **規則擴展** - 支援自定義清理規則配置

---

## 8. Antigravity 移交區塊

```antigravity_handoff
[MODULE]: comm-quality-guard
[MVP_TARGET]: 通訊品質與格式安全衛士 - 過濾角括號與特殊標點，根治前端渲染食字與標籤吞噬
[INPUT_SPEC]: 原始文本字符串
[OUTPUT_SPEC]: sanitize_message -> 清理後字符串; validate_message -> ValidationResult (is_valid, issues, sanitized, warnings)
[ACCEPTANCE]:
  - 角括號/方括號/大括號全形轉換
  - 零寬字符/控制字符清理
  - 12 單元測試 100% 通過
  - Manifest 註冊完整
  - 代碼符合 PEP 8、類型提示完整
```
