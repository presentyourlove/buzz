# 桌面端多代理互動實作藍圖 (MVP) — v2.0 (Vue 3 + Vite 技術棧校準與架構儲備版)

> **重要說明**：本藍圖作為 Buzz 桌面端多代理互動與視覺化長期演進之架構儲備指南。當前核心優先級聚焦於「技能模組化」與「協同門禁健全」，本模組規劃保持與現有 Web UI（Vue 3 + Vite + Tailwind CSS）完全同構。

## 1. 核心定位與技術棧校準

| 維度 | 舊版草案偏差 | 校準後規格 (v2.0) |
|------|-------------|-------------------|
| **前端技術棧** | 誤植為 React / TSX (`.tsx`) | 統一採用專案既有之 **Vue 3 + TypeScript + Vite + Tailwind CSS** (`.vue`) |
| **通信架構** | 雜湊的自訂通訊協議 | 對齊既有 NIP-10 Thread、NIP-29 Channel 與 Nostr 事件協定 |
| **實作優先級** | 視為近期必須落地之模組 | 標記為 **長期架構預研儲備**，不搶佔當前核心運作資源 |

---

## 2. 核心元件規範 (校準為 Vue 3)

| 元件名稱 | Vue 3 檔案路徑 | 職責說明 |
|----------|----------------|----------|
| `AgentPanel` | `src/components/agents/AgentPanel.vue` | 代理列表、健康燈號、能力標籤與即時呼叫入口 |
| `ThreadView` | `src/components/threads/ThreadView.vue` | NIP-10 串聯渲染、代理對話氣泡與工具執行時間軸 |
| `ToolCallTimeline` | `src/components/agents/ToolCallTimeline.vue` | 即時 Tool Call 串流事件（啟動/執行/完成/報錯）視覺化 |
| `HandoffConsole` | `src/components/agents/HandoffConsole.vue` | 移交審核控制台、YAML 契約檢視器與人工確認按鈕 |

---

## 3. 長期驗收指標 (Acceptance Criteria)

- **DM-01**：多代理在 Vue 3 儀表板上狀態即時同步。
- **DM-02**：NIP-10 Thread 對話串渲染正常，無訊息混雜。
- **DM-03**：工具調用時間軸清晰呈現入參與出參。
- **DM-04**：人工介入門禁 (Human-in-the-loop) 阻斷與放行正常。
