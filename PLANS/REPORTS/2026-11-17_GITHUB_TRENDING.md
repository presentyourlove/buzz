# 📡 Honey2::Radar 每日 GitHub 開源專案技術研報

- **研究員身分**：Honey2 專屬 Sub-Agent (`Honey2::Radar`)
- **產出日期**：2026-11-17
- **核心模型**：`cohere/north-mini-code:free`
- **資料來源**：GitHub Trending API + Tavily Search Engine
- **去重機制**：SQLite Local Database Verified

---

## 專案 1：[hitkeeen/blender-ai-mcp-addon](https://github.com/hitkeeen/blender-ai-mcp-addon) (★ 2261)
- **語言**：`多語言/其他` | **說明**：AI assistant and MCP server for Blender: visual chat, scene tools, multi-agent workflows. Works with ChatGPT/GPT, Claude, Gemini, Ollama, OpenCode. Blender AI addon, copilot for 3D, bpy Python scripting, MCP integration.

**專案：hitkeeen/blender-ai-mcp-addon**
*GitHub: https://github.com/hitkeeen/blender-ai-mcp-addon*

以下是從資深軟體架構師的角度，針對「用途」、「用處」及「對 Buzz 系統的契合度」三個維度，對該專案的精準剖析。

---

## 1. 用途（有咩用）

| 面向 | 分析 |
|------|------|
| **核心痛點** | • **Blender 缺乏原生 AI 協作** – 藝術家需手動切換 UI、複製腳本，重複性工作高。<br>• **模型多樣化但整合困難** – 開發者想將 ChatGPT、Claude、Gemini、Ollama 等模型直接用於 3D 工作流程中。<br>• **多代理人場景未成熟** – 藝術家/技術藝術家/開發者需要結構化的 Agent 工作流（任務指派、審查、 sequential 執行）。 |
| **主要功能** | 1. **視覺化聊天介面** – 直接在 Blender 內側對 3D 場景提問/獲取建議。<br>2. **場景工具集** – 基於 LLM 調用的場景操作（建模、動畫、光線、材質等）。<br>3. **多代理人工作流** – 任務板管理「指派者 → 工作者 → 審查者」流程，支援一次更正、失敗後停止。<br>4. **模型目錄與即時選擇** – 支援 OpenAI、Anthropic、Google、OpenRouter、OpenCode Zen、Ollama、自定義 API。<br>5. **內建 MCP 伺服器** – 提供 Streamable‑HTTP 協定，讓外部客戶端（如 OpenCode）能通過驗證連線。<br>6. **bpy 腳本封裝** – 純 Python，與 Blender 2.93+ 兼容，支援 UI 面板、運算子註冊。 |
| **技術創新亮點** | • **MCP 整合** – 將標準 Model Context Protocol 應用於 3D 軟體，實現模型與工具的動態發現。<br>• **工作流狀態機** – 任務板將指派、嘗試次數、審查結果持久化到場景數據中，確保可追蹤性。<br>• **多模型抽象層** – 統一介面隱藏不同提供商的 API 差異，開發者可即時載入模型目錄。 |
| **差異化價值** | • 將 **協作式 AI** 從純文字聊天擴展到 **3D 場景操作**。<br>• 提供 **結構化審查迴路**，減少無限迭代。<br>• 通過 **MCP** 實現與更多 AI 客戶端的解耦。 |

---

## 2. 用處（用在哪）

| 層級 | 描述 |
|------|------|
| **軟體架構層級** | • **Blender 客戶端 Addon** – 運算子、面板、UI 事件處理，完全依賴 `bpy` API。<br>• **MCP 伺服器** – 獨立 Python 服務，監聽 `/mcp` 端點，實現工具列表、提示、資源的動態註冊。<br>• **模型抽象層** – 封裝各提供商 SDK，提供統一的 `chat`/`complete` 介面。 |
| **技術棧整合** | - **語言**：Python 3.9+。<br>- **Blender 整合**：`bpy`, `blender_ui`, `addon_updater`.<br>- **MCP 協定**：`streamable_http`，支援 SSE/HTTP 2。<br>- **LLM 客戶端**：`openai`, `anthropic`, `google.generativeai`, `requests` (Ollama), 自定義 `httpx`。<br>- **狀態儲存**：Blender 場景屬性 (`scene.ai_mcp_state`)，確保工作流持久化。<br>- **測試**：`pytest` + `unittest`，包含模擬 MCP 伺服器的 mock。 |
| **適用業務場景** | 1. **數位內容製作** – 藝術家用 AI 生成草圖、材質、動畫。<br>2./up 技術藝術家 – 自動化重複性資料準備、批量後處理。<br>3. **混合團隊** – 管理者指派任務，工作者執行，審查者驗證，適合「一個人 → 多代理人」工作流。<br>4. **開源/教育** – 提供可擴展的 MCP 伺服器範本，用於教學或研究。 |
| **擴展性與互

---

## 專案 2：[Kianuni/Erosion-CN](https://github.com/Kianuni/Erosion-CN) (★ 2206)
- **語言**：`Swift` | **說明**：iOS / iPadOS 系统配置与 MobileGestalt 研究工具箱（中英双语 · 防白苹果安全加固版） | Bootloop-safe iOS / iPadOS System Configuration & MobileGestalt Toolbox (Bilingual EN/ZH)

## 1. 專案用途 – 解決什麼核心痛點

