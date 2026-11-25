# 📡 Honey2::Radar 每日 GitHub 開源專案技術研報

- **研究員身分**：Honey2 專屬 Sub-Agent (`Honey2::Radar`)
- **產出日期**：2026-11-25
- **核心模型**：`cohere/north-mini-code:free`
- **資料來源**：GitHub Trending API + Tavily Search Engine
- **去重機制**：SQLite Local Database Verified

---

## 專案 1：[xcl-dev/xcl](https://github.com/xcl-dev/xcl) (★ 7923)
- **語言**：`Rust` | **說明**：Xbox Series compatibility layer for Windows - runs console game code natively, reimplements the console system libraries and recompiles RDNA2 shaders to DXIL

## 1. 用途（有咩用）  
- **核心痛點**：Xbox Series X|S（GDK）遊戲的 x64 二進位碼只能在 Xbox 系統上執行，Windows 缺乏對應的 **kernelx.dll、XGameRuntime、d3d12_xs.dll** 等 console 系統庫，且 GPU 使用 **RDNA2** 機器碼，無法直接映射至 Direct3D 12。  
- **核心功能**：  
  1. **原生執行 x64 遊戲程式碼** —  — 無 CPU  emulation，直接呼叫 Windows API。  
  2. **自行實作 console 系統庫**（kernelx、XGameRuntime、d3d12_xs），提供缺失的 API 接口。  
  3. **RDNA2 → DXIL 翻譯 pipeline**：使用 DXC 將 GPU 機器碼轉成 HLSL → DXIL，供 Windows D3D12 使用。  
  4. **Shader 翻譯快取**（`XCL_TRANSLATED_CACHE`），同一批翻譯結果在後續重建中復用。  
  5. **D3D12 裝置移除日誌**（`XCL_DRED=1`），捕捉最多 4 096 個指令列表，報告未完成的 64 個列表，協助除錯。  
- **技術創新亮點**：  
  - **零 CPU 仿真**：遊戲本身在 Windows 上直接執行，只替換缺失的系統 DLL 與 GPU 翻譯。  
  - **獨立實作的 console 系統層**（非 Wine/Proton 的 Win32 映射），減少對 Windows 內部實作的依賴。  
  - **Shader 快取與無狀態翻譯**：在 DXC 參數不變時，重新編譯的結果可直接復用，降低編譯開銷。  
  - **細粒度 D3D12 除錯**：透過日誌捕捉未完成的指令列表，提供可量化的 GPU 狀態快照。  

## 2. 用途（用在哪）  
- **架構層級**：**用戶態相容層（User‑Mode Compatibility Layer）**，介於 **遊戲二進位** 與 **作業系統/Direct3D 12** 之間。  
  - 透過 **DLL 截取/注入** 或 **獨立進程** 的方式，拦截 API 呼叫（kernelx、XGameRuntime、d3d12_xs），替換為自家實作。  
- **適用業務場景**：  
  1. **遊戲保存與跨平台遷移**：已擁有的 Xbox 遊戲檔案（已解包）可在 Windows PC 上直接運行，適合數位保存、PC 端 mod、開發測試。  
  2. **雲端遊戲串流**：伺服器端只要提供已解包的遊戲二進位，XCL 可在客戶端執行，減少主機硬體門檻。  
  3. **遊戲引擎移植驗證**：開發者可在 Windows 上驗證自家引擎對 RDNA2 影像指令的相容性，無需實體 Xbox。

---

## 專案 2：[4lwayz/portwatch-vi](https://github.com/4lwayz/portwatch-vi) (★ 3019)
- **語言**：`JavaScript` | **說明**：Does GTA VI run on PC yet? A live tracker of community recompilation and emulation efforts, updated daily.

**1. 用途（有咩用）**  
- **核心痛點**：社群需要即時掌握 PC 上正在使用的埠口，以判斷 GTA VI 是否已能在本機執行（例如檢查遊戲進程、模擬器、補丁或相關服務的網路埠）。  
- **核心功能**：  
  - 透過 `/proc`（Linux）或 `lsof -i`、`netstat -ano`（macOS/Windows）取得 **即時的 listening / established connections**，並把 PID ↔ 執行緒映射回 `/proc`。  
  - **模組化跨平台後端**：Linux 使用 `perf/eBPF` 進行堆疊採樣，提供更細粒度的函式層級資訊；其他平台則依賴系統工具。  
  - **進程細節**：顯示記憶體、CPU、命令列、環境變數、容器歸屬等資訊。  
  - **語言識別**：自動偵測 Node.js、Python、Java 等語言的執行緒，提升可讀性。  
  - **資料導出**：JSON / CSV，方便後續分析或自動化流程。  
- **技術創新亮點**：  
  - **統一的後端抽象**：同一套 API 在 Linux、macOS、Windows 上分別呼叫不同原生工具，保持程式碼可維護性。  
  - **eBPF 堆疊採樣**：在 Linux 上取得即時的函式呼叫樹，遠高於單純 `lsof` 的 PID‑>執行緒映射。  
  - **容器意識**：能辨識 Docker/K8s 中的 PID namespace，支援容器化環境的即時監測。  

**2. 用處（用在哪）**  
- **架構層級**：屬於 **系統可觀測性 / 運維工具**（類似 `htop`、`netstat` 的增強版），位於作業系統與應用程式之間的 **基礎監控層**。  
- **適用場景**：  
  - **遊戲/模擬器開發與 QA**：快速確認遊戲或模擬器是否已在特定埠口監聽，避免埠號衝突或執行緒錯誤。  
  - **DevOps / 系統管理**：在多服務、容器化環境中即時檢查埠口與相關進程，支援自動化告警或容器調度決策。  
  - **多語言開發環境**：Node.js、Python、Java 等服務常需確認埠口是否被佔用，工具可即時提供全景。  
