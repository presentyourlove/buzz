"""
Obsidian Digest Sync - pre_task_hook 冷記憶植入
Agent 啟動時自動注入相關歷史上下文
"""
import os
import sys
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime

# 動態添加路徑
CURRENT_DIR = Path(__file__).parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

from models import (
    ColdMemoryContext, SearchResult, SemanticChunk, DigestSyncConfig
)
from vector_indexer import VectorIndexer


class ColdMemoryHook:
    """冷記憶鉤子 - Agent 啟動時自動植入相關上下文"""
    
    def __init__(self, config: DigestSyncConfig, indexer: VectorIndexer):
        self.config = config
        self.indexer = indexer
        self.hook_active = config.enable_pre_task_hook
    
    def inject_context(
        self,
        task_description: str,
        thread_id: Optional[str] = None,
        agent_name: Optional[str] = None
    ) -> Optional[ColdMemoryContext]:
        """
        根據任務描述注入冷記憶上下文
        返回 ColdMemoryContext 或 None（如果未啟用或無相關內容）
        """
        if not self.hook_active:
            return None
        
        # 搜索相關分塊
        relevant_chunks = self.indexer.search(
            query=task_description,
            top_k=self.config.top_k,
            similarity_threshold=self.config.similarity_threshold,
            filter_thread_id=thread_id
        )
        
        if not relevant_chunks:
            return None
        
        # 構建上下文
        context = self._build_context(
            thread_id=thread_id or "unknown",
            relevant_chunks=relevant_chunks,
            agent_name=agent_name
        )
        
        return context
    
    def _build_context(
        self,
        thread_id: str,
        relevant_chunks: List[SearchResult],
        agent_name: Optional[str]
    ) -> ColdMemoryContext:
        """構建冷記憶上下文"""
        # 提取關鍵信息
        summaries = []
        key_decisions = []
        open_actions = []
        participants_set = set()
        time_start = None
        time_end = None
        
        for result in relevant_chunks:
            chunk = result.chunk
            summaries.append(f"[{chunk.chunk_type.value}] {chunk.content[:200]}...")
            
            # 從 metadata 提取決策和行動
            meta = chunk.metadata
            if "decisions" in meta:
                key_decisions.extend(meta["decisions"])
            if "actions" in meta:
                open_actions.extend(meta["actions"])
            if "participants" in meta:
                participants_set.update(meta["participants"])
            
            # 時間範圍
            created = chunk.created_at
            if time_start is None or created < time_start:
                time_start = created
            if time_end is None or created > time_end:
                time_end = created
        
        # 去重
        key_decisions = list(dict.fromkeys(key_decisions))[:5]
        open_actions = list(dict.fromkeys(open_actions))[:5]
        participants = list(participants_set)[:10]
        
        return ColdMemoryContext(
            thread_id=thread_id,
            relevant_chunks=relevant_chunks,
            summary="\n\n".join(summaries[:3]),
            key_decisions=key_decisions,
            open_actions=open_actions,
            participants=participants,
            time_range=(time_start, time_end)
        )
    
    def format_for_injection(self, context: ColdMemoryContext) -> str:
        """格式化為植入模板"""
        template = self.config.hook_injection_template
        
        key_decisions_text = "\n".join(f"- {d}" for d in context.key_decisions) or "（無）"
        open_actions_text = "\n".join(f"- {a}" for a in context.open_actions) or "（無）"
        participants_text = ", ".join(context.participants) or "（無）"
        
        return template.format(
            summary=context.summary,
            key_decisions=key_decisions_text,
            open_actions=open_actions_text,
            participants=participants_text,
            injected_at=context.injected_at.strftime("%Y-%m-%d %H:%M:%S")
        )
    
    def write_hook_file(self, context: ColdMemoryContext, output_path: Path) -> bool:
        """寫入鉤子文件供 Agent 讀取"""
        try:
            content = self.format_for_injection(context)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(content, encoding='utf-8')
            return True
        except Exception as e:
            print(f"寫入鉤子文件失敗: {e}")
            return False


class PreTaskHookManager:
    """pre_task_hook 管理器 - 集成到 Agent 啟動流程"""
    
    HOOK_ENV_VAR = "BUZZ_COLD_MEMORY_HOOK"
    HOOK_FILE_DEFAULT = ".buzz_cold_memory_hook.md"
    
    def __init__(self, config: DigestSyncConfig, indexer: VectorIndexer):
        self.config = config
        self.indexer = indexer
        self.hook = ColdMemoryHook(config, indexer)
    
    def activate(self, task_description: str, thread_id: Optional[str] = None) -> Optional[str]:
        """
        激活鉤子，返回格式化的上下文字符串
        同時寫入環境變量指向的文件
        """
        context = self.hook.inject_context(task_description, thread_id)
        if context is None:
            return None
        
        formatted = self.hook.format_for_injection(context)
        
        # 寫入鉤子文件
        hook_file = os.environ.get(self.HOOK_ENV_VAR, self.HOOK_FILE_DEFAULT)
        hook_path = Path(self.config.vault_path) / hook_file
        self.hook.write_hook_file(context, hook_path)
        
        return formatted
    
    def get_hook_content(self) -> Optional[str]:
        """獲取當前鉤子文件內容"""
        hook_file = os.environ.get(self.HOOK_ENV_VAR, self.HOOK_FILE_DEFAULT)
        hook_path = Path(self.config.vault_path) / hook_file
        if hook_path.exists():
            return hook_path.read_text(encoding='utf-8')
        return None
    
    def clear_hook(self) -> bool:
        """清除鉤子文件"""
        hook_file = os.environ.get(self.HOOK_ENV_VAR, self.HOOK_FILE_DEFAULT)
        hook_path = Path(self.config.vault_path) / hook_file
        try:
            if hook_path.exists():
                hook_path.unlink()
            return True
        except Exception:
            return False
