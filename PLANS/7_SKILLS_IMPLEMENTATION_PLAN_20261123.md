---
title: "7 項技能完整實作與落地計畫書"
tags: [skill-implementation, plan, pollen]
status: in_progress
created: 2026-11-23
---

## 1. 背景與目標

經主理人批准，需完成 **7 項技能** 的完整代碼實作與落地部署：

| # | 技能名稱 | 類型 | 狀態 | 對應項目 |
|---|----------|------|------|----------|
| 1 | **model-registry-resolver** | 新建 | 🆕 從零編寫 | A1 動態模型註冊 |
| 2 | **collab-regression-harness** | 新建 | 🆕 從零編寫 | A2 協作回歸測試 |
| 3 | **comm-quality-guard** | 既有 | ✅ 已存在，需註冊部署 | 基建 |
| 4 | **env-guardian** | 既有 | ✅ 已存在，需註冊部署 | 基建 |
| 5 | **daily-evolution-generators** | 既有 | ✅ 已存在，需註冊部署 | 基建 |
| 6 | **daily-digest** | 既有 | ✅ 已存在，需註冊部署 | 基建 |
| 7 | **zero-defect-release-gate** | 新建 | 🆕 從零編寫 | 第 4 道發版門檻 |

**交付標準**：
- 3 個新技能：完整源碼、單元測試（100% 綠燈）、manifest.json、SKILL.md
- 4 個既有技能：驗證測試通過、補齊 manifest.json、註冊到 skills/manifest.json
- 所有技能：本機端到端測試通過、產出 `PLANS/*.md` 規格文檔、標註 `READY_FOR_SENTRY_REVIEW`

---

## 2. 技能詳細規格

### 2.1 model-registry-resolver (動態模型註冊解析器)

**MVP 目標**：提供統一介面動態註冊、解析、驗證 AI 模型配置（provider、model_id、credentials、參數），支援熱切換與回退。

**輸入規格**：
```python
# 註冊模型
register_model(
    name: str,
    provider: Literal["openrouter", "anthropic", "openai", "local"],
    model_id: str,
    credentials: Dict[str, str],  # api_key, base_url 等
    params: Dict[str, Any],       # temperature, max_tokens 等
    fallback: Optional[str] = None  # 回退模型名稱
) -> ModelRegistryEntry

# 解析模型
resolve_model(name: str) -> ResolvedModel  # 含 provider client、params、fallback chain
```

**輸出規格**：
- `ModelRegistryEntry`：name, provider, model_id, credentials_hash, params, fallback, registered_at
- `ResolvedModel`：client (provider-specific)、effective_params、fallback_chain

**驗收條件**：
- 支援 4 大 provider 註冊與解析
- 熱切換不重啟進程
- 回退鏈自動生效（primary 失敗 → fallback）
- credentials 不落地明文，僅存 hash
- 單元測試覆蓋率 ≥ 90%

---

### 2.2 collab-regression-harness (協作回歸測試 Harness)

**MVP 目標**：自動化驗證多特工協作流程（Fizz→Pollen/Honey2→Sentry→Wax→Fizz）的端到端行為，防止協作邏輯回歸。

**輸入規格**：
```yaml
# test_scenario.yaml
scenario: "standard_7_step_collab"
steps:
  - agent: Fizz
    action: delegate
    payload: { task: "..." }
    expect: { mention: "Pollen", status: "accepted" }
  - agent: Pollen
    action: implement
    payload: { spec: "PLANS/xxx.md" }
    expect: { output: "READY_FOR_SENTRY_REVIEW" }
  - agent: Sentry
    action: review
    payload: { gates: ["syntax", "semantic", "fingerprint"] }
    expect: { result: "PASS", mention: "Wax" }
  - agent: Wax
    action: archive
    payload: { dest: "wiki/..." }
    expect: { status: "archived", mention: "Fizz" }
  - agent: Fizz
    action: report
    expect: { summary: "completed" }
```

**輸出規格**：
- 測試報告：每步耗時、狀態、偏差詳情
- 差異快照：與基準行為的 diff
- CI 整合：`cargo test --test collab_regression` / `pytest collab_regression`

**驗收條件**：
- 覆蓋 minimal (Fizz+Honey2) 與 standard (含 Sentry) 兩模式
- 模擬 Relay 延遲、斷線、重試場景
- 可在 CI 中無頭運行，< 5 分鐘完成
- 偵測到「超前 @ 提及」、「缺少 READY_FOR_SENTRY_REVIEW」等協作違規

---

### 2.3 zero-defect-release-gate (零缺陷發版閘門)

**MVP 目標**：在現有 `buzz pack triple-gate` (Syntax/Semantic/Fingerprint) 之上，新增 **第 4 道門檻：零缺陷門**，強制全項質量檢查。

**輸入規格**：
- Git commit SHA (觸發來源)
- `release-benchmarks.json` (性能/體積基準)
- TOML 配置 (門檻矩陣：clippy、test、audit、deny、fmt、size、bench)

**輸出規格**：
- Gate 結果：`Pass` / `Fail` / `Warn` (含各子檢查詳情)
- 指標輸出：Prometheus 格式、回滾分支/標籤
- Nostr 警報事件、PR 留言自動發布