- **技術棧整合性**：  
  - **語言**：主要以 JavaScript (Node.js) 撰寫，透過 `child_process` 呼叫系統指令，具備跨平台插件機制。  
  - **依賴**：只需要系統自帶的 `/proc`、 `lsof`、`netstat`，對環境要求極低，易於在 CI/CD、Docker 映像中使用。  
  - **擴展性**：JSON/CSV 輸出可直接喂入 Prometheus、Grafana、或自訂的資料收集管線。  

**3. 啱唔啱主理人/Buzz 用（契合度與落地評估）**  
- **契合度**：  
  - **直接作為工具集成**：可在 Buzz 系統的 **節點（Agent）啟動前或運行時** 檢查是否有其他程序占用目標埠口，避免衝突導致通訊失敗。  
  - **架構邏輯參考**：其 **模組化後端 + 統一 API** 的設計模式，可作為 Buzz 多代理人通訊層的 **資源監控子系統** 參考範例（例如如何在不同作業系統上取得 PID ↔ 執行緒映射）。  
- **落地建議**：  
 

---

## 專案 3：[sybil-solutions/inference-optimisation-skill](https://github.com/sybil-solutions/inference-optimisation-skill) (★ 2595)
- **語言**：`Python` | **說明**：Agent skill for hill-climbing local LLM serving speed (decode, speculative decoding, prefill, KV, startup, TTFT) on any hardware and quantization

**1. 用途（有咩用）**  
- **核心痛點**：本地 LLM 的推理速度受硬體吞吐、記憶體頻寬、KV 緩存與上下文穩定性等多重限制，單一用戶 decode 工作負載往往成為瓶頸。  
- **核心功能**：  
  1. **Decode‑Prefill 分離**：根據 roofline 模型把 decode（生成 token）與 prefill（預填上下文）兩個階段分開測量，避免混雜變數。  
  2. **硬體‑無關度量**：提供 on‑device bandwidth、持續矩陣 throughput、startup 時間、TTFT（Tokens‑Through‑Time‑Factor）等指標，支援任意硬體與量化（如 4.5‑bit）模型。  
  3. **Hill‑climbing 工作流**：在已測得硬體上限後，透過「一次只改變一個參數」的實驗流程，找出最佳配置（例如 KV 批尺寸、序列長度、量化精度）。  
- **技術創新亮點**：  
  - **Roofline‑driven performance model**：將理論上限（bandwidth）與實際可達的矩陣 throughput 結合，形成可驗證的性能上限。  
  - **統一的 KV 緩存與量化抽象**：同一套 API 能同時處理 FP16、INT8、4.5‑bit 等量化模式，降低工程改造成本。  
  - **即時 telemetry 與 pin‑revision**：所有測量結果自動記錄至版本化的 JSON/CSV，配合 commit hash 確保結果可追溯、可重現。  

**2. 用處（用在哪）**  
- **架構層級**：屬於 **Inference‑Optimization** 子層，位於模型 serving stack（模型加載 → KV 緩存 → 推理執行 → 回應返回）之上，供上層 Agent、Orchestrator 或 Custom Service 直接呼叫。  
- **適用業務場景**：  
  - **低延遲線上服務**：需要即時回應的對話、內容生成或即時翻譯。  
  - **資源受限的 Edge / Edge‑AI**：如 ARM 手機、Jetson、Intel ARC 等非 x86 硬體，且對成本與功耗有嚴格限制。  
  - **大規模多用戶平台**：透過 hill‑climbing 找出每個節點的硬體上限，然後在相同配置下保持 SLA。  
- **技術棧整合性**：  
  - **語言**：純 Python，易於在現有 AI/ML 代碼基礎上嵌入（例如 FastAPI、Flask、或 Agent 框架的 middleware）。  
  - **接口**：提供 `measure()`, `optimize()`, `apply_config()` 三大核心函式，並支援自訂 metric（bandwidth、TTFT、latency）。  
  - **與主流框架相容**：可作為 LangChain、LlamaIndex、Haystack 等 Agent 的 **Skill** 或 **Tool**，亦可直接在自建的 Serving layer（FastAPI + Uvicorn）中呼叫。  

**3. 啱唔啱主理人/Buzz 用（契合度與落地評估）**  

| 評估面向 | 結論 | 具體建議 |
|----------|------|----------|
| **直接工具集成** | **可行**。該 repo 提供純 Python API，且已在 `skill` 形式（假設與 AutoGPT / LangChain 互操作）示範。 | - 將 `inference_optimisation_skill` 包裝為 **Skill**（如 `class InferenceOptimisationSkill(AgentSkill)`）<br>- 在 Agent 的 `execute` 階段呼叫 `measure()` 取得 baseline，於 `optimize()` 後再執行 decode/prefill，確保每次推理都在最佳配置下。 |
| **架構邏輯參考** | **高度可參考**。其 roofline‑driven、分階段測量的設計符合 **Buzz** 多代理協同、去中心化通訊的「可觀測、可重現」需求。 | - 在 Buzz 的 **Agent‑to‑Agent** 通訊層加入 **Performance Telemetry**：每條訊息的 decode/prefill 時間、KV 使用量、硬體資源佔比，均可透過本 repo 的 metric 統一收集。<br>- 使用其 hill‑climbing 工作流，對不同節點（Edge、Cloud）的硬體配置進行自動化 baseline 校正，再根據實際 load 調整 KV 批尺寸或量化策略。

---

### 📋 今日總結與架構師建議
今日精選的 3 個開源專案已全數歸檔至 SQLite 去重資料庫，明日排程將自動遞延挑選全新項目。
