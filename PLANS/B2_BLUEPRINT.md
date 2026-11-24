# B2：多特工協作編排層 MVP 藍圖

## 目標痛點
多特工並行任務缺乏統一編排：任務分解隨意、角色分配衝突、上下文不同步、衝突無自動化解決機制。

## 輸入規格 (Input Spec)
```rust
struct OrchestrationInput {
    goal: GoalSpec,
    available_agents: Vec<AgentProfile>,
    context_bus: ContextBusSnapshot,
    constraints: Constraints,
}

struct GoalSpec {
    description: String,
    success_criteria: Vec<Criterion>,
    priority: Priority,
    deadline: Option<DateTime>,
}

struct AgentProfile {
    id: AgentId,
    capabilities: Vec<Capability>,
    current_load: f32,
    specializations: Vec<String>,
}
```

## 輸出規格 (Output Spec)
```rust
struct OrchestrationOutput {
    task_graph: TaskGraph,
    role_assignments: HashMap<TaskId, AgentId>,
    context_sync_plan: ContextSyncPlan,
    conflict_resolution: ConflictResolutionPlan,
    monitoring: MonitoringConfig,
}

struct TaskGraph {
    nodes: Vec<TaskNode>,
    edges: Vec<DependencyEdge>,
    critical_path: Vec<TaskId>,
}

struct TaskNode {
    id: TaskId,
    spec: TaskSpec,
    assigned_agent: Option<AgentId>,
    status: TaskStatus,
    estimated_effort: EffortEstimate,
}
```

## 核心 Trait 介面
```rust
trait TaskDecomposer {
    fn decompose(&self, goal: &GoalSpec) -> Result<TaskGraph>;
    fn estimate_effort(&self, task: &TaskSpec) -> EffortEstimate;
    fn identify_parallelism(&self, graph: &TaskGraph) -> Vec<ParallelGroup>;
}

trait RoleAssigner {
    fn assign(&self, graph: &TaskGraph, agents: &[AgentProfile]) -> HashMap<TaskId, AgentId>;
    fn rebalance(&self, assignments: &HashMap<TaskId, AgentId>, loads: &[AgentLoad]) -> HashMap<TaskId, AgentId>;
    fn validate_fit(&self, task: &TaskSpec, agent: &AgentProfile) -> FitScore;
}

trait ContextBus {
    fn publish(&self, topic: Topic, payload: ContextPayload) -> Result<()>;
    fn subscribe(&self, agent: AgentId, topics: &[Topic]) -> Subscription;
    fn sync(&self, plan: &ContextSyncPlan) -> SyncResult;
    fn get_snapshot(&self, agent: AgentId) -> ContextBusSnapshot;
}

trait ConflictResolver {
    fn detect(&self, graph: &TaskGraph, assignments: &HashMap<TaskId, AgentId>) -> Vec<Conflict>;
    fn resolve(&self, conflicts: &[Conflict], context: &ContextBusSnapshot) -> ConflictResolutionPlan;
    fn escalate(&self, conflict: &Conflict) -> EscalationDecision;
}

enum Conflict {
    ResourceContention { resource: ResourceId, claimants: Vec<AgentId> },
    DependencyCycle { cycle: Vec<TaskId> },
    CapabilityMismatch { task: TaskId, required: Capability, available: Vec<Capability> },
    ContextDrift { agent: AgentId, divergence: f32 },
}
```

## 流程時序圖
```mermaid
sequenceDiagram
    participant Coordinator
    participant Decomposer as TaskDecomposer
    participant Assigner as RoleAssigner
    participant Bus as ContextBus
    participant Resolver as ConflictResolver
    Coordinator->>Decomposer: decompose(goal)
    Decomposer-->>Coordinator: TaskGraph
    Coordinator->>Assigner: assign(graph, agents)
    Assigner-->>Coordinator: role_assignments
    Coordinator->>Bus: sync(context_sync_plan)
    Coordinator->>Resolver: detect(graph, assignments)
    Resolver-->>Coordinator: conflicts
    alt has conflicts
        Coordinator->>Resolver: resolve(conflicts)
        Resolver-->>Coordinator: resolution_plan
    end
    Coordinator-->>All: OrchestrationOutput
```

## 驗收條件
| 條件 | 驗收標準 |
|------|----------|
| 任務分解 | 複雜目標自動拆解為 ≥5 子任務，依賴圖無環，關鍵路徑可識別 |
| 角色分配 | 90% 任務分配給能力匹配度 ≥0.8 的特工，負載差異 ≤20% |
| 上下文同步 | 關鍵上下文變更 ≤500ms 內廣播到所有相關特工 |
| 衝突解決 | 資源爭用/依賴環/能力不匹配/上下文漂移 4 類衝突 100% 自動檢測，≥80% 自動解決 |
| 可觀測性 | 任務圖、分配、同步、衝突全流程結構化日誌，支援事後複盤 |

## 里程碑 (3 週 Sprint)
| 週次 | 交付物 |
|------|--------|
| W1 | TaskDecomposer + RoleAssigner 核心 + 單元測試 |
| W2 | ContextBus 發布/訂閱/同步 + ConflictResolver 檢測與解決 |
| W3 | 整合測試 + 多特工並行 E2E 驗證 + 文檔 |

```antigravity_handoff
[MODULE]: multi-agent-orchestration
[MVP_TARGET]: 多特工並行任務的自動分解、角色分配、上下文同步與衝突解決
[INPUT_SPEC]: OrchestrationInput { goal, available_agents, context_bus, constraints }
[OUTPUT_SPEC]: OrchestrationOutput { task_graph, role_assignments, context_sync_plan, conflict_resolution, monitoring }
[ACCEPTANCE]: 分解≥5子任務/無環，分配匹配度≥0.8/負載差≤20%，同步≤500ms，4類衝突100%檢測/≥80%自動解決，全流程結構化日誌
```