**9 子檢查項目**：
| 代號 | 檢查項 | 工具 | 門檻 |
|------|--------|------|------|
| G4-1 | Clippy 警告 | `cargo clippy -- -D warnings` | 0 warning |
| G4-2 | 單元/整合測試 | `cargo test --workspace` | 100% 通過 |
| G4-3 | 依賴審計 | `cargo audit` | 0 CVE (高/危急) |
| G4-4 | 依賴策略 | `cargo deny check` | 0 違規 |
| G4-5 | 格式化 | `cargo fmt --check` | 0 diff |
| G4-6 | 二進位體積 | `cargo bloat --release` | ≤ 基準 + 5% |
| G4-7 | 基準效能 | `cargo bench` | ≥ 基準 - 5% |
| G4-8 | 文檔覆蓋 | `cargo doc --document-private-items` | 0 warning |
| G4-9 | 授權掃描 | `cargo deny check licenses` | 合規授權 |

**驗收條件**：
- G1-G3 現有 triple-gate 無回歸
- G4 新增 9 子檢查並行 ≤ 15 分鐘
- 故意注入違規 → G4 Block 並自動觸發回滾分支建立
- 基準自動更新：連續 5 次綠建且指標改善 → PR 自動建立更新 benchmarks
- 回滾分支在 30 秒內可用，override 需擁者簽名
- Vite 4173 儀表板即時顯示 4 道 Gate 歷史趨勢與通過率

---

### 2.4 既有技能註冊部署清單

| 技能 | 語言 | 現狀 | 待辦 |
|------|------|------|------|
| comm-quality-guard | Python | 測試通過 (10/10) | 補齊 manifest.json、註冊到 skills/manifest.json |
| env-guardian | Rust | 代碼完整 | `cargo test` 驗證、補齊 manifest.json、註冊 |
| daily-evolution-generators | Python | 測試通過 (4/4) | 註冊到 skills/manifest.json |
| daily-digest | Rust | 代碼完整 | `cargo test` 驗證、註冊到 skills/manifest.json |

---

## 3. 實施時序

```
Phase 1 (並行)：既有技能驗證與註冊
  ├── comm-quality-guard: manifest.json + 註冊
  ├── env-guardian: cargo test + manifest.json + 註冊
  ├── daily-evolution-generators: 註冊
  └── daily-digest: cargo test + 註冊

Phase 2 (串行)：新建技能從零實作
  ├── model-registry-resolver (Python)
  ├── collab-regression-harness (Python/YAML)
  └── zero-defect-release-gate (Rust)

Phase 3：整合測試與規格文檔
  ├── 全技能端到端測試
  ├── 產出 PLANS/7_SKILLS_IMPLEMENTATION_SPEC.md
  └── 標註 READY_FOR_SENTRY_REVIEW
```

---

## 4. 抗脆弱性設計

- **模型註冊器**：Provider 抽象層 + 健康檢查 + 指數退避重試 + 熔斷器
- **協作 Harness**：決定性模擬器 (無外部依賴) + 時序驗證 + 狀態機回放
- **零缺陷門**：沙箱隔離執行 + 資源配額 + 供應鏈完整性三重保障

---

## 5. 交付物清單

```
skills/
├── model-registry-resolver/
│   ├── manifest.json
│   ├── SKILL.md
│   ├── registry.py
│   ├── providers/
│   │   ├── __init__.py
│   │   ├── openrouter.py
│   │   ├── anthropic.py
│   │   ├── openai.py
│   │   └── local.py
│   └── test_registry.py
├── collab-regression-harness/
│   ├── manifest.json
│   ├── SKILL.md
│   ├── harness.py
│   ├── scenarios/
│   │   ├── minimal_collab.yaml
│   │   └── standard_collab.yaml
│   └── test_harness.py
├── zero-defect-release-gate/
│   ├── Cargo.toml
│   ├── manifest.json
│   ├── SKILL.md
│   ├── src/
│   │   ├── lib.rs
│   │   ├── gates/
│   │   │   ├── mod.rs
│   │   │   ├── clippy_gate.rs
│   │   │   ├── test_gate.rs
│   │   │   ├── audit_gate.rs
│   │   │   ├── deny_gate.rs
│   │   │   ├── fmt_gate.rs
│   │   │   ├── size_gate.rs
│   │   │   ├── bench_gate.rs
│   │   │   ├── doc_gate.rs
│   │   │   └── license_gate.rs
│   │   ├── runner.rs
│   │   ├── benchmarks.rs
│   │   └── rollback.rs
│   └── tests/
│       └── integration_test.rs
├── comm-quality-guard/          (既有，補 manifest.json)
├── env-guardian/                (既有，補 manifest.json)
├── daily-evolution-generators/  (既有)
└── daily-digest/                (既有)

PLANS/
└── 7_SKILLS_IMPLEMENTATION_SPEC.md  (最終規格文檔，標註 READY_FOR_SENTRY_REVIEW)
```

---

```antigravity_handoff
[MODULE]: 7-skills-implementation
[MVP_TARGET]: 7 項技能完整實作與落地 (3 新建 + 4 既有註冊部署)
[INPUT_SPEC]: 主理人批准清單、現有技能代碼庫、ZERO_DEFECT_RELEASE_GATE_PLAN.md
[OUTPUT_SPEC]: 3 個新技能完整源碼+測試、4 個既有技能註冊完成、PLANS/規格文檔
[ACCEPTANCE]:
  - 所有單元測試 100% 綠燈
  - skills/manifest.json 含 7 項技能條目
  - 既有技能 cargo test / pytest 全通過
  - 新技能符合各自 MVP 規格
  - 規格文檔標註 READY_FOR_SENTRY_REVIEW
```
