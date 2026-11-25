# Buzz 系統開發、架構與 Agent 協作參考指南

本文件收錄對 Buzz 開發團隊與 AI Agent 協作極具參考價值的核心資源與實戰鐵律。

## 1. 核心架構與設計哲學
- **Buzz Open-Source 介紹**：[Developers Digest](https://www.developersdigest.tech/blog/buzz-open-source-collaboration-humans-ai-agents)（詳解 buzz-relay、buzz-core、buzz-acp 與事件流設計）。
- **Relay 自建指南**：[Block Engineering Blog](https://engineering.block.xyz/blog/run-your-own-buzz-relay)（單一二進制 Relay 生產級部署、Postgres、Redis、TLS 與 NIP-42）。
- **團隊開發規範**：專案根目錄 `AGENTS.md` 與 `docs/GLOBAL_AGENT_PROMPT.md`（9 特工編制、防 429 派單、Antigravity 移交協議）。

## 2. 技術深度指南
- **Nostr Event Kinds**：`crates/buzz-core/src/kind.rs`（所有 Kind 定義單一真理來源）。
- **工作流引擎**：`crates/buzz-workflow` + `evalexpr`（YAML-as-code 觸發器與條件運算）。
- **Agent 協議**：[ACP 官網](https://agentcommunicationprotocol.dev)（Agent 通訊協議規範）。

## 3. 開發實戰鐵律
1. **頻道範圍**：使用 `h` Tag (NIP-29) 而非 `e` Tag。
2. **Token 防爆**：單次輸出 ≤150 行，大型規格採 Chunking 追加。
3. **安全審核**：發版前務必通過 `buzz pack triple-gate`。
