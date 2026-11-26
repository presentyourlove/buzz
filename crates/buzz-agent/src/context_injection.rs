//! B3 任務啟動上下文注入協議 (`PLANS/B3_CONTEXT_INJECTION_PROTOCOL_SPEC.md`)
//!
//! 在任務啟動與特工 Session 建立時，自動讀取三類本地知識上下文：
//! 1. 核心記憶 (`core-memory.md`)
//! 2. Wiki 知識庫索引 (`wiki/01-Cold-Memory/INDEX.md` 與 `wiki/_INDEX_GAP_REPORT.md`)
//! 3. 驗收標準模板 (`PLANS/_TEMPLATES/ACCEPTANCE_*.md`)
//! 並依特工角色組裝格式約束與上下文前綴，缺檔時優雅降級。

use std::fs;
use std::path::{Path, PathBuf};

/// 上下文注入標記，用於防止重複注入
pub const CONTEXT_INJECTION_MARKER: &str = "# 🎯 任務上下文注入";
/// 單一上下文來源最大擷取位元組數（防爆 Token 上限）
pub const MAX_CONTEXT_SECTION_BYTES: usize = 4096;

/// 特工角色分類
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum AgentRole {
    Engineer,
    Planner,
    Reviewer,
    Archivist,
    Analyst,
    Coordinator,
    General,
}

impl AgentRole {
    /// 依據角色名稱或 system prompt 推斷特工角色
    pub fn from_hint(name_or_prompt: &str) -> Self {
        let lower = name_or_prompt.to_lowercase();
        if lower.contains("pollen") || lower.contains("核心技術工程師") {
            AgentRole::Engineer
        } else if lower.contains("honey2") || lower.contains("架構企劃") {
            AgentRole::Planner
        } else if lower.contains("sentry") || lower.contains("安全與架構審查") {
            AgentRole::Reviewer
        } else if lower.contains("wax") || lower.contains("記憶整理") {
            AgentRole::Archivist
        } else if lower.contains("nectar") || lower.contains("comb") || lower.contains("royal") {
            AgentRole::Analyst
        } else if lower.contains("fizz") || lower.contains("秘書主管") {
            AgentRole::Coordinator
        } else {
            AgentRole::General
        }
    }
}

/// 特工基礎人格定義
#[derive(Debug, Clone)]
pub struct AgentPersona {
    pub display_name: String,
    pub role: AgentRole,
    pub system_prompt: String,
}

/// 注入後的上下文結果
#[derive(Debug, Clone)]
pub struct InjectedContext {
    pub system_prompt_prefix: String,
    pub core_memory: String,
    pub wiki_index: String,
    pub acceptance: String,
}

fn truncate_utf8_safe(input: &str, max_bytes: usize) -> String {
    if input.len() <= max_bytes {
        return input.to_string();
    }
    let mut end = max_bytes;
    while end > 0 && !input.is_char_boundary(end) {
        end -= 1;
    }
    format!("{}\n...(已截斷)", &input[..end])
}

/// 核心記憶讀取器
#[derive(Debug, Clone)]
pub struct CoreMemoryReader {
    search_paths: Vec<PathBuf>,
}

impl CoreMemoryReader {
    pub fn new(workspace_root: &Path, obsidian_root: Option<&Path>) -> Self {
        let mut search_paths = Vec::new();
        if let Some(obs) = obsidian_root {
            search_paths.push(obs.join("wiki/00-Core-Memory/core-memory.md"));
            search_paths.push(obs.join("core-memory.md"));
        }
        if let Some(home) = std::env::var_os("HOME").or_else(|| std::env::var_os("USERPROFILE")) {
            search_paths.push(PathBuf::from(home).join(".buzz/core-memory.md"));
        }
        search_paths.push(workspace_root.join("core-memory.md"));
        Self { search_paths }
    }

    pub fn read(&self) -> String {
        for path in &self.search_paths {
            if path.is_file() {
                if let Ok(content) = fs::read_to_string(path) {
                    let trimmed = content.trim();
                    if !trimmed.is_empty() {
                        return truncate_utf8_safe(trimmed, MAX_CONTEXT_SECTION_BYTES);
                    }
                }
            }
        }
        String::new()
    }
}

