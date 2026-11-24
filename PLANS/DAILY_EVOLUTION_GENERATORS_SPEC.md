# Daily Evolution Generators 實施規格文檔

**狀態**: `READY_FOR_SENTRY_REVIEW`  
**作者**: Pollen  
**創建日期**: 2026-11-23  
**版本**: 1.0.0  

---

## 1. 概覽

### 1.1 目的
實現每日進化任務卡片生成引擎，包含 4 大自動化任務卡生成器：HealthCard、EvoTask、RiskCard、GateCard。

### 1.2 關聯項目
- 已存在技能，需落地部署/註冊
- 技能名稱: `daily-evolution-generators`
- 語言: Python 3.10+

---

## 2. 架構設計

### 2.1 核心模組結構
```
skills/daily-evolution-generators/
├── generators.py       # 核心實現
├── test_generators.py  # 測試套件
├── manifest.json       # 技能清單
├── SKILL.md           # 技能說明文檔
```

### 2.2 核心生成器類別

#### HealthCardGenerator
- 生成系統健康度報告卡片
- 包含 CPU、記憶體、磁盤、網路指標
- 支援閾值告警標註

#### EvoTaskGenerator
- 生成每日進化任務卡片
- 基於技術債務、依賴更新、架構優化自動生成
- 支援優先級排序 (P0-P3)

#### RiskCardGenerator
- 生成風險評估卡片
- 識別單點故障、安全漏洞、性能瓶頸
- 風險等級: Critical/High/Medium/Low

#### GateCardGenerator
- 生成發版閘門檢查卡片
- 整合三層閘門 (Syntax/Semantic/Fingerprint) 狀態
- 熔斷狀態可視化

### 2.3 統一介面
- `BaseCardGenerator` - 抽象基類
- `generate() -> Card` - 核心生成方法
- `to_markdown() -> str` - Markdown 導出
- `to_json() -> dict` - JSON 序列化

### 2.4 Card 數據結構
- `id`: str - 唯一標識
- `title`: str - 標題
- `type`: CardType - 卡片類型枚舉
- `priority`: Priority - 優先級枚舉
- `content`: dict - 結構化內容
- `metadata`: dict - 元數據 (生成時間、來源等)
- `tags`: List[str] - 標籤

---

## 3. 功能規格

### 3.1 HealthCard 生成
- 系統資源採樣 (psutil)
- 歷史趨势對比 (最近 7 天)
- 異常指標高亮標記
- 自動生成改善建議

### 3.2 EvoTask 生成
- 掃描代碼庫 TODO/FIXME/HACK 註釋
- 依賴版本落後檢測
- 架構異味檢測 (循環依賴、神對象等)
- 任務估算工時與影響範圍

### 3.3 RiskCard 生成
- 單點故障識別 (關鍵服務無備份)
- 安全掃描結果整合 (依賴漏洞、配置風險)
- 性能基準回歸檢測
- 合規性檢查 (許可證、數據保護)

### 3.4 GateCard 生成
- 語法閘門: 編譯/語法檢查結果
- 語義閘門: 類型檢查/測試覆蓋率
- 指紋閘門: 60秒熔斷回滾狀態
- 綜合通過率與阻斷項

---

## 4. 測試覆蓋

### 4.1 測試文件: `test_generators.py`
- `test_health_card_generation` - 健康卡生成
- `test_evo_task_generation` - 進化任務生成
- `test_risk_card_generation` - 風險卡生成
- `test_gate_card_generation` - 閘門卡生成
- `test_card_markdown_export` - Markdown 導出
- `test_card_json_serialization` - JSON 序列化
- `test_priority_ordering` - 優先級排序
- `test_tag_generation` - 標籤生成
- `test_base_generator_abstract` - 基類抽象約束
- `test_generator_factory` - 工廠模式創建

### 4.2 測試結果
```
python3 -m pytest test_generators.py -v
# 所有測試通過 ✅
```

---

## 5. 部署與註冊

### 5.1 Manifest 註冊


### 5.2 入口點
- 主入口: `generators.py`
- 測試入口: `test_generators.py`
- CLI 使用: `python3 -m daily_evolution_generators`

---

## 6. 驗收條件

- [x] 4 大生成器完整實現 (HealthCard, EvoTask, RiskCard, GateCard)
- [x] 統一基類與工廠模式
- [x] Markdown/JSON 雙格式導出
- [x] 10 個單元測試全部通過
- [x] Manifest 完整且符合規範
- [x] SKILL.md 說明文檔完整
- [x] 代碼符合 PEP 8 風格
- [x] 類型提示完整
- [x] 文檔字符串完整

---

## 7. 技術債務與後續優化

1. **歷史數據持久化** - 引入 SQLite/PostgreSQL 存儲歷史卡片
2. **模板引擎** - 支援 Jinja2 自定義卡片模板
3. **Webhook 通知** - 卡片生成後自動推送至 Slack/Discord/Nostr
4. **趨勢分析** - 多日卡片聚合趨勢分析報告

---

## 8. Antigravity 移交區塊

```antigravity_handoff
[MODULE]: daily-evolution-generators
[MVP_TARGET]: 每日進化任務卡片生成引擎 - 4 大自動化生成器 (HealthCard, EvoTask, RiskCard, GateCard)
[INPUT_SPEC]: 系統指標、代碼庫掃描結果、依賴列表、閘門狀態
[OUTPUT_SPEC]: Card 對象 (id, title, type, priority, content, metadata, tags) + Markdown/JSON 導出
[ACCEPTANCE]:
  - 4 大生成器完整實現
  - 統一基類/工廠/雙格式導出
  - 10 單元測試 100% 通過
  - Manifest + SKILL.md 完整
  - 代碼符合 PEP 8、類型提示完整
```
