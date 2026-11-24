# B1 三層閘門 MVP 規格

**目標**：提供可複用的三層閘門框架，統一「語法/語義/指紋」三閘驗證邏輯，供 Agent 工作流、代碼變更、部署流程複用。

---

## 核心資料結構

```rust
enum GateLayer { Syntax, Semantic, Fingerprint }

struct GateResult {
    layer: GateLayer,
    passed: bool,
    evidence: Vec<String>,
    latency_ms: u64,
}

struct TripleGateReport {
    target_id: String,
    results: [GateResult; 3],
    overall_pass: bool,
    decided_at: DateTime<Utc>,
}
```

## Trait 介面

```rust
trait GateValidator {
    fn layer(&self) -> GateLayer;
    fn validate(&self, input: &GateInput) -> Result<GateResult>;
}

struct GateInput {
    artifact: ArtifactRef,
    context: ValidationContext,
}
```

## 流程時序

```mermaid
sequenceDiagram
    participant Client
    participant Orchestrator
    participant SyntaxGate
    participant SemanticGate
    participant FingerprintGate
    Client->>Orchestrator: submit(input)
    par 三閘並行
    Orchestrator->>SyntaxGate: validate()
    Orchestrator->>SemanticGate: validate()
    Orchestrator->>FingerprintGate: validate()
    end
    SyntaxGate-->>Orchestrator: GateResult
    SemanticGate-->>Orchestrator: GateResult
    FingerprintGate-->>Orchestrator: GateResult
    Orchestrator->>Client: TripleGateReport
```

## 驗收矩陣

| 場景 | 預期 | 驗收 |
|------|------|------|
| 三閘全 PASS | overall_pass=true | ✅ |
| 任一閘 FAIL | overall_pass=false、含 evidence | ✅ |
| Fingerprint 熔斷 | latency>60s → circuit open、fast-fail | ✅ |
| 並行執行 | 總耗時 ≈ max(三閘) 而非 sum | ✅ |
| 可插拔規則 | 新增層只需實作 GateValidator | ✅ |

---

**READY_FOR_SENTRY_REVIEW**