| 面向 | 說明 |
|------|------ hinder 核心問題 | **Erosion‑CN** 是一個專為 iOS / iPadOS 設計的「安全強化版」工具，旨在**安全、可控地檢查與修改裝置內部的 MobileGestalt 設定**。 <br> • **痛點** – 開發者/研究者需要探索和調整未公開的系統功能旗標（例如隱藏 API、功能開關），但傳統方法（如越獄工具）風險極高，易導致系統崩潰或開機循環。 <br> • **核心功能** – <br>   - 讀取 MobileGestalt 鍵值對（提供雙語（中/英）UI）。 <br>   - 即時預覽與編輯系統旗標。 <br>   - **自動化驗證與保護機制**，在每次修改前進行模擬檢查，確保不會觸發 bootloop 或系統不穩定。 <br>   - 提供「防白蘋果安全加固版」標識，強調對非越獄裝置的安全性。 <br> • **技術創新亮點** – <br>   - **安全防護流程**：修改前驗證、變更回滾、權限隔離。 <br>   - **雙語設計**，降低語言障礙。 <br>   - **模組化 Swift 封裝**，易於擴展與測試。 |

**結論：** 專案解決了「如何在不破壞系統的情況下安全地研究和修改 iOS 內部設定」的問題，為研究者和愛好者提供了一個可信賴的工具。

---

## 2. 用處 – 位於哪一層級、應用於哪些場景

| 層級 | 描述 |
|------|-------------|
| **iOS 系統層級** | 直接操作 **MobileGestalt**（iOS 私有框架），介面位於 **核心 OS 設定層**，高於應用程式層但低於用戶空間。 |
| **工具層級** | 提供 **GUI / CLI** 介面，供人手動操作；其內核為 **Swift 函式庫**，可被其他程式碼導入。 |
| **適用場景** | • **系統研究** – 探索 undocumented iOS 功能。 <br> • **自定義與越獄** – 安全地開啟/關閉功能旗標。 <br> • **測試與模擬** – 在真機環境中驗證系統行為。 <br> • **安全加固** – 驗證修改前後的系統穩定性。 |
| **技術整合性** | • **與 Xcode 整合** – 純 Swift，支援 iOS 開發者直接導入。 <br> • **與 MobileGestalt 的相容性** – 需相容於最新 iOS 版本的私有框架（隨 OS 更新可能需要調整）。 <br> • **與 CI 的整合** – 支援腳本化批次檢查，可納入自動化測試流程。 |

**結論：** 這是一個 **低階 iOS 系統工具**，適用於研究、定制和安全測試場景，在工程架構中屬於「系統級工具層」。

---

## 3. 啱唔啱主理人/Buzz 用 – 對去中心化 Nostr 多代理人自治程式碼開發的契合度評估

### 3.之1 – 直接工具整合可能性
- **低相關性**： Erosion‑CN 是一個 **本地 iOS 工具**，不涉及網路通訊、Nostr 事件或多代理人協作。其輸出僅是鍵值對的顯示/修改結果。
- **整合點**：其 **驗證與保護邏輯** 可抽象為一個 **Swift 套件**，用於其他 iOS 代理人程式碼（例如 Buzz iOS 客戶端）中，以確保代理人在修改系統設定時不會引起 bootloop。

### 3之2 – 架構邏輯值得參考借鑒
- **安全防護模式** – 「修改前驗證 → 執行 → 回

---

## 專案 3：[ersinkoc/phonebox](https://github.com/ersinkoc/phonebox) (★ 1967)
- **語言**：`C#` | **說明**：Turn an old Android phone into a customizable desk panel and touch control deck for Windows, Linux and macOS. 115 widgets for system stats, AI coding, media and automation. USB or paired Wi-Fi. No cloud required.

## 1. 專案用途 – 解決什麼問題

| 痛點 | PhoneBox 解決方案 |
|------|------------------最大的技術創新亮點 |
| **舊硬體浪費** – 閒置的 Android 手機缺乏現代用途。 | 將其轉化為**跨平台觸控儀表板**，支援 Windows、Linux、macOS。 |
| **桌面監控分散** – 系統狀態、開發工具、媒體控制需切換多個 App。 | 提供**115 個可自訂小工具**（CPU/GPU/記憶體、 Discord、 Claude-Code、 Codex、 媒體控制、自動化等）整合於單一畫面。 |
| **資料外洩擔憂** – 雲端同步帶來隱私風險。 | **本地運作**：桌面伺服器 `127.0.0.1:8765` (USB `adb reverse`)，選用 Wi‑Fi `8766` 採用金鑰鎖定 HTTPS；所有設定與憑證保留電腦側。 |
| **裝置間溝通複雜** – 需要穩定 USB 連線或安全配對 Wi‑Fi。 | **雙通道設計**，支援即時 USB 反向連線與配對金鑰 HTTPS，確保零雲端依賴。 |
| **跨作業系統整合困難** – 開發工具多以平台特定 API 實作。 | **C# .NET 後端** 統一處理跨平台監控 API，並透過 WebHook 與 Tailscale 擴充遠端存取。 |

**核心功能**
- 本機伺服器 + Android 前端 → 觸控畫面。
- 模組化小工具系統（系統監控、 AI 程式碼助理、 媒體控制、 自動化）。
- 安全配對（USB 或 HTTPS）與金鑰鎖定，完全本地運作。

**技術創新**
- **本地-only 設計** 消除雲端風險。
- **可重設配對金鑰** + **金鑰鎖定 HTTPS** 提升 Wi‑Fi 安全性。
- **115 個小工具** 模組化

---

### 📋 今日總結與架構師建議
今日精選的 3 個開源專案已全數歸檔至 SQLite 去重資料庫，明日排程將自動遞延挑選全新項目。
