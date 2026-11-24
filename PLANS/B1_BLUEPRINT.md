# B1：特工自主進化引擎 MVP 藍圖

## 目標痛點
特工無法根據歷史任務表現自動優化提示詞、工具鏈選擇與記憶檢索策略，導致重複錯誤且效能難以持續提升。

## 輸入規格 (Input Spec)
```rust
struct EvolutionInput {
    agent_id: AgentId,
    task_history: Vec<TaskRecord>,
    performance_metrics: MetricsSnapshot,
    current_prompt: String,
    toolchain: ToolchainConfig,
    memory_index: MemoryIndex,
}
```

## 輸出規格 (Output Spec)
```rust
struct EvolutionOutput {
    optimized_prompt: String,
    toolchain_patch: ToolchainPatch,
    memory_strategy: MemoryStrategy,
    confidence: f32,
    rollback_plan: RollbackPlan,
}
```

## 核心 Trait 介面
```rust
trait EvolutionEngine {
    fn analyze(&self, input: EvolutionInput) -> Result<EvolutionPlan>;
    fn propose_prompt_delta(&self, history: &[TaskRecord]) -> PromptDelta;
    fn propose_toolchain_patch(&self, metrics: &MetricsSnapshot) -> ToolchainPatch;
    fn propose_memory_strategy(&self, index: &MemoryIndex) -> MemoryStrategy;
    fn validate(&self, plan: &EvolutionPlan) -> ValidationResult;
}

trait PromptTuner {
    fn extract_failure_patterns(&self, history: &[TaskRecord]) -> Vec<Pattern>;
    fn synthesize_improvement(&self, patterns: &[Pattern], current: &str) -> String;
}

trait ToolchainOptimizer {
    fn score_tools(&self, metrics: &MetricsSnapshot) -> HashMap<ToolId, f32>;
    fn recommend_swaps(&self, scores: &HashMap<ToolId, f32>) -> Vec<ToolSwap>;
}

trait MemoryCompressor {
    fn compress(&self, index: &MemoryIndex, budget: usize) -> CompressedIndex;
    fn retrieve(&self, query: &str, index: &CompressedIndex, k: usize) -> Vec<MemoryChunk>;
}
```

## 流程時序圖
```mermaid
sequenceDiagram
    participant Scheduler
    participant Engine as EvolutionEngine
    participant Tuner as PromptTuner
    participant Optimizer as ToolchainOptimizer
    participant Compressor as MemoryCompressor
    participant Validator
    Scheduler->>Engine: analyze(input)
    Engine->>Tuner: propose_prompt_delta()
    Engine->>Optimizer: propose_toolchain_patch()
    Engine->>Compressor: propose_memory_strategy()
    Engine->>Validator: validate(plan)
    Validator-->>Engine: ValidationResult
    Engine-->>Scheduler: EvolutionOutput
```

## 驗收條件
| 條件 | 驗收標準 |
|------|----------|
| 提示詞優化 | 連續 3 輪任務成功率提升 ≥15% 或 Token 消耗降低 ≥20% |
| 工具鏈調整 | 錯誤率最高的工具被替換/移除，整體延遲下降 ≥10% |
| 記憶壓縮 | 索引體積縮減 ≥50%，Top-k 檢索召回率 ≥90% |
| 安全回滾 | 任意輪次驗證失敗自動回滾，零資料遺失 |
| 可觀測性 | 每輪演化產出結構化日誌，含變更前後對比與信心度 |

## 里程碑 (2 週 Sprint)
| 週次 | 交付物 |
|------|--------|
| W1 | PromptTuner + ToolchainOptimizer 核心邏輯 + 單元測試 |
| W2 | MemoryCompressor + EvolutionEngine 整合 + E2E 驗證 + 文檔 |

```antigravity_handoff
[MODULE]: agent-evolution-engine
[MVP_TARGET]: 特工根據任務歷史自動優化提示詞、工具鏈與記憶策略
[INPUT_SPEC]: EvolutionInput { agent_id, task_history[50], metrics, prompt, toolchain, memory_index }
[OUTPUT_SPEC]: EvolutionOutput { optimized_prompt, toolchain_patch, memory_strategy, confidence, rollback_plan }
[ACCEPTANCE]: 成功率+15%/Token-20%，工具延遲-10%，記憶體積-50%/召回90%，自動回滾，結構化日誌
```
