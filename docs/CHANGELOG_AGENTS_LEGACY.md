# Buzz AI 特工團隊本機工作環境與維運指南

本檔案記錄 Buzz AI 協同開發環境之核心目錄架構、維護歷程、一鍵備份/還原工具使用方式，以及特工清理與安全規範。

---

## 異動清單 (Changelog)

### 檔案修改 (Modified)

- `C:\私人\ai agent\buzz\crates\buzz-agent\src\agent.rs`
  - **路徑去噪 Pass 3 自動還原 (Path Restoration)**：修復前端 Markdown 語法解析將 Windows 路徑 `user\.buzz` 誤判為網域 `user.buzz` 並吃掉反斜線之問題。新增 Pass 3 將 `user.buzz\` 與 `user.buzz/` 還原為合法 Windows 目錄 `user\.buzz\`，徹底解決特工讀取計畫時拋出 `os error 3: 系統找不到指定的路徑`。
  - **智慧型死循環檢測與雙層熔斷機制 (Intelligent Loop Breaker)**：
    - 區分「重複相同呼叫」與「多重路徑探索」：記錄最後一次失敗之工具名稱與參數 (`last_failed_call`)。
    - **精準死循環門禁**：僅在連續 3 次調用完全相同的工具且傳入相同失敗參數時，才判定為無效死循環並觸發熔斷 (`MAX_IDENTICAL_TOOL_FAILURES = 3`)。
    - **探索容錯放寬**：若特工每次嘗試不同路徑或檔名，失敗容許上限大幅放寬至 8 次 (`MAX_TOTAL_CONSECUTIVE_TOOL_FAILURES = 8`)，確保有充分彈性搜尋替代路徑。
    - **熔斷無條件兜底發布**：熔斷發生時強制調用 `try_auto_publish_fallback`，確保中斷原因能精準送達 Buzz 頻道討論串。
  - **單元測試全數通過**：新增 `test_denoise_user_buzz_path_restoration` 與動態連續失敗邏輯驗證，602 項單元測試 100% 綠燈。
- `C:\Users\user\AppData\Local\Buzz\buzz-agent.exe`
  - **核心執行檔熱替換上線**：編譯最新 Release 版本（23.4 MB）並安全替換，所有特工集區已載入最新智慧型熔斷與路徑還原核心。
- `C:\私人\tools\sentry_supervisor.py` & `C:\私人\tools\honey2_supervisor.py`
  - 重新熱加載拉起，Sentry 與 Honey2 全面在線並監聽討論串。

- `C:\私人\ai agent\buzz\crates\buzz-agent\src\agent.rs`
  - **EndTurn 無條件兜底發布 (Unconditional Auto-Publish Fallback)**：修復模型在生成審查結論/文字後因未調用 `buzz messages send` 導致發言被靜音丟棄之重大缺陷。在 `StopReason::EndTurn` 且未曾發送過訊息時，無條件自動調用 `try_auto_publish_fallback`，確保特工產出的任何文字 100% 抵達討論串。
  - **動態特工身份標記**：新增 `extract_reasoning_text` 函式，動態依系統提示識別當前特工角色（Sentry / Honey2 / Pollen / Wax / Fizz），自動附加對應特工身分前綴（如 `【Sentry 分析思考報告】`），避免身分混淆。
  - **路徑 Markdown 雜訊雙階段剝離 (Two-Pass Denoising)**：重構 `denoise_prompt_markdown_links` 函式，新增 Pass 2 路徑字元過濾邏輯。精準識別含有路徑特徵（`\`、`:/`、`:\`）之 Token，自動清除前端富文本注入之孤立中括號（如 `[TRENDING.md]` -> `TRENDING.md`）與反引號，徹底杜絕 Windows 檔案讀取拋出 `os error 2: 系統找不到指定的檔案`。
  - **防止連續工具失敗硬熔斷 (Circuit Breaker Protection)**：解決 Sentry 與 Honey2 因路徑帶中括號連續 3 次工具失敗觸發 `Consecutive Tool Failures Breaker` 煞車而無故靜音中斷回合的重大痛點。
  - **Auto-Publish Fallback 署名發布修復**：改用獨立 Python 腳本並以 `--private-key` 動態注入私鑰，根除子進程私鑰遺失問題。
  - **單元測試完備覆蓋**：新增單元測試，601 項測試全數 PASS。
- `C:\私人\tools\sentry_supervisor.py` & `C:\私人\tools\honey2_supervisor.py`
  - **Reply Guard 催促守護注入**：顯式為子進程環境注入 `BUZZ_AGENT_REQUIRE_REPLY = "1"`，確保模型在第一次嘗試 `EndTurn` 時被主動 NAG 提醒調用發信工具。
- `C:\Users\user\AppData\Roaming\xyz.block.buzz.app\agents\managed-agents.json`
  - **注入研報與實作計畫路徑唯一基準鐵律**：全面為 Sentry、Honey2 及所有特工 System Prompt 錨定技術研報唯一存放目錄為 `C:\Users\user\.buzz\PLANS\REPORTS\`，實作計畫唯一存放目錄為 `C:\Users\user\.buzz\PLANS\`，明令嚴禁讀取失敗時盲目猜測 `C:\私人\tools\`。
- `C:\Users\user\AppData\Local\Buzz\buzz-agent.exe`
  - **特工核心執行檔熱替換**：完成 Release 優化構建（23.4 MB），採用「先原子更名為 `.old` 再寫入新檔」之防檔案鎖安全熱替換技術部署上線。特工集區（10 執行緒 Agent Pool）全數載入最新去噪核心。
- `C:\私人\tools\buzz_services_launcher.pyw`
  - **納管 Honey2 守護服務**：在全域服務狀態偵測字典中新增 `"honey2"`，並在 `main()` 啟動排程中加入 `honey2_supervisor.py` 之無窗背景拉起與排重守護，確保系統開機或重啟時自動保障企劃官高可用在線。

### 檔案新增 (Added)

- `C:\私人\ai agent\buzz\skills\agent-skill`
  - **janestreet/agent_skill 輕量化任務執行環境與 Nostr 橋接**：
    - `src/nostr_bridge.rs`：實作 `Kind:30300` Agent Skill 事件流橋接，支援任務事件廣播與討論串訂閱。
    - `src/task_store.rs`：提供任務持久化、狀態機流轉（Pending/Running/Completed/Failed）與冪等防重放機制。
    - `src/runtime.rs`：基於 `TaskExecutor` 特徵構建非同步管道，利用 `Pin<Box<dyn Future>>` 保障安全動態調度。
    - `src/lib.rs`：提供統一封裝介面 `AgentSkillService`。
    - 通過全套單元測試（`test_nostr_bridge_dispatch`、`test_task_store_lifecycle`、`test_runtime_execution_pipeline`），100% 綠燈。
- `C:\Users\user\.buzz\PLANS\DAILY_EVOLUTION_IMPLEMENTATION_PLAN_20261112.md`
  - 整合 `janestreet/agent_skill` 與 11/11 每日系統進化提案之標準實作計畫書，已同步至 Obsidian 雙腦知識庫。

### 檔案修改 (Modified)

- `C:\私人\tools\honey2_supervisor.py`
  - Honey2 企劃官專屬零視窗單例守護進程。採用 Win32 Named Mutex `Global\BuzzHoney2SupervisorSingletonMutex` 杜絕多開衝突；採用純記憶體 Win32 API 檢查進程，零終端小黑窗閃現；採用 `stdout=subprocess.PIPE` 行串流輸出日誌，徹底解決 Windows 檔案控制代碼繼承衝突，維持 10 執行緒 Agent Pool 穩定在線。
- `C:\私人\tools\start_honey2_acp.py`
  - Honey2 專屬 ACP 獨立重載與診斷啟動腳本。

---

- `C:\私人\ai agent\to do list.md`
  - 工單狀態更新：依主理人明確指示，全面跳過 11/7 GitHub 趨勢專案吸收任務，正式將「每日對話摘要微調計畫 (Daily Digest Micro-Adjustment)」提升為當前進行中 P1 首位任務。
  - 完工項目清理與歷史歸檔：自「待實作」區塊移除已全線閉環之「特工 Context 治理與防爆限流架構」及「ECT 方案 A（23 項單元測試全數 PASS）」，並將成果沉澱至「近期已完成重要里程碑 (Completed)」表格。
- `C:\Users\user\AppData\Roaming\xyz.block.buzz.app\agents\managed-agents.json`
  - 擴充差異化 Context 配額：將記憶與歸檔官 Wax 之 `BUZZ_AGENT_MAX_CONTEXT_TOKENS` 自 `16000` 調升至 `32000`（Wax 使用之 `dots-studio/dots-3-note-preview` 原生支援 128k context，放寬至 32k 徹底解決其 Prompt + 工具 + Obsidian 結構超過 14.4k 觸發的連續 28 次 Auto-Handoff 死鎖迴圈）。
  - 保留 Sentry 配額為 `35000`，其餘特工維持 `16000`。
- `C:\私人\tools\repair_managed_agents.py` & `C:\私人\tools\perfect_agent_restore.py`
  - 基準配置同步納入 Wax 差異化 Context（Wax: 32000, Sentry: 35000, others: 16000），確保跨機一鍵還原不再重現 Handoff 鬼打牆。
- `C:\私人\ai agent\to do list.md`
  - 「ECT 方案 A」四階段接力正式 100% 完工閉環：標記第四階段 Wax 決策與技能索引沉澱完成，全案正式【完工驗收與歸檔結案】。
  - 第一章 Context 治理架構納入 Wax 32k 配額修復記錄。
- `C:\私人\tools\pollen_supervisor.py` & `C:\私人\tools\sentry_supervisor.py`
  - **根除小黑窗閃爍 (Silent Background Execution)**：在背景守護進程巡檢桌面端進程 (`tasklist`) 與強制終結重複進程 (`taskkill`) 之 `subprocess.run` 中全面補齊 `creationflags=subprocess.CREATE_NO_WINDOW`（Windows API 旗標 `0x08000000`），徹底終結桌面每 15 秒彈出命令提示字元黑窗之現象。
  - 將預設工具回傳截斷門檻 `BUZZ_AGENT_MAX_TOOL_RESULT_TEXT_BYTES` 收緊至 `'2048'` (2KB)。
- `C:\Users\user\AppData\Roaming\xyz.block.buzz.app\agents\global-agent-config.json`
  - 新增全域工具回傳文字截斷門檻：`"BUZZ_AGENT_MAX_TOOL_RESULT_TEXT_BYTES": "2048"`，杜絕終端長日誌或測試錯誤輸出撐爆上下文。
- `C:\私人\ai agent\to do list.md`
  - 工單狀態更新：依主理人明確指示，全面跳過 11/7 GitHub 趨勢專案吸收任務，正式將「每日對話摘要微調計畫 (Daily Digest Micro-Adjustment)」提升為當前進行中 P1 首位任務。
  - 完工項目清理與歷史歸檔：自「待實作」區塊移除已全線閉環之「特工 Context 治理與防爆限流架構」及「ECT 方案 A（23 項單元測試全數 PASS）」，並將成果沉澱至「近期已完成重要里程碑 (Completed)」表格。
- `C:\Users\user\AppData\Roaming\xyz.block.buzz.app\agents\managed-agents.json`
  - 全數 12 筆特工配置（母板與實例）同步注入 `"BUZZ_AGENT_MAX_TOOL_RESULT_TEXT_BYTES": "2048"` 與 `"BUZZ_ACP_MAX_TURN_DURATION": "600"`。
  - 差異化配額：Sentry 專屬 Context 配額維持 `35000`（OpenRouter 30B 支援 128k），其他特工為 `16000`。
  - 提示詞注入四維防線鐵律：1. 一單一線 (One Ticket, One Thread)；2. 工具回傳截斷至 2,048 Bytes；3. 測試輸出簡約旗標 (`pytest -q --tb=short --maxfail=1`)；4. 三次失敗硬熔斷（連續失敗 3 次立即停機並 `@主理人`）。
- `C:\私人\tools\repair_managed_agents.py` & `C:\私人\tools\perfect_agent_restore.py`
  - 基準環境變數全量注入 `BUZZ_AGENT_MAX_TOOL_RESULT_TEXT_BYTES = "2048"`，確保跨機備份與一鍵還原維持一致。
- `C:\Users\user\.buzz\skills\_TEMPLATE\SKILL.md` & `C:\Users\user\.buzz\ARCHITECTURE_SPEC_ECT.md`
  - 制定第 1.5 步命名空間隔離 SOP 與紅旗指標 6 & 7：強制測試檔案命名為 `test_<skill_name>.py`，並規範以 `importlib.util` 進行獨立沙盒動態載入，嚴禁 `import core` 污染 Python 全域 `sys.modules`。
- `C:\Users\user\.buzz\AGENTS.md`
  - 增補「執行效能、模型分級調度與熔斷守則」：大模型 (550B) 專責宏觀演算法架構推導；微觀單元測試斷言調整與語法修正優先由輕量級模型或主理人協同，避免長輪次除錯引發 429 限流與無窮迴圈；規範簡約測試旗標與三次失敗自停熔斷。
- `C:\Users\user\.buzz\skills\var-models\src\core.py` & `src\__init__.py`
  - 修正數值計算與型別處理（Historical VaR、Parametric VaR、Monte Carlo 整數採樣及 Expected Shortfall 條件期望值計算），並完整開放模組接口。
- `C:\Users\user\.buzz\skills\trend-following\tests\test_indicators.py`
  - 修復 `plus_dm` 邊界斷言相容性。
- `C:\私人\ai agent\to do list.md`
  - 更新第一章「特工 Context 治理與防爆限流架構」，標記 1.1 至 1.5 治理防線全數完工；ECT 方案 A 第三階段 22 項測試 100% 通過驗收。

### 檔案新增 (Added)

- `C:\私人\ai agent\buzz\skills\agent-skill`
  - **janestreet/agent_skill 輕量化任務執行環境與 Nostr 橋接**：
    - `src/nostr_bridge.rs`：實作 `Kind:30300` Agent Skill 事件流橋接，支援任務事件廣播與討論串訂閱。
    - `src/task_store.rs`：提供任務持久化、狀態機流轉（Pending/Running/Completed/Failed）與冪等防重放機制。
    - `src/runtime.rs`：基於 `TaskExecutor` 特徵構建非同步管道，利用 `Pin<Box<dyn Future>>` 保障安全動態調度。
    - `src/lib.rs`：提供統一封裝介面 `AgentSkillService`。
    - 通過全套單元測試（`test_nostr_bridge_dispatch`、`test_task_store_lifecycle`、`test_runtime_execution_pipeline`），100% 綠燈。
- `C:\Users\user\.buzz\PLANS\DAILY_EVOLUTION_IMPLEMENTATION_PLAN_20261112.md`
  - 整合 `janestreet/agent_skill` 與 11/11 每日系統進化提案之標準實作計畫書，已同步至 Obsidian 雙腦知識庫。

### 檔案修改 (Modified)

- `C:\私人\ai agent\buzz-obsidian\wiki\01-Cold-Memory\ECT-Architecture-Decision.md`：ECT 方案 A 架構決策記錄 (ADR) 與首期 3 大 MVP 技能庫（22 項單元測試 100% 通過）之正式 Obsidian 冷記憶歸檔文檔。
- `C:\Users\user\.buzz\wiki\01-Cold-Memory\ECT-Architecture-Decision.md`：本地同步鏡像文檔。
- `C:\Users\user\.buzz\skills\var-models\tests\test_var.py`：採用 `importlib.util` 動態命名空間載入之專屬測試模組（6 項測試通過）。
- `C:\Users\user\.buzz\skills\alpha-research\tests\test_alpha_research.py`：採用 `importlib.util` 動態命名空間載入之專屬測試模組（9 項測試通過）。

### 檔案刪除/歸檔 (Deleted/Archived)

- `C:\Users\user\.buzz\PLANS\PROJECTS\GITHUB_INTEGRATION_PLAN.md`：清理 Honey2 未經授權擅自建立的 GitHub 整合計畫草案。
- `C:\Users\user\.buzz\PLANS\PROJECTS\2026-11-07_INTEGRATION_PLAN.md`：清理未授權空白計畫草案。
- `C:\Users\user\.buzz\wiki\01-Cold-Memory\[ECT-Architecture-Decision.md]`：移除帶有異常中括號命名之過渡期歸檔檔案。
- 清理 `.buzz` 根目錄因 Bash 路徑轉義錯誤遺留之全數 `C*` 畸形目錄與檔案。
- `C:\Users\user\.buzz\skills\alpha-research\tests\test_core.py`：移除具備命名衝突隱患的通用命名測試檔案。
- `C:\Users\user\.buzz\skills\var-models\tests\test_core.py`：移除具備命名衝突隱患的通用命名測試檔案。
- `C:\私人\tools\wax_inbox_processor.mjs`
  - 新增 `--watch` 常駐守護模式（每 30 秒自動巡檢 `inbox/` 目錄）。
  - 自動呼叫 Wax LLM 提煉 YAML Frontmatter、過濾機敏資料、建立 `[[雙向連結]]` 並歸檔落庫至 `wiki/` 五大金字塔分類。
  - 同步維護更新 Master `INDEX.md`，處理完成後自動安全清除 `inbox/` 來源筆記。
- `C:\私人\tools\buzz_services_launcher.pyw`
  - 納入 Wax Inbox 自動整理守護進程巡檢與自動喚醒邏輯。
  - 由於桌面捷徑 `C:\Users\user\Desktop\Buzz.lnk` 呼叫此腳本，實現雙擊捷徑一鍵啟動 Buzz 桌面客戶端與全套特工守護服務（Pollen, Sentry, OpenRouter, Proxy, Wax Inbox）。
- `C:\私人\tools\buzz-background-services.vbs`
  - 新增 Wax Inbox 守護進程檢查與喚醒機制 (`wax_inbox_daemon.vbs`)，確保開機背景守護自動常駐。
- `C:\私人\ai agent\to do list.md`
  - 工單狀態更新：依主理人明確指示，全面跳過 11/7 GitHub 趨勢專案吸收任務，正式將「每日對話摘要微調計畫 (Daily Digest Micro-Adjustment)」提升為當前進行中 P1 首位任務。
  - 完工項目清理與歷史歸檔：自「待實作」區塊移除已全線閉環之「特工 Context 治理與防爆限流架構」及「ECT 方案 A（23 項單元測試全數 PASS）」，並將成果沉澱至「近期已完成重要里程碑 (Completed)」表格。
- `C:\Users\user\AppData\Roaming\xyz.block.buzz.app\agents\managed-agents.json`
  - 注入【最高主理人身分與工作老闆（力哥）認知鐵律】：在 6 大特工（Fizz, Honey, Honey2, Pollen, Sentry, Wax）系統提示詞中確立明確邊界——【主理人（可愛小寶寶）】為系統唯一最高主人與架構者；【力哥（李志力）】為現實門市雇主，特工遇職場交辦自動識別歸類，杜絕角色衝突。
- `C:\Users\user\.buzz\PLANS\sync_obsidian\semantic-digester.mjs`
  - 校準 Wax 每日自動提煉標題為「👑 今日主理人關鍵決策 (Owner Decisions)」，並自動鏈接至 `[[主理人偏好]]`，徹底防止背景定時排程覆寫破壞圖譜解耦。
- `C:\Users\user\.buzz\PLANS\sync_obsidian\digest-index-builder.mjs` & `notifier.mjs`
  - 更新全域導覽說明與完工推播訊息，全面向「主理人」呈報。
- `C:\私人\tools\fizz_dm_scheduler.mjs`
  - 升級秘書 Fizz 私聊推播抬頭為「親愛的主理人 @可愛小寶寶」，並更新每晚 22:30 進化建議書審核抬頭，重啟背景守護進程生效。
- `C:\私人\ai agent\block-buzz.md`
  - 同步特工工作流程手冊，授權門禁與回報對象全數對齊為「主理人」。
- `C:\私人\ai agent\buzz-obsidian` 全庫雙向關聯校準：
  - 更新企業實體（神創科技/裝潢）法定代表人為 `[[03-Entities/力哥|力哥 (李志力)]]`，主理人為門市營運夥伴。
  - 更新每日對話摘要與 5 大特工實體卡，服務對象精準指向 `[[03-Entities/主理人_可愛小寶寶|主理人 - 可愛小寶寶]]`。
  - 保留歷史別名重定向檔案（`老闆_可愛小寶寶.md`、`老闆偏好.md`、`WORK_NOTES_老闆交代事項.md`），保證 100% 舊連結平滑相容。
- `C:\私人\tools\openrouter_key_manager.mjs`
  - 增強全域配置同步機制：新增 `syncGlobalConfigOpenRouter` 與 `syncGlobalConfigNvidia` 模組，納入同步寫入 `global-agent-config.json`。
  - 徹底解決 Buzz 桌面客戶端因進程繼承全域環境變數而無法即時感知 `managed-agents.json` 金鑰輪換的斷層問題。
  - 當主金鑰 Key_1 觸發 OpenRouter 免費額度上限 (429 Rate Limit) 時，自動無縫輪換至備用金鑰 Key_2，並同步更新全域設定檔。
- `C:\私人\tools\openrouter_daemon.vbs`
  - 將腳本檔案轉碼重構為 UTF-16LE with BOM 編碼，根除 Windows WScript ANSI 模式下因中文路徑 (`C:\私人`) 編碼解析錯誤導致背景進程無法重啟的隱患。
- `C:\Users\user\AppData\Roaming\xyz.block.buzz.app\agents\global-agent-config.json`
  - 自動同步輪換 `OPENROUTER_API_KEY` 為具備 1,000 次全新額度之備用金鑰 (Key_2)，解除特工 429 速率限制阻斷。
- `C:\私人\ai agent\to do list.md`
  - 工單狀態更新：依主理人明確指示，全面跳過 11/7 GitHub 趨勢專案吸收任務，正式將「每日對話摘要微調計畫 (Daily Digest Micro-Adjustment)」提升為當前進行中 P1 首位任務。
  - 完工項目清理與歷史歸檔：自「待實作」區塊移除已全線閉環之「特工 Context 治理與防爆限流架構」及「ECT 方案 A（23 項單元測試全數 PASS）」，並將成果沉澱至「近期已完成重要里程碑 (Completed)」表格。
- `C:\Users\user\AppData\Roaming\xyz.block.buzz.app\agents\managed-agents.json`
  - 清理 19 個歷史殘留的重複/失效幽靈特工配置。
  - 保留 6 個母板配置（pubkey 為空）與 6 位活躍真身主角（Fizz, Honey, Honey2, Pollen, Sentry, Wax），總記錄數由 31 筆精準收斂至 12 筆。
  - 為 Fizz 系統提示詞注入【定時提醒接單與排程委託鐵律】，嚴禁在提醒任務中調用任何 MCP 工具與輸出系統排程確認，僅純文字單次確認後立即結束回合，徹底保證頻道整潔。
- `C:\私人\tools\buzz-background-services.vbs`
  - 納入 `fizz_dm_daemon.vbs` 守護巡檢，隨系統開機自動喚醒，確保四大後台服務（Proxy, Key Manager, Obsidian, Fizz Scheduler）常駐運行。
  - 解耦桌面 GUI：移除後台擅自喚醒 `buzz-desktop.exe` 之邏輯，避免無介面後台進程劫持 Tauri 單一實例鎖，保證使用者桌面捷徑始終順暢開啟 Web UI。
- `C:\Users\user\.buzz\PLANS\sync_obsidian\launch-buzz-with-sync.vbs`
  - 修復路徑 Unicode 編碼相容性，以非阻塞方式喚醒後台服務並以可見視窗開啟桌面端 Web UI。
- `C:\私人\ai agent\block-buzz.md`
  - 全面更新特工協同矩陣（擴充至六大特工陣容：新增 Honey2 與 Sentry 規格與職責）。
  - 升級系統架構 Mermaid 圖為 7 步閉環與雙輪審查鏈條。
  - 納入「三層容錯 API 金鑰管理器」運作架構。
  - 新增「第八章：一鍵全量智慧備份與跨電腦還原工具套件使用指南」，詳述 4 大目錄涵蓋與無損遷移 SOP。
  - 收錄最新自我進化實例「NIP-ER 定時提醒 (Reminders) Phase 1 交付成果」
  - 同步更新 Fizz 角色定位中的【定時提醒私訊鐵律】。

### 檔案新增 (Added)

- `C:\私人\ai agent\buzz\skills\agent-skill`
  - **janestreet/agent_skill 輕量化任務執行環境與 Nostr 橋接**：
    - `src/nostr_bridge.rs`：實作 `Kind:30300` Agent Skill 事件流橋接，支援任務事件廣播與討論串訂閱。
    - `src/task_store.rs`：提供任務持久化、狀態機流轉（Pending/Running/Completed/Failed）與冪等防重放機制。
    - `src/runtime.rs`：基於 `TaskExecutor` 特徵構建非同步管道，利用 `Pin<Box<dyn Future>>` 保障安全動態調度。
    - `src/lib.rs`：提供統一封裝介面 `AgentSkillService`。
    - 通過全套單元測試（`test_nostr_bridge_dispatch`、`test_task_store_lifecycle`、`test_runtime_execution_pipeline`），100% 綠燈。
- `C:\Users\user\.buzz\PLANS\DAILY_EVOLUTION_IMPLEMENTATION_PLAN_20261112.md`
  - 整合 `janestreet/agent_skill` 與 11/11 每日系統進化提案之標準實作計畫書，已同步至 Obsidian 雙腦知識庫。

### 檔案修改 (Modified)

- `C:\私人\tools\wax_inbox_daemon.vbs`：Wax Inbox 守護進程 Unicode 背景啟動腳本，確保無黑視窗並相容中文路徑。
- `C:\私人\ai agent\buzz-obsidian\wiki\04-Social-Scraps\你的 Notion 第幾次爛掉了？我用 LLM 維護我的個人知識庫，這次真的活下來了.md`：由 Wax 成功解析並落庫之個人知識庫與 LLM 筆記。

### 檔案刪除/歸檔 (Deleted/Archived)

- `C:\私人\ai agent\buzz-obsidian\inbox\你的 Notion 第幾次爛掉了？我用 LLM 維護我的個人知識庫，這次真的活下來了.md`：已由 Wax 完成清洗提煉並移動至正式分類庫，自待整理目錄清理完畢。

- `C:\私人\ai agent\buzz-obsidian\03-Entities\力哥.md`：現實工作雇主與神創科技法定代表（李志力）專屬實體檔案。
- `C:\私人\ai agent\buzz-obsidian\03-Entities\主理人_可愛小寶寶.md`：AI 特工團隊最高擁有者與系統架構者（可愛小寶寶）專屬檔案。
- `C:\私人\ai agent\buzz-obsidian\04-Social-Scraps\WORK_NOTES_力哥交辦事項.md`：力哥現實門市與工程口頭交辦事項專屬清單。
- `C:\私人\ai agent\buzz-obsidian\主理人偏好.md`：主理人個人偏好與關鍵習慣導航地圖。
- `C:\私人\ai agent\buzz-obsidian\03-Entities\` 實體卡片群：
  - `Wax.md`：記憶清潔官與歸檔官角色實體檔案。
  - `Fizz.md`：前台接待與排程秘書角色實體檔案。
  - `Honey.md`：核心架構與通用調研雜工角色實體檔案。
  - `Pollen.md`：系統資深研發工程師角色實體檔案。
  - `Sentry.md`：系統品質與合規稽核官角色實體檔案。
  - `Buzz架構.md`：Buzz 系統去中心化特工架構概念卡。
  - `Obsidian整合.md`：Obsidian 雙向記憶同步規格概念卡。
  - `系統規則.md`：全域開發原則與營運鐵律概念卡。
- `C:\私人\ai agent\buzz-obsidian\` 根目錄 9 大主題地圖 (MOC)：
  - `Everything Claude Trading.md`：ECT 量化交易全景導航 MOC。
  - `老闆偏好.md`：老闆習慣與核心偏好導航 MOC。
  - `AI 工作流.md`：特工協同工作流主題地圖。
  - `人機協作防線.md`：安全守則與協作防線主題地圖。
  - `Claude Code.md`：終端開發生態主題地圖。
  - `brainbytes-dev.md`：開源專案資源主題地圖。
  - `量化交易.md`、`演算法交易.md`、`加密貨幣量化.md`：交易策略與量化金融主題地圖。
- `C:\私人\ai agent\buzz-obsidian\02-Conversation-Digest\Weekly\2026-W43.md`：補齊 2026-W43 初期開工複盤報告。
- `C:\私人\tools\fizz_dm_scheduler.mjs`：秘書 Fizz 專屬 Direct Message 跨通道守護服務，高頻巡檢 General 頻道提醒需求，到期時精準向老闆私聊視窗派發提醒，並於每晚 22:30 定時私聊呈報進化建議書。
- `C:\私人\tools\fizz_dm_daemon.vbs`：Fizz 私訊守護進程靜默背景啟動腳本。
- `C:\私人\tools\backup_buzz.py`：智慧全量打包腳本，自動備份 4 大核心目錄並排除 `.git`、`node_modules`、`target`、`__pycache__` 等龐大暫存。
- `C:\私人\tools\restore_buzz.py`：智慧跨電腦還原腳本，動態解析 `%APPDATA%`、`%USERPROFILE%` 與 `C:\私人`，具備安全確認機制。
- `C:\私人\tools\一鍵備份.bat`：位於工具庫的雙擊執行批次檔。
- `C:\私人\tools\一鍵還原.bat`：位於工具庫的雙擊還原批次檔。
- `C:\私人\一鍵備份.bat`：位於根目錄之便利雙擊執行入口。
- `C:\私人\一鍵還原.bat`：位於根目錄之便利雙擊還原入口。
- `C:\私人\README.md`：本說明文檔。

### 安全備份存檔 (Backup Archive)

- `C:\私人\buzz_obsidian_backup_pre_boss_decouple.zip`：執行力哥與主理人雙邊解耦前之 Obsidian 庫全量備份。
- `C:\Users\user\AppData\Roaming\xyz.block.buzz.app\agents\managed-agents.json.bak_boss_decouple`：注入主理人與力哥認知前之原始特工設定備份檔。
- `C:\私人\buzz_obsidian_backup_20261031_pre_cleanup.zip`：執行全庫雙向連結整理前之原始 Obsidian 保管庫全量壓縮備份（大小 1.16 MB）。
- `C:\Users\user\AppData\Roaming\xyz.block.buzz.app\agents\managed-agents.json.bak_ghost_cleanup`：清理幽靈特工前建立之原始設定備份檔。
- `C:\Users\user\AppData\Roaming\xyz.block.buzz.app\agents\managed-agents.json.bak_fizz_dm_rule`：注入 Fizz 私訊鐵律前建立之安全備份檔。
- `C:\Users\user\AppData\Roaming\xyz.block.buzz.app\agents\managed-agents.json.bak_fizz_dm_delegate`：升級 Fizz 單次回覆與委託背景守護前建立之安全備份檔。
- `C:\Users\user\AppData\Roaming\xyz.block.buzz.app\agents\managed-agents.json.bak_prompt_lockout`：注入工具等待禁令 (Tool Wait Lockout) 前建立之安全備份檔。
- `C:\Users\user\AppData\Roaming\xyz.block.buzz.app\agents\managed-agents.json.bak_clean_fizz_dm`：全面禁絕工具調用與清理雜訊確認訊息前之安全備份檔。
- `C:\私人\buzz_backup_20261031_101913.zip`：首次驗收產出之全量備份壓縮檔（大小約 322.79 MB，包含 6,564 個檔案）。

---

## 幽靈 Agent 清理驗收

| 項目 | 清理前 | 清理後 | 說明 |
| :--- | :--- | :--- | :--- |
| **母板配置 (Templates)** | 6 筆 | 6 筆 | 用於 Buzz 建立新特工的乾淨母板（`pubkey: ""`），全數保留。 |
| **活躍特工真身 (Active)** | 6 筆 | 6 筆 | 2026-10-28 建立之 6 位特工（Fizz, Honey, Honey2, Pollen, Sentry, Wax）。 |
| **歷史幽靈特工 (Ghosts)** | 19 筆 | **0 筆** | 徹底移除過往測試與重啟產生之重複金鑰身分。 |
| **總配置記錄數** | 31 筆 | **12 筆** | Pulse 介面的特工計數即時回歸乾淨的 6 位主角。 |

---

## 一鍵備份與還原工具教學

### 1. 本機一鍵備份

- **操作方式**：直接雙擊 `C:\私人\一鍵備份.bat`。
- **自動打包範圍**：
  1. `appdata_buzz`：Buzz 桌面設定、授權 DB 與特工配置 (`%APPDATA%\xyz.block.buzz.app`)
  2. `tools`：維運腳本、守護進程與金鑰管理器 (`C:\私人\tools`)
  3. `dot_buzz`：特工記憶、對話日誌、語音模型與計畫書 (`%USERPROFILE%\.buzz`)
  4. `ai_agent`：特工專案庫、Obsidian 雙鏈筆記與金鑰檔 (`C:\私人\ai agent`)
- **智慧過濾**：自動排除 `.git` (約 630 MB)、`target`、`node_modules` 等編譯暫存，將備份壓縮檔精簡至約 300 MB，幾分鐘內即可完成。
- **產出檔名**：`C:\私人\buzz_backup_YYYYMMDD_HHMMSS.zip`

### 2. 換新電腦一鍵還原

當您遷移到新電腦時：

1. 安裝 Python 3 與下載官方最新版 Buzz。
2. 將備份壓縮檔（例如 `buzz_backup_20261031_101913.zip`）以及 `restore_buzz.py` / `一鍵還原.bat` 複製到新電腦的 `C:\私人\`。
3. 雙擊 `C:\私人\一鍵還原.bat`。
4. 腳本會自動動態尋找新電腦的 `%APPDATA%` 與 `%USERPROFILE%`，顯示目標對應路徑後，輸入 `Y` 確認，即可無損還原所有特工記憶、金鑰與環境！

---

## 資安與隱私防護注意事項

1. **嚴禁推送到公開儲存庫**：
   備份檔案與工作目錄內含有您的 Nostr 私鑰、API 金鑰 (`key.txt`、`provider_credentials.json`) 與對話記憶，切勿將備份 zip 上傳至公開 GitHub 倉庫。
2. **隨身碟或加密雲端保存**：
   若需遷移電腦，請將備份檔透過實體 USB 隨身碟或加密個人硬碟傳遞。
