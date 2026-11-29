# Sentry 四大門禁審核記錄 — var-models

- **審核對象**：`skills/var-models/SKILL.md` v1.0.0（SHA `861cfb2713ad397cd4f3849961cd25d0d54a24ac`，commit `d2b1a837`）
- **審核日期**：2026-11-29
- **審核員**：Sentry（初稿：Gemini 3.5 Flash；抽查、裁決、定稿：Muse）
- **依據**：`TASKS_HANDOVER_ECT.md` 任務 S-1／S-2；範本 `skills/_TEMPLATE/SKILL.md`；對應 issue：C3
- **審核範圍**：本次審核對象為 SKILL.md 規格書本身。DoD 要求之 Python 計算腳本與單元測試由後續 C4 交付（C4 前置條件為 C3 通過），屆時須覆核；本記錄不對未交付的實作背書。

## 門禁 1 — 代碼真實性：✅ 通過

- **公式真實性**：通過。參數法 `VaR_α = W × (z_α σ_p − μ_p)`、`σ_p = √(w^T Σ w)`、歷史模擬法取 `(1−α)×T` 分位數損失、`CVaR_α = E[L | L > VaR_α]`、Kupiec 似然比率 `LR_uc = −2 ln[(1−p)^{T−x} p^x / ((1−x/T)^{T−x} (x/T)^x)]` 及巴塞爾綠燈區（0~4 次違規）均為標準風控公式，表述正確。
- **引用真實性**：通過。全文無引用任何腳本、CLI 指令或外部路徑；唯一路徑 `reports/risk/var_report.md` 為輸出報告預設位置，非引用既有檔案，無幻想引用。
- **DoD 說明**：DoD「提供對應的 Python 計算腳本與單元測試，測試通過率 100%」是技能執行完成時的驗收條件，非現狀聲稱；實作屬 C4 工作，目錄現時只有 SKILL.md 一檔（2026-11-29 實查），不構成本門禁的駁回理由，但 C4 交付後須覆核該 DoD 是否兌現。

## 門禁 2 — 協議鑑權閉環：✅ 通過（不適用）

- 全文無任何對外通訊或 Nostr 事件發送邏輯，僅本地檔案讀寫與報告產出；S-1「若需對外發送 Nostr 事件」之前提未觸發，故無須指定 Kind／Tags／NIP-44／Channel Scope。
- 建議（非駁回理由）：日後修訂時加一行「本技能不對外發送 Nostr 事件／無網絡通訊」聲明，防止後續改動無聲引入對外發送。

## 門禁 3 — 防爆邊界：✅ 通過

- 步驟 0 第 3 項明文：「若多資產歷史資料超過 40KB，必須採用欄位串流方式讀取收盤價矩陣。」符合 >40KB 整讀攔截要求。
- 步驟 0 第 1 項另有路徑穿越檢查（確認 `portfolio_path` 存在且無目錄穿越字元），第 2 項有權重總和校驗（須等於 1.0，±10⁻⁴）。

## 門禁 4 — 最小權限：✅ 通過

- Frontmatter `allowed-tools` 為 `read_file`、`write_file`、`edit_file`、`shell`、`ask_user`，與範本 `_TEMPLATE/SKILL.md` 完全一致，無額外特權工具、無網絡／密鑰類工具。
- 觀察（非駁回理由）：`shell` 是五項中最寬的授權，執行時須受 `buzz-agent.exe` PreToolUse 雙向門禁約束（危險指令攔截、目錄穿越防禦）。

## 整體結論：✅ 通過

四道門禁全部通過。附帶條件：DoD 要求之 Python 腳本與單元測試須由 C4 交付並覆核，本簽核僅涵蓋 SKILL.md 規格書，不對未交付實作背書。

Sentry Audit: APPROVED
