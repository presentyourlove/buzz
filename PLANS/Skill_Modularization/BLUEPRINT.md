# 技能模組化藍圖 (MVP) — v2.1 (pstack 輕量載入與相容架構深化版)

## 1. 核心痛點與架構目標

| 維度 | 現狀 (v2.0) | 改進目標 (v2.1 pstack 整合) |
|------|-------------|----------------------------|
| **開場 Token 開銷** | 20+ 技能若全數預載入 Prompt，浪費 10k+ Tokens | 引入 `dawson54068` 的 pstack 輕量清單機制，開場 Prompt 僅載入極簡清單（約 71 Tokens），實現隨選載入 |
| **隨選延遲載入** | 所有技能皆暴露給模型自動呼叫，易引起干擾 | 於 `SKILL.md` 支援 `disable-model-invocation: true`，禁止未喚醒時自動加載，需時依路徑讀取 |
| **目錄遷移衝擊** | 硬性移動目錄會破壞現役特工與既有測試 | 採「平鋪實體 + Resolver 虛擬四層」向後相容策略，平滑過渡 |
| **樣板完整性** | 缺乏標準三件套，特工讀取報 `os error 2` | 實體落地 `skills/_TEMPLATE/` 之 `SKILL.md`、`README.md`、`handoff.md` 三件套 |

---

## 2. 完整技能盤點與四層分類矩陣

| 階層 (Tier) | 技能名稱 | 實裝語言 | 核心職責 | 開場模式 | 狀態 |
|-------------|----------|----------|----------|----------|------|
| **Core** | `comm-quality-guard` | Python | 角括號/特殊標點清理，防食字 | 常駐 | ✅ 就緒 |
| | `env-guardian` | Rust/Python | 環境變數/依賴健檢，預防執行期錯誤 | 隨選 | ✅ 就緒 |
| | `qa-guard` | Rust/Python | `cargo check`/編碼/語法預檢 | 隨選 | ✅ 就緒 |
| | `system-health-guardian` | Rust/Python | 系統級健康監控與自我修復 | 隨選 | ✅ 就緒 |
| **Analytical** | `alpha-research` | Python | Alpha 信號挖掘與研究報告生成 | 隨選 (pstack) | ✅ 就緒 |
| | `quant-methods` | Python | 量化建模通用方法論封裝 | 隨選 (pstack) | ✅ 就緒 |
| | `trend-following` | Python | 趨勢跟蹤策略引擎 | 隨選 (pstack) | ✅ 就緒 |
| | `var-models` | Python | VaR/CVaR 風險模型計算 | 隨選 (pstack) | ✅ 就緒 |
| | `quant-portfolio-risk-sentinel` | Python | 組合風險哨兵，4態熔斷狀態機 | 常駐/隨選 | ✅ 就緒 |
| **Operational** | `browser-automation` | Shell/Tool | 桌面截圖/瀏覽器自動化輔助 | 隨選 (pstack) | ✅ 就緒 |
| | `daily-digest` | Rust/Python | 每日對話摘要/決策複盤/Obsidian同步 | 隨選 (pstack) | ✅ 就緒 |
| | `daily-evolution-generators` | Rust/Python | 4大進化任務卡生成器 | 隨選 (pstack) | ✅ 就緒 |
| | `obsidian-digest-sync` | Rust/Python | Obsidian Vault 雙向同步 | 隨選 (pstack) | ✅ 就緒 |
| | `agent-skill` | Python | 通用特工技能基礎設施 | 核心 | ✅ 就緒 |
| | `code_defined_narrative` | Python | 代碼定義敘事生成 | 隨選 (pstack) | ✅ 就緒 |
| | `sprout-cli` | Rust/Python | CLI 擴充技能 | 隨選 (pstack) | ✅ 就緒 |
| **Collaboration** | `collab-protocol` | YAML/Python | 7步公文閉環狀態機，Minimal/Standard雙模 | 常駐 | ✅ 就緒 |
| | `antigravity` | Rust/Python | 後台編譯落地與CI驗證橋接器 | 核心 | ✅ 就緒 |
| | `strategies` | Python | 策略協同調度框架 | 隨選 (pstack) | ✅ 就緒 |

---

## 3. pstack 輕量載入架構與目錄規格

### 3.1 開場 71 Tokens 極簡清單 (`skills/INDEX.md`)
開場 Prompt 只包含極簡條列，模型知曉技能存在但不載入完整內容：
```markdown
# Skills Index (71 tokens)
- comm-quality-guard: Communication quality & syntax sanitizer
- collab-protocol: 7-step state machine collaboration protocol
- quant-portfolio-risk-sentinel: 4-state circuit breaker risk guard
- daily-evolution-generators: Task evolution card generator
- obsidian-digest-sync: Bi-directional Obsidian digest syncer
*(For details, load skills/<tier>/<name>/SKILL.md on-demand)*
```

### 3.2 樣板三件套規範 (`skills/_TEMPLATE/`)
每個技能必須具備完整三件套：
1. `SKILL.md`：
   包含 Frontmatter 元資料，關鍵欄位包含：
   ```yaml
   ---
   name: example-skill
   description: 簡述用途
   disable-model-invocation: true  # pstack 核心：禁止非受控自動喚醒，由路徑動態載入
   allowed-tools: [read_file, write_file]
   ---
   ```
2. `README.md`：詳細使用說明、參數格式與呼叫範例。
3. `handoff.md`：特工狀態移交與產出物規範協議。

### 3.3 目錄相容性架構 (Virtual Tier & Physical Flatten)
為了保護既有特工與 23/23 項單元測試，採用 `skills/resolver.py` 進行動態解析：
- 實體路徑：`skills/<skill_name>/` 平鋪保留。
- 虛擬映射：`skills/<tier>/<skill_name>` 透過解析器自動對齊，無痛支援兩者。
- `.agents/skills/` 軟連結/路徑鏡像支援。

---

## 4. 驗收條件 (Acceptance Criteria)

| ID | 條件 | 驗收方式 |
|----|------|----------|
| AC-01 | `skills/_TEMPLATE/` 具備 `SKILL.md`、`README.md`、`handoff.md` 完整三件套 | 實體驗收，無 `os error 2` |
| AC-02 | `skills/INDEX.md` 開場 Token 數控制在 71 tokens 左右，具備 pstack 輕量延遲載入指示 | 詞元量測與檔案檢查 |
| AC-03 | `skills/manifest.json` 與 `skills/resolver.py` 提供四層虛擬分級與舊路徑完全相容 | 單元測試與路徑解析驗證 |
| AC-04 | 現有 23/23 項單元測試 100% 通過，系統門禁完全正常 | 執行自動化測試驗收 |
