"""
Obsidian Digest Sync - 語義分塊器
將對話摘要按語義邊界切分為語義分塊
"""
import re
import hashlib
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime

from models import (
    SemanticChunk, ChunkType, DigestSyncConfig, ConversationDigest
)


class SemanticChunker:
    """語義分塊器 - 基於語義邊界進行智能分塊"""
    
    # 語義邊界標記模式
    BOUNDARY_PATTERNS = [
        r'^##\s+.+$',           # 二級標題
        r'^###\s+.+$',          # 三級標題
        r'^\*\*\s*(決策|決議|決定)\s*:',  # 決策標記
        r'^\*\*\s*(行動|待辦|Action)\s*:', # 行動項目標記
        r'^\*\*\s*(背景|上下文|Context)\s*:', # 上下文標記
        r'^---+$',              # 分隔線
        r'^\[.+\]\(.+\)$',      # 鏈接行
    ]
    
    def __init__(self, config: DigestSyncConfig):
        self.config = config
        self.chunk_size = config.chunk_size
        self.chunk_overlap = config.chunk_overlap
        self._boundary_regex = re.compile('|'.join(self.BOUNDARY_PATTERNS), re.MULTILINE)
    
    def chunk_conversation(self, digest: 'ConversationDigest') -> List[SemanticChunk]:
        """將對話摘要分塊"""
        chunks = []
        content = digest.content
        
        # 1. 先按語義邊界分割
        sections = self._split_by_semantic_boundaries(content)
        
        # 2. 對每個 section 進行細粒度分塊
        for section in sections:
            section_chunks = self._chunk_section(section, digest)
            chunks.extend(section_chunks)
        
        return chunks
    
    def _split_by_semantic_boundaries(self, content: str) -> List[Dict[str, Any]]:
        """按語義邊界分割內容"""
        matches = list(self._boundary_regex.finditer(content))
        
        if not matches:
            return [{
                "content": content,
                "chunk_type": ChunkType.CONVERSATION,
                "start": 0,
                "end": len(content)
            }]
        
        sections = []
        prev_end = 0
        
        for match in matches:
            # 添加前一段
            if match.start() > prev_end:
                section_content = content[prev_end:match.start()].strip()
                if section_content:
                    sections.append({
                        "content": section_content,
                        "chunk_type": self._infer_chunk_type(content[prev_end:match.start()]),
                        "start": prev_end,
                        "end": match.start()
                    })
            
            # 添加邊界行本身作為新 section 開始
            prev_end = match.start()
        
        # 最後一段
        if prev_end < len(content):
            section_content = content[prev_end:].strip()
            if section_content:
                sections.append({
                    "content": section_content,
                    "chunk_type": self._infer_chunk_type(content[prev_end:]),
                    "start": prev_end,
                    "end": len(content)
                })
        
        return sections
    
    def _infer_chunk_type(self, content: str) -> ChunkType:
        """推斷塊類型"""
        content_lower = content.lower()
        if any(kw in content_lower for kw in ['決策', '決議', '決定', 'decision', '決策:']):
            return ChunkType.DECISION
        if any(kw in content_lower for kw in ['行動', '待辦', 'action', 'todo', '行動:']):
            return ChunkType.ACTION_ITEM
        if any(kw in content_lower for kw in ['背景', '上下文', 'context', '背景:']):
            return ChunkType.CONTEXT
        if any(kw in content_lower for kw in ['技術', '實作', '代碼', 'api', 'technical', '代碼:']):
            return ChunkType.TECHNICAL
        return ChunkType.CONVERSATION
    
    def _chunk_section(self, section: Dict[str, Any], digest: 'ConversationDigest') -> List[SemanticChunk]:
        """對單個 section 進行細粒度分塊"""
        content = section["content"]
        chunk_type = section["chunk_type"]
        base_start = section["start"]
        
        if len(content) <= self.chunk_size:
            return [self._create_chunk(
                content=content,
                chunk_type=chunk_type,
                source_thread_id=digest.thread_id,
                source_message_ids=digest.message_ids,
                start_char=base_start,
                end_char=base_start + len(content)
            )]
        
        # 滑動窗口分塊
        chunks = []
        start = 0
        chunk_index = 0
        
        while start < len(content):
            end = min(start + self.chunk_size, len(content))
            
            # 嘗試在句子邊界截斷
            if end < len(content):
                # 向前找句號、換行符
                for sep in ['。', '\n', '. ', '! ', '? ']:
                    sep_pos = content.rfind(sep, start, end)
                    if sep_pos > start:
                        end = sep_pos + len(sep)
                        break
            
            chunk_content = content[start:end].strip()
            if chunk_content:
                chunk = self._create_chunk(
                    content=chunk_content,
                    chunk_type=chunk_type,
                    source_thread_id=digest.thread_id,
                    source_message_ids=digest.message_ids,
                    start_char=base_start + start,
                    end_char=base_start + end,
                    metadata={"chunk_index": chunk_index, "section_type": chunk_type.value}
                )
                chunks.append(chunk)
                chunk_index += 1
            
            start = end - self.chunk_overlap
            if start >= len(content):
                break
        
        return chunks
    
    def _create_chunk(
        self,
        content: str,
        chunk_type: ChunkType,
        source_thread_id: str,
        source_message_ids: List[str],
        start_char: int,
        end_char: int,
        metadata: Optional[Dict[str, Any]] = None
    ) -> SemanticChunk:
        """創建語義分塊"""
        # 生成確定性 ID
        chunk_id = hashlib.sha256(
            f"{source_thread_id}:{start_char}:{end_char}:{content[:50]}".encode()
        ).hexdigest()[:16]
        
        return SemanticChunk(
            id=chunk_id,
            content=content,
            chunk_type=chunk_type,
            source_thread_id=source_thread_id,
            source_message_ids=source_message_ids,
            start_char=start_char,
            end_char=end_char,
            metadata=metadata or {}
        )


@dataclass
class ConversationDigest:
    """對話摘要資料結構"""
    thread_id: str
    title: str
    content: str
    message_ids: List[str]
    participants: List[str]
    created_at: datetime
    updated_at: datetime
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    @classmethod
    def from_markdown_file(cls, file_path: Path) -> 'ConversationDigest':
        """從 Markdown 檔案解析對話摘要"""
        content = file_path.read_text(encoding='utf-8')
        
        # 解析 front-matter
        frontmatter = {}
        body = content
        if content.startswith('---'):
            parts = content.split('---', 2)
            if len(parts) >= 3:
                import yaml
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
        
        return cls(
            thread_id=thread_id,
            title=title,
            content=body,
            message_ids=message_ids,
            participants=participants,
            created_at=created_at,
            updated_at=updated_at,
            metadata=frontmatter
        )
