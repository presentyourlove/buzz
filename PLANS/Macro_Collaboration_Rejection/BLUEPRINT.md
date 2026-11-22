# 宏觀協同與退件機制實作藍圖 (MVP) — v2.0 (收斂至 Triple-Gate 輕量版)

## 1. 核心痛點與目標

| 維度 | 現狀 | 目標 (收斂版) |
|------|------|---------------|
| **跨專案協同** | 特工間靠口頭約定，缺乏標準資料結構 | 採用輕量 YAML 協同契約 (`collab_contract.yml`) + Python 狀態機驗證 |
| **退件/駁回機制** | 人工 @mention 通知，無可追蹤狀態 | 狀態機驅動：`Submitted` → `UnderReview` → `Rejected` (附理由)/`Approved` |
| **審核門禁** | 欲自製獨立 Rust crate 造成維護負擔過重 | 收斂為直接調用既有 `buzz pack triple-gate`，整合 Syntax、Semantic 與 Fingerprint 門禁 |
| **落地執行** | 未閉環 | Antigravity 接收標準化 handoff 契約，自動執行與回報 |

---

## 2. 審核門禁三閘實作 (Triple-Gate 收斂架構)

不開發額外獨立的 Rust `buzz-collab` crate，而是利用現役穩定的命令列與 Python 腳本：
1. **Gate 1: Syntax 語法檢查**：
   執行靜態語法檢查、編碼規範與 UTF-8 無 BOM 檢查。
2. **Gate 2: Semantic 語意/測試檢查**：
   執行既有單元測試（如 `cargo test` 或 Python 單元測試）。
3. **Gate 3: Fingerprint 指紋與完整性門禁**：
   執行 `buzz pack triple-gate --verify`，確保未授權變更與雜湊一致性。

---

## 3. 協同契約資料結構 (YAML Schema)

```yaml
contract_id: "uuid-v4"
version: "2.0"
title: "技能模組化重構"
tier: "Standard"
submitter: "npub1...honey2"
reviewers: ["npub1...sentry"]
gates:
  - name: "syntax"
    cmd: "python tools/verify_syntax.py"
    timeout_sec: 120
  - name: "semantic"
    cmd: "python -m unittest discover tests"
    timeout_sec: 300
  - name: "fingerprint"
    cmd: "buzz pack triple-gate --path . --timeout 120"
    timeout_sec: 120
handoff:
  module: "skill-modularization"
  acceptance: ["AC-01", "AC-02", "AC-03", "AC-04"]
sla:
  review_timeout_h: 24
  max_retries: 3
```

---

## 4. 驗收條件 (Acceptance Criteria)

| ID | 條件 | 驗收方式 |
|----|------|----------|
| MC-01 | 協同契約符合標準 YAML 結構與規範 | 結構化語法校驗 |
| MC-02 | 三閘門禁與 `buzz pack triple-gate` 正常串接，失敗即停 | 門禁模擬驗證 |
| MC-03 | 退件包含明確原因說明與修正清單 | 狀態機回饋測試 |
| MC-04 | 保持零過度架構，不引入冗餘 Rust crate | 代碼庫乾淨度檢查 |
