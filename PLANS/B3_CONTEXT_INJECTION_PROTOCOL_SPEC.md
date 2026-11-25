---
title: "B3 - 任務啟動上下文注入協議實作規格"
tags: [B3, buzz-agent, context-injection, system-prompt, spec]
status: READY_FOR_SENTRY_REVIEW
created: 2026-11-25
version: "1.0"
---

# B3 - 任務啟動上下文注入協議實作規格

## 📋 任務概述
在 `buzz-agent` 核心實作「任務啟動上下文注入協議」——特工接單首輪必須自動讀取 `core-memory.md` + 任務 `wiki/` 索引 + `ACCEPTANCE_*.md`，並由系統自動拼裝為 `system_prompt` 前綴，強制約束輸出格式（繁體中文、WikiLink、Git Patch）。

## 🎯 核心目標
- 構建標準化的上下文注入管線
- 確保每位特工接單首輪自動獲得完整任務上下文
- 強制統一輸出格式規範（繁體中文、WikiLink 連結、Git Patch 格式）

## 🔧 技術規格

### 1. 上下文注入管線架構
```rust
// crates/buzz-agent/src/context_injection.rs (新建)
pub struct ContextInjectionPipeline {
    core_memory_reader: CoreMemoryReader,
    wiki_index_reader: WikiIndexReader,
    acceptance_reader: AcceptanceTemplateReader,
    prompt_assembler: SystemPromptAssembler,
}

impl ContextInjectionPipeline {
    pub async fn inject_on_task_start(
        &self,
        task_id: &str,
        agent_persona: &AgentPersona,
    ) -> Result<InjectedContext, ContextInjectionError> {
        // 1. 讀取核心記憶
        let core_memory = self.core_memory_reader.read().await?;
        
        // 2. 讀取任務 Wiki 索引
        let wiki_index = self.wiki_index_reader.read_for_task(task_id).await?;
        
        // 3. 讀取驗收模板
        let acceptance = self.acceptance_reader.read_for_task(task_id).await?;
        
        // 4. 組裝 System Prompt 前綴
        let injected_prompt = self.prompt_assembler.assemble(
            agent_persona,
            &core_memory,
            &wiki_index,
            &acceptance,
        )?;
        
        Ok(InjectedContext {
            system_prompt_prefix: injected_prompt,
            core_memory,
            wiki_index,
            acceptance,
        })
    }
}
```

### 2. 核心記憶讀取器
```rust
// crates/buzz-agent/src/core_memory_reader.rs (新建)
pub struct CoreMemoryReader {
    memory_path: PathBuf,
}

impl CoreMemoryReader {
    pub async fn read(&self) -> Result<String, CoreMemoryError> {
        // 讀取 ~/.buzz/core-memory.md 或工作目錄 core-memory.md
        let paths = vec![
            dirs::home_dir().join(".buzz/core-memory.md"),
            std::env::current_dir()?.join("core-memory.md"),
        ];
        
        for path in paths {
            if path.exists() {
                return tokio::fs::read_to_string(path).await
                    .map_err(CoreMemoryError::Io);
            }
        }
        Ok(String::new()) // 允許為空
    }
}
```

### 3. Wiki 索引讀取器
```rust
// crates/buzz-agent/src/wiki_index_reader.rs (新建)
pub struct WikiIndexReader {
    obsidian_vault_path: PathBuf,
}

impl WikiIndexReader {
    pub async fn read_for_task(&self, task_id: &str) -> Result<String, WikiIndexError> {
        // 1. 讀取總索引
        let index_path = self.obsidian_vault_path.join("wiki/01-Cold-Memory/INDEX.md");
        let main_index = tokio::fs::read_to_string(&index_path).await
            .unwrap_or_default();
        
        // 2. 讀取任務專屬索引 (若存在)
        let task_index_path = self.obsidian_vault_path
            .join(format!("wiki/tasks/{}/INDEX.md", task_id));
        let task_index = tokio::fs::read_to_string(&task_index_path).await
            .unwrap_or_default();
        
        // 3. 合併並標註來源
        Ok(format!(
            "## 📚 Wiki 總索引\n{}\n\n## 📋 任務專屬索引 ({})\n{}",
            main_index, task_id, task_index
        ))
    }
}
```

### 4. 驗收模板讀取器
```rust
// crates/buzz-agent/src/acceptance_reader.rs (新建)
pub struct AcceptanceTemplateReader {
    plans_dir: PathBuf,
}

impl AcceptanceTemplateReader {
    pub async fn read_for_task(&self, task_id: &str) -> Result<String, AcceptanceError> {
        // 搜尋 ACCEPTANCE_*.md 檔案
        let mut entries = tokio::fs::read_dir(&self.plans_dir).await?;
        let mut templates = Vec::new();
        
        while let Some(entry) = entries.next_entry().await? {
            let name = entry.file_name().to_string_lossy().to_string();
            if name.starts_with("ACCEPTANCE_") && name.ends_with(".md") {
                let content = tokio::fs::read_to_string(entry.path()).await?;
                templates.push(format!("### {}\n{}", name, content));
            }
        }
        
        if templates.is_empty() {
            Ok("*無對應驗收模板*".to_string())
        } else {
            Ok(format!("## ✅ 驗收模板\n{}", templates.join("\n\n")))
        }
    }
}
```