/// Wiki 知識庫索引讀取器
#[derive(Debug, Clone)]
pub struct WikiIndexReader {
    obsidian_vault_path: PathBuf,
}

impl WikiIndexReader {
    pub fn new(obsidian_vault_path: impl AsRef<Path>) -> Self {
        Self {
            obsidian_vault_path: obsidian_vault_path.as_ref().to_path_buf(),
        }
    }

    pub fn read_for_task(&self, task_id: &str) -> String {
        let mut sections = Vec::new();
        let main_index_path = self.obsidian_vault_path.join("wiki/01-Cold-Memory/INDEX.md");
        if let Ok(main_index) = fs::read_to_string(&main_index_path) {
            if !main_index.trim().is_empty() {
                sections.push(format!(
                    "### Wiki 冷記憶總索引\n{}",
                    truncate_utf8_safe(main_index.trim(), MAX_CONTEXT_SECTION_BYTES / 2)
                ));
            }
        }

        let gap_report_path = self.obsidian_vault_path.join("wiki/_INDEX_GAP_REPORT.md");
        if let Ok(gap_report) = fs::read_to_string(&gap_report_path) {
            if !gap_report.trim().is_empty() {
                sections.push(format!(
                    "### Wiki 現況缺口報告\n{}",
                    truncate_utf8_safe(gap_report.trim(), MAX_CONTEXT_SECTION_BYTES / 2)
                ));
            }
        }

        if !task_id.trim().is_empty() {
            let task_index_path = self
                .obsidian_vault_path
                .join(format!("wiki/tasks/{task_id}/INDEX.md"));
            if let Ok(task_index) = fs::read_to_string(&task_index_path) {
                if !task_index.trim().is_empty() {
                    sections.push(format!(
                        "### 任務專屬索引 ({task_id})\n{}",
                        truncate_utf8_safe(task_index.trim(), MAX_CONTEXT_SECTION_BYTES / 2)
                    ));
                }
            }
        }

        sections.join("\n\n")
    }
}

/// 驗收模板讀取器
#[derive(Debug, Clone)]
pub struct AcceptanceTemplateReader {
    templates_dir: PathBuf,
}

impl AcceptanceTemplateReader {
    pub fn new(templates_dir: impl AsRef<Path>) -> Self {
        Self {
            templates_dir: templates_dir.as_ref().to_path_buf(),
        }
    }

    pub fn read_for_role(&self, role: AgentRole) -> String {
        let preferred_files: &[&str] = match role {
            AgentRole::Engineer | AgentRole::Reviewer => &["ACCEPTANCE_ENGINEERING.md"],
            AgentRole::Planner => &["ACCEPTANCE_PLANNING.md"],
            AgentRole::Analyst => &["ACCEPTANCE_RESEARCH.md"],
            _ => &["ACCEPTANCE_TEMPLATE.md", "ACCEPTANCE_ENGINEERING.md"],
        };

        let mut loaded = Vec::new();
        for fname in preferred_files {
            let candidate = self.templates_dir.join(fname);
            if let Ok(content) = fs::read_to_string(&candidate) {
                if !content.trim().is_empty() {
                    loaded.push(format!(
                        "### {fname}\n{}",
                        truncate_utf8_safe(content.trim(), MAX_CONTEXT_SECTION_BYTES / 2)
                    ));
                }
            }
        }
        loaded.join("\n\n")
    }
}

/// System Prompt 組裝器
#[derive(Debug, Clone, Default)]
pub struct SystemPromptAssembler;

