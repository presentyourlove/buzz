"""
Obsidian Digest Sync - 總協調器
語義分塊 + 向量索引 + pre_task_hook 冷記憶植入三位一體
"""
import sys
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime
import yaml

# 動態添加路徑
CURRENT_DIR = Path(__file__).parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

from models import (
    DigestSyncConfig, SyncReport, SemanticChunk, ConversationDigest,
    ChunkType, EmbeddingModel
)
from semantic_chunker import SemanticChunker, ConversationDigest as ChunkerConversationDigest
from vector_indexer import VectorIndexer
from cold_memory_hook import PreTaskHookManager


class DigestSync:
    """對話摘要同步總協調器"""
    
    def __init__(self, config: DigestSyncConfig):
        self.config = config
        self.vault_path = Path(config.vault_path)
        self.conversations_path = self.vault_path / config.conversations_path
        
        # 初始化組件
        self.chunker = SemanticChunker(config)
        self.indexer = VectorIndexer(config)
        self.hook_manager = PreTaskHookManager(config, self.indexer)
        
        # 載入現有索引
        self.indexer.load()
    
    def sync_all(self, force_reindex: bool = False) -> SyncReport:
        """全量同步所有對話摘要"""
        start_time = datetime.now()
        report = SyncReport(vault_path=str(self.vault_path))
        
        if not self.conversations_path.exists():
            report.errors.append(f"對話目錄不存在: {self.conversations_path}")
            return report
        
        # 掃描所有 Markdown 文件
        md_files = list(self.conversations_path.rglob("*.md"))
        report.total_threads = len(md_files)
        
        all_chunks = []
        
        for md_file in md_files:
            try:
                digest = self._parse_digest_file(md_file)
                if digest:
                    report.total_messages += len(digest.message_ids)
                    
                    # 分塊
                    chunks = self.chunker.chunk_conversation(digest)
                    all_chunks.extend(chunks)
                    report.chunks_created += len(chunks)
                    
            except Exception as e:
                report.errors.append(f"處理 {md_file.name} 失敗: {e}")
        
        # 如果強制重建，清空索引
        if force_reindex:
            self.indexer._embeddings.clear()
            self.indexer._metadata.clear()
            self.indexer._chunk_contents.clear()
        
        # 建立索引
        indexed = self.indexer.add_chunks(all_chunks)
        report.chunks_indexed = indexed
        
        # 持久化
        self.indexer.persist()
        
        report.duration_ms = int((datetime.now() - start_time).total_seconds() * 1000)
        return report
    
    def sync_thread(self, thread_id: str) -> SyncReport:
        """同步單個 thread"""
        start_time = datetime.now()
        report = SyncReport(vault_path=str(self.vault_path))
        
        # 查找文件
        md_file = self.conversations_path / f"{thread_id}.md"
        if not md_file.exists():
            # 嘗試在子目錄查找
            matches = list(self.conversations_path.rglob(f"{thread_id}.md"))
            if matches:
                md_file = matches[0]
            else:
                report.errors.append(f"Thread 文件不存在: {thread_id}")
                return report
        
        # 清除舊索引
        self.indexer.clear_thread(thread_id)
        
        # 解析並分塊
        digest = self._parse_digest_file(md_file)
        if digest:
            report.total_threads = 1
            report.total_messages = len(digest.message_ids)
            chunks = self.chunker.chunk_conversation(digest)
            report.chunks_created = len(chunks)
            
            # 索引
            indexed = self.indexer.add_chunks(chunks)
            report.chunks_indexed = indexed
            
            # 持久化
            self.indexer.persist()
        
        report.duration_ms = int((datetime.now() - start_time).total_seconds() * 1000)
        return report
    
    def _parse_digest_file(self, file_path: Path) -> Optional[ConversationDigest]:
        """解析對話摘要文件"""
        content = file_path.read_text(encoding='utf-8')
        
        # 解析 front-matter
        frontmatter = {}
        body = content
        if content.startswith('---'):
            parts = content.split('---', 2)
            if len(parts) >= 3:
                frontmatter = yaml.safe_load(parts[1]) or {}
                body = parts[2].strip()
        
        thread_id = frontmatter.get('thread_id', file_path.stem)
        title = frontmatter.get('title', file_path.stem)
        message_ids = frontmatter.get('message_ids', [])
        participants = frontmatter.get('participants', [])
        created_at = frontmatter.get('created_at', datetime.now())
        updated_at = frontmatter.get('updated_at', datetime.now())
        
        if isinstance(created_at, str):
            created_at = datetime.fromisoformat(created_at)
        if isinstance(updated_at, str):
            updated_at = datetime.fromisoformat(updated_at)
        
        return ConversationDigest(
            thread_id=thread_id,
            title=title,
            content=body,
            message_ids=message_ids,
            participants=participants,
            created_at=created_at,
            updated_at=updated_at,
            metadata=frontmatter
        )
    
    def search(
        self,
        query: str,
        top_k: Optional[int] = None,
        thread_id: Optional[str] = None,
        chunk_types: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """搜索相關分塊"""
        results = self.indexer.search(
            query=query,
            top_k=top_k,
            filter_thread_id=thread_id,
            filter_chunk_types=chunk_types
        )
        return [r.to_dict() for r in results]
    
    def activate_hook(self, task_description: str, thread_id: Optional[str] = None) -> Optional[str]:
        """激活 pre_task_hook"""
        return self.hook_manager.activate(task_description, thread_id)
    
    def get_hook_content(self) -> Optional[str]:
        """獲取當前鉤子內容"""
        return self.hook_manager.get_hook_content()
    
    def clear_hook(self) -> bool:
        """清除鉤子"""
        return self.hook_manager.clear_hook()
    
    def stats(self) -> Dict[str, Any]:
        """獲取統計信息"""
        index_stats = self.indexer.stats()
        return {
            "vault_path": str(self.vault_path),
            "conversations_path": str(self.conversations_path),
            "index_stats": index_stats,
            "config": self.config.to_dict()
        }


def create_default_config(vault_path: str) -> DigestSyncConfig:
    """創建默認配置"""
    return DigestSyncConfig(
        vault_path=vault_path,
        conversations_path="wiki/02-Conversation-Digest",
        index_path=".digest_index",
        embedding_model=EmbeddingModel.BGE_SMALL,
        chunk_size=512,
        chunk_overlap=64,
        similarity_threshold=0.7,
        top_k=5,
        enable_pre_task_hook=True
    )