### 5. System Prompt 組裝器
```rust
// crates/buzz-agent/src/prompt_assembler.rs (新建)
pub struct SystemPromptAssembler;

impl SystemPromptAssembler {
    pub fn assemble(
        &self,
        persona: &AgentPersona,
        core_memory: &str,
        wiki_index: &str,
        acceptance: &str,
    ) -> Result<String, PromptAssemblyError> {
        let format_constraints = self.get_format_constraints(persona);
        
        let assembled = format!(
            r#"# 🤖 特工人格：{}
{}
{}
{}
{}
{}
# 🎯 任務上下文注入 (自動生成，勿手動修改)
## 🧠 核心記憶
{}

## 📚 Wiki 知識庫索引
{}

## ✅ 驗收標準
{}

---
**以上為系統自動注入的任務上下文，請嚴格遵循輸出格式約束開始工作。** "#,
            persona.display_name,
            persona.system_prompt,
            format_constraints,
            self.get_universal_constraints(),
            self.get_persona_specific_constraints(persona),
            core_memory,
            wiki_index,
            acceptance,
        );
        
        Ok(assembled)
    }
    
    fn get_format_constraints(&self, persona: &AgentPersona) -> String {
        match persona.role {
            AgentRole::Engineer => r#"
## 📝 輸出格式強制約束 (工程師)
- **語言**：100% 繁體中文 (Traditional Chinese)
- **引用**：路徑/變數/ID 強制用反引號 `code` 包裹
- **代碼**：Git Patch 格式 (`diff --git a/... b/...`)
- **連結**：WikiLink 格式 `[[wiki/路徑|顯示名]]`
- **禁用**：英文輸出、裸露角括號 `< >`、未包裹識別碼"#.to_string(),
            AgentRole::Planner => r#"
## 📝 輸出格式強制約束 (企劃師)
- **語言**：100% 繁體中文
- **規格**：MVP 30 行以內、Struct/Enum/Trait 定義
- **連結**：WikiLink 格式
- **禁用**：冗長代碼實現、英文輸出"#.to_string(),
            _ => String::new(),
        }
    }
    
    fn get_universal_constraints(&self) -> String {
        r#"
## 🌐 通用強制約束 (全特工)
- 全程繁體中文，嚴禁英文
- 角括號 `< >` 必須用全形 `＜ ＞` 或 `comm-quality-guard` 清理
- 引用來源：`[source: URL; added: YYYY-MM-DD]`
- 記憶連結：`[[mem/slug]]` 格式"#.to_string()
    }
    
    fn get_persona_specific_constraints(&self, persona: &AgentPersona) -> String {
        // 根據人格返回特定約束
        String::new()
    }
}
```

### 6. 整合至 Agent 初始化流程
```rust
// crates/buzz-agent/src/agent.rs 修改
impl Agent {
    pub async fn new_with_context_injection(
        config: Config,
        task_id: Option<String>,
        persona: AgentPersona,
    ) -> Result<Self, AgentError> {
        // 1. 建立基礎 Agent
        let mut agent = Self::new(config).await?;
        
        // 2. 若有任務 ID，執行上下文注入
        if let Some(task_id) = task_id {
            let pipeline = ContextInjectionPipeline::new();
            let injected = pipeline.inject_on_task_start(&task_id, &persona).await?;
            
            // 3. 將注入的前綴合併到 system_prompt
            agent.system_prompt = format!(
                "{}\n\n{}",
                injected.system_prompt_prefix,
                agent.system_prompt
            );
        }
        
        Ok(agent)
    }
}
```

## 📦 交付物
1. `crates/buzz-agent/src/context_injection.rs` - 管線總控
2. `crates/buzz-agent/src/core_memory_reader.rs` - 核心記憶讀取
3. `crates/buzz-agent/src/wiki_index_reader.rs` - Wiki 索引讀取
4. `crates/buzz-agent/src/acceptance_reader.rs` - 驗收模板讀取
5. `crates/buzz-agent/src/prompt_assembler.rs` - Prompt 組裝
4. 更新 `agent.rs` 整合 `new_with_context_injection`
5. 單元測試 `tests/context_injection_test.rs`

## ✅ 驗收條件
- [ ] Agent 啟動時自動讀取三類上下文並組裝 System Prompt
- [ ] 核心記憶、Wiki 索引、驗收模板三者正確合併
- [ ] 輸出格式約束正確注入（繁體中文、WikiLink、Git Patch）
- [ ] 缺少任一上下文來源時不報錯，優雅降級
- [ ] 所有新增模組有單元測試，覆蓋率 ≥ 90%
- [ ] 本地 `cargo test -p buzz-agent` 相關測試全綠

---

**規格狀態**：`READY_FOR_SENTRY_REVIEW`  
**待審核人**：@Sentry  
**提交時間**：2026-11-25