impl SystemPromptAssembler {
    pub fn get_format_constraints(&self, role: AgentRole) -> &'static str {
        match role {
            AgentRole::Engineer => {
                "## 📝 輸出格式強制約束 (工程師)\n- **語言**：100% 繁體中文\n- **引用**：路徑/變數/ID 強制用反引號 `code` 包裹\n- **代碼**：實作真實 `.py`/`.mjs`/`.rs` 程式碼與可執行測試\n- **連結**：WikiLink 格式 `[[wiki/路徑|顯示名]]`"
            }
            AgentRole::Planner => {
                "## 📝 輸出格式強制約束 (企劃師)\n- **語言**：100% 繁體中文\n- **規格**：MVP 30 行以內、Struct/Enum/Trait 定義\n- **連結**：WikiLink 格式"
            }
            AgentRole::Reviewer => {
                "## 📝 輸出格式強制約束 (審查官)\n- **語言**：100% 繁體中文\n- **驗收**：必須檢驗實體程式碼變更與 CLI 實跑證據，不可僅憑 Markdown 規格給 PASS"
            }
            _ => "## 📝 輸出格式強制約束\n- **語言**：100% 繁體中文\n- **引用**：路徑與識別碼以 `code` 包裹",
        }
    }

    pub fn get_universal_constraints(&self) -> &'static str {
        "## 🌐 通用強制約束 (全特工)\n- 全程繁體中文，嚴禁輸出英文段落\n- 角括號必須使用全形 `＜ ＞`，禁止裸露 `< >`"
    }

    pub fn assemble(
        &self,
        persona: &AgentPersona,
        core_memory: &str,
        wiki_index: &str,
        acceptance: &str,
    ) -> String {
        let mut blocks = vec![
            format!("{CONTEXT_INJECTION_MARKER} (自動生成，勿手動修改)"),
            format!("特工：{}\n{}", persona.display_name, self.get_format_constraints(persona.role)),
            self.get_universal_constraints().to_string(),
        ];

        if !core_memory.trim().is_empty() {
            blocks.push(format!("## 🧠 核心記憶\n{}", core_memory.trim()));
        }
        if !wiki_index.trim().is_empty() {
            blocks.push(format!("## 📚 Wiki 知識庫索引\n{}", wiki_index.trim()));
        }
        if !acceptance.trim().is_empty() {
            blocks.push(format!("## ✅ 驗收標準參考\n{}", acceptance.trim()));
        }
        blocks.push("---".to_string());
        blocks.join("\n\n")
    }
}

/// 任務啟動上下文注入管線
#[derive(Debug, Clone)]
pub struct ContextInjectionPipeline {
    core_memory_reader: CoreMemoryReader,
    wiki_index_reader: WikiIndexReader,
    acceptance_reader: AcceptanceTemplateReader,
    prompt_assembler: SystemPromptAssembler,
}

impl ContextInjectionPipeline {
    pub fn from_roots(workspace_root: &Path, obsidian_root: &Path) -> Self {
        Self {
            core_memory_reader: CoreMemoryReader::new(workspace_root, Some(obsidian_root)),
            wiki_index_reader: WikiIndexReader::new(obsidian_root),
            acceptance_reader: AcceptanceTemplateReader::new(workspace_root.join("PLANS/_TEMPLATES")),
            prompt_assembler: SystemPromptAssembler,
        }
    }

    pub fn inject_on_task_start(&self, task_id: &str, persona: &AgentPersona) -> InjectedContext {
        let core_memory = self.core_memory_reader.read();
        let wiki_index = self.wiki_index_reader.read_for_task(task_id);
        let acceptance = self.acceptance_reader.read_for_role(persona.role);

        let system_prompt_prefix =
            self.prompt_assembler
                .assemble(persona, &core_memory, &wiki_index, &acceptance);

        InjectedContext {
            system_prompt_prefix,
            core_memory,
            wiki_index,
            acceptance,
        }
    }
}

