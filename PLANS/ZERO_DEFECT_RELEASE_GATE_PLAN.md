---
title: "Zero-Defect Release Gate 技能計畫書"
tags: [release-gate, quality-gate, ci-cd, skill-candidate]
status: draft
created: 2026-11-22
---

## 1. MVP 目標
在 `buzz pack triple-gate` (Syntax/Semantic/Fingerprint) 之上，新增 **第 4 道門檻：零缺陷門 (Zero-Defect Gate)** —— 執行完整測試套件、靜態分析、依賴掃描、二進位體積/啟動基準，全部通過才允許發版。失敗自動熔斷並回滾到上一可發版 commit。

## 2. 門檻矩陣 (4-Gate Pipeline)
| Gate | 名稱 | 執行器 | 通過條件 | 失敗動作 | 超時 |
|------|------|--------|----------|----------|------|
| G1 | Syntax | `cargo check --all-targets --workspace` | 0 errors | Block + 噴錯 | 120s |
| G2 | Semantic | `cargo test --workspace -- --test-threads=4` | 0 failed, 0 ignored (除 `ignore` 標記) | Block + 測試報告 | 600s |
| G3 | Fingerprint | `buzz pack fingerprint --verify` | 二進位指紋與 `release-manifest.json` 一致 | Block + 差異報告 | 60s |
| **G4** | **Zero-Defect** | 見下文 | **全部通過** | **熔斷回滾** | **900s** |

### G4 子檢查項 (並行執行，全綠才過)
| 子檢查 | 工具/命令 | 門檻值 | 失敗處理 |
|--------|-----------|--------|----------|
| Clippy | `cargo clippy --workspace -- -D warnings` | 0 warnings | Block |
| Fmt | `cargo fmt --check --workspace` | 0 diff | Block |
| Audit | `cargo audit --deny warnings` | 0 vulnerabilities (CVSS ≥ 7) | Block |
| Deny | `cargo deny check` | 0 bans/licenses violations | Block |
| Size | `cargo bloat --release --crates buzz-cli,buzz-relay` | 總體積 ≤ 120% 基準 | Warn (不阻斷) |
| Bench | `cargo bench --bench startup` | P99 啟動 ≤ 1.5x 基準 | Warn |
| Mobile | `just mobile-check` (Dart analyze + fmt) | 0 issues | Block |
| Desktop | `cd desktop && pnpm check:types` | 0 TS errors | Block |
| Web | `cd web && pnpm lint` | 0 errors | Block |

## 3. 基準管理
- 基準值儲存於 `release-benchmarks.json` (Git 追蹤)：
  ```json
  {
    "binary_size_bytes": { "buzz-cli": 12451840, "buzz-relay": 18923520 },
    "startup_p99_ms": { "buzz-cli": 85, "buzz-relay": 1200 },
    "test_count": 1247,
    "updated_at": "2026-11-22T06:26:00Z",
    "updated_by": "zero-defect-gate"
  }
  ```
- 基準自動更新策略：`main` 分支連續 5 次成功發版且指標改善 → 自動提升基準 (PR 自動建立)

## 4. 熔斷與回滾機制
- **觸發條件**：G4 任一 **Block** 級檢查失敗
- **自動動作**：
  1. 標記當前 commit `release-blocked=true` (Git tag `blocked/<sha>`)
  2. `git revert --no-commit <blocked-sha>..HEAD` 產生回滾暫存
  3. 推送 `refs/heads/release/rollback/<timestamp>` 分支
  4. 發送 Nostr 事件 Kind 39999 (Release Gate Alert) 至 `#releases` 頻道
  5. 在 PR/Commit 留言連結回滾分支與完整失敗報告
- **人工覆蓋**：`buzz gate override --gate G4 --reason "..." --approver @owner` (需擁者簽名)

## 5. 配置模板 (TOML)
```toml
[gate]
name = "zero-defect-release-gate"
version = "0.1.0"
enabled = true

[gate.g1_syntax]
command = "cargo check --all-targets --workspace"
timeout_secs = 120

[gate.g2_semantic]
command = "cargo test --workspace -- --test-threads=4"
timeout_secs = 600

[gate.g3_fingerprint]
command = "buzz pack fingerprint --verify"
timeout_secs = 60

[gate.g4_zero_defect]
parallel = true
timeout_secs = 900
checks = [
  { name = "clippy", cmd = "cargo clippy --workspace -- -D warnings", level = "block" },
  { name = "fmt", cmd = "cargo fmt --check --workspace", level = "block" },
  { name = "audit", cmd = "cargo audit --deny warnings", level = "block" },
  { name = "deny", cmd = "cargo deny check", level = "block" },
  { name = "size", cmd = "cargo bloat --release --crates buzz-cli,buzz-relay", level = "warn", threshold = "1.2x" },
  { name = "bench", cmd = "cargo bench --bench startup", level = "warn", threshold = "1.5x" },
  { name = "mobile", cmd = "just mobile-check", level = "block" },
  { name = "desktop", cmd = "cd desktop && pnpm check:types", level = "block" },
  { name = "web", cmd = "cd web && pnpm lint", level = "block" }
]

[rollback]
auto = true
tag_prefix = "blocked/"
notify_channel = "#releases"
require_owner_override = true

[benchmarks]
file = "release-benchmarks.json"
auto_update = { enabled = true, min_successive = 5, improvement_required = true }
```

## 6. 可觀測性
- 指標：`gate_duration_seconds_bucket{gate="G1|G2|G3|G4", check}`, `gate_result_total{gate, result="pass|fail|warn"}`, `rollback_triggered_total`
- 日誌：每 Gate 結構化 JSON，含 `commit_sha`, `gate`, `check`, `duration_ms`, `status`, `output_tail`
- 儀表板：Vite 4173 新增「Release Gates」面板，顯示最近 20 次各 Gate 耗時趨勢與通過率

## 7. 安全邊界
- **執行隔離**：每 Gate 在獨立 Docker 容器 (或 `buzz-acp` 沙箱) 執行，無網路、唯讀源碼掛載、tmpfs 工作目錄
- **資源配額**：CPU 4 cores、RAM 8GB、Disk 10GB、Wall-time 依 Gate 超時
- **供應鏈完整性**：`cargo audit` + `cargo deny` + 指紋驗證 三重保障
- **權限最小化**：Gate Runner 僅擁有 `repo:read`、`checks:write`、標籤推送權限

---

```antigravity_handoff
[MODULE]: zero-defect-release-gate
[MVP_TARGET]: 第 4 道發版門檻 —— 在 triple-gate 之上強制全項質量檢查，失敗自動熔斷回滾，基準化性能/體積守護
[INPUT_SPEC]: Git commit SHA (觸發)、release-benchmarks.json (基準)、TOML 配置 (門檻矩陣)
[OUTPUT_SPEC]: Gate 結果 (Pass/Fail/Warn)、指標 (Prometheus)、回滾分支/標籤、Nostr 警報事件、PR 留言
[ACCEPTANCE]:
  - G1-G3 現有 triple-gate 無回歸，G4 新增 9 子檢查並行 ≤ 15 分鐘
  - 故意注入 Clippy warning / test failure / audit CVE / fmt diff → G4 Block 並自動觸發回滾分支建立
  - 基準自動更新：連續 5 次綠建且指標改善 → PR 自動建立更新 release-benchmarks.json
  - 回滾分支在 30 秒內可用，`buzz gate override` 需擁者簽名方可生效
  - Vite 4173 儀表板即時顯示 4 道 Gate 歷史趨勢與通過率
```
