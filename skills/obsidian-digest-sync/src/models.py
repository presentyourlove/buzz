"""
Obsidian Digest Sync - 共享資料結構
語義分塊 + 向量索引 + pre_task_hook 冷記憶植入
"""
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any
from datetime import datetime
from enum import Enum


class ChunkType(str, Enum):
    """分塊類型"""
    CONVERSATION = "conversation"      # 對話摘要
    DECISION = "decision"              # 決策記錄
    ACTION_ITEM = "action_item"        # 行動項目
    TECHNICAL = "technical"            # 技術細節
    CONTEXT = "context"                # 上下文背景


class EmbeddingModel(str, Enum):
    """嵌入模型"""
    MINILM_L6_V2 = "sentence-transformers/all-MiniLM-L6-v2"
    MINILM_L12_V2 = "sentence-transformers/all-MiniLM-L12-v2"
    BGE_SMALL = "BAAI/bge-small-zh-v1.5"


@dataclass
class SemanticChunk:
    """語義分塊"""
    id: str
    content: str
    chunk_type: ChunkType
    source_thread_id: str
    source_message_ids: List[str]
    start_char: int
    end_char: int
    metadata: Dict[str, Any] = field(default_factory=dict)
    embedding: Optional[List[float]] = None
    created_at: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "content": self.content,
            "chunk_type": self.chunk_type.value,
            "source_thread_id": self.source_thread_id,
            "source_message_ids": self.source_message_ids,
            "start_char": self.start_char,
            "end_char": self.end_char,
            "metadata": self.metadata,
            "has_embedding": self.embedding is not None,
            "created_at": self.created_at.isoformat()
        }


@dataclass
class VectorIndexEntry:
    """向量索引條目"""
    chunk_id: str
    embedding: List[float]
    metadata: Dict[str, Any]
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "embedding_dim": len(self.embedding),
            "metadata": self.metadata
        }


@dataclass
class SearchResult:
    """搜索結果"""
    chunk: SemanticChunk
    score: float
    rank: int
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "chunk": self.chunk.to_dict(),
            "score": self.score,
            "rank": self.rank
        }


@dataclass
class ColdMemoryContext:
    """冷記憶上下文 - 用於 pre_task_hook 植入"""
    thread_id: str
    relevant_chunks: List[SearchResult]
    summary: str
    key_decisions: List[str]
    open_actions: List[str]
    participants: List[str]
    time_range: tuple  # (start, end)
    injected_at: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "thread_id": self.thread_id,
            "relevant_chunks_count": len(self.relevant_chunks),
            "summary": self.summary,
            "key_decisions": self.key_decisions,
            "open_actions": self.open_actions,
            "participants": self.participants,
            "time_range": {
                "start": self.time_range[0].isoformat() if self.time_range[0] else None,
                "end": self.time_range[1].isoformat() if self.time_range[1] else None
            },
            "injected_at": self.injected_at.isoformat()
        }


@dataclass
class DigestSyncConfig:
    """同步配置"""
    vault_path: str
    conversations_path: str = "wiki/02-Conversation-Digest"
    index_path: str = ".digest_index"
    embedding_model: EmbeddingModel = EmbeddingModel.BGE_SMALL
    chunk_size: int = 512
    chunk_overlap: int = 64
    similarity_threshold: float = 0.7
    top_k: int = 5
    enable_pre_task_hook: bool = True
    hook_injection_template: str = """# 📋 任務啟動：冷記憶上下文注入

## 相關歷史對話摘要
{summary}

## 關鍵決策
{key_decisions}

## 待辦行動項目
{open_actions}

## 參與人員
{participants}

---
*由 obsidian-digest-sync 自動植入於 {injected_at}*
"""
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "vault_path": self.vault_path,
            "conversations_path": self.conversations_path,
            "index_path": self.index_path,
            "embedding_model": self.embedding_model.value,
            "chunk_size": self.chunk_size,
            "chunk_overlap": self.chunk_overlap,
            "similarity_threshold": self.similarity_threshold,
            "top_k": self.top_k,
            "enable_pre_task_hook": self.enable_pre_task_hook
        }


@dataclass
class SyncReport:
    """同步報告"""
    vault_path: str
    total_threads: int
    total_messages: int
    chunks_created: int
    chunks_indexed: int
    chunks_updated: int
    errors: List[str] = field(default_factory=list)
    duration_ms: int = 0
    created_at: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "vault_path": self.vault_path,
            "total_threads": self.total_threads,
            "total_messages": self.total_messages,
            "chunks_created": self.chunks_created,
            "chunks_indexed": self.chunks_indexed,
            "chunks_updated": self.chunks_updated,
            "errors": self.errors,
            "duration_ms": self.duration_ms,
            "created_at": self.created_at.isoformat()
        }