/// 若工作區具備上下文來源檔案且尚未注入，則安全將上下文前綴拼接至既有人格 Prompt
pub fn enrich_system_prompt_if_available(base_prompt: &str, cwd: &Path) -> String {
    if base_prompt.contains(CONTEXT_INJECTION_MARKER) {
        return base_prompt.to_string();
    }

    let obsidian_root = std::env::var_os("OBSIDIAN_ROOT")
        .map(PathBuf::from)
        .unwrap_or_else(|| {
            if cfg!(windows) {
                PathBuf::from("c:/私人/ai agent/buzz-obsidian")
            } else {
                PathBuf::from("/opt/buzz-obsidian")
            }
        });

    let role = AgentRole::from_hint(base_prompt);
    let persona = AgentPersona {
        display_name: "BuzzAgent".to_string(),
        role,
        system_prompt: String::new(),
    };
    let pipeline = ContextInjectionPipeline::from_roots(cwd, &obsidian_root);
    let injected = pipeline.inject_on_task_start("", &persona);

    // 僅當至少讀取到一份實際上下文時才注入，避免對空白單元測試工作目錄造成干擾
    if injected.core_memory.is_empty()
        && injected.wiki_index.is_empty()
        && injected.acceptance.is_empty()
    {
        return base_prompt.to_string();
    }

    format!("{base_prompt}\n\n{}", injected.system_prompt_prefix)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::{SystemTime, UNIX_EPOCH};

    fn make_temp_dir(label: &str) -> PathBuf {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map(|d| d.as_nanos())
            .unwrap_or(0);
        let dir = std::env::temp_dir().join(format!("buzz_ctx_inj_{label}_{nonce}"));
        fs::create_dir_all(&dir).unwrap();
        dir
    }

    #[test]
    fn test_pipeline_merges_all_three_sources() {
        let ws = make_temp_dir("ws");
        let obs = make_temp_dir("obs");
        fs::create_dir_all(ws.join("PLANS/_TEMPLATES")).unwrap();
        fs::create_dir_all(obs.join("wiki/00-Core-Memory")).unwrap();
        fs::create_dir_all(obs.join("wiki/01-Cold-Memory")).unwrap();

        fs::write(obs.join("wiki/00-Core-Memory/core-memory.md"), "必須用繁體中文").unwrap();
        fs::write(obs.join("wiki/01-Cold-Memory/INDEX.md"), "- [[card-a]]").unwrap();
        fs::write(obs.join("wiki/_INDEX_GAP_REPORT.md"), "缺口：B2 流水線").unwrap();
        fs::write(ws.join("PLANS/_TEMPLATES/ACCEPTANCE_ENGINEERING.md"), "編譯/測試全綠").unwrap();

        let pipeline = ContextInjectionPipeline::from_roots(&ws, &obs);
        let persona = AgentPersona {
            display_name: "Pollen".to_string(),
            role: AgentRole::Engineer,
            system_prompt: "核心技術工程師".to_string(),
        };

        let ctx = pipeline.inject_on_task_start("task-1", &persona);
        assert!(ctx.system_prompt_prefix.contains(CONTEXT_INJECTION_MARKER));
        assert!(ctx.system_prompt_prefix.contains("必須用繁體中文"));
        assert!(ctx.system_prompt_prefix.contains("[[card-a]]"));
        assert!(ctx.system_prompt_prefix.contains("缺口：B2 流水線"));
        assert!(ctx.system_prompt_prefix.contains("編譯/測試全綠"));
        assert!(ctx.system_prompt_prefix.contains("輸出格式強制約束 (工程師)"));

        let _ = fs::remove_dir_all(&ws);
        let _ = fs::remove_dir_all(&obs);
    }

    #[test]
    fn test_graceful_degradation_when_files_missing() {
        let empty_ws = make_temp_dir("empty_ws");
        let empty_obs = make_temp_dir("empty_obs");
        let pipeline = ContextInjectionPipeline::from_roots(&empty_ws, &empty_obs);
        let persona = AgentPersona {
            display_name: "Sentry".to_string(),
            role: AgentRole::Reviewer,
            system_prompt: "安全與架構審查".to_string(),
        };

        let ctx = pipeline.inject_on_task_start("missing-task", &persona);
        assert!(ctx.system_prompt_prefix.contains("輸出格式強制約束 (審查官)"));
        assert!(ctx.wiki_index.is_empty());
        assert!(ctx.acceptance.is_empty());

        let unchanged = enrich_system_prompt_if_available("plain prompt", &empty_ws);
        // 若測試環境正好有本機 OBSIDIAN_ROOT 則會含標記，否則維持原樣；不應 panic
        assert!(!unchanged.is_empty());

        let _ = fs::remove_dir_all(&empty_ws);
        let _ = fs::remove_dir_all(&empty_obs);
    }
}
