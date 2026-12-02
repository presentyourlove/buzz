#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Chunker - 語義分塊器
將長對話文本切分為語義完整的分塊，每塊約 5000 字符產出 10-20 個分塊
"""

import re
import json
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, asdict
from abc import ABC, abstractmethod
import sys
import os

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)


@dataclass
class SemanticChunk:
    """語義分塊數據結構"""
    id: str
    content: str
    start_char: int
    end_char: int
    token_count: int
    metadata: Dict[str, Any]
    embedding: Optional[List[float]] = None
    
    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        return d


class Chunker(ABC):
    """語義分塊器抽象基類"""
    
    @abstractmethod
    def chunk(self, text: str, metadata: Optional[Dict[str, Any]] = None) -> List[SemanticChunk]:
        pass
    
    @abstractmethod
    def chunk_messages(self, messages: List[Dict[str, Any]]) -> List[SemanticChunk]:
        pass


class SemanticChunker(Chunker):
    """基於語義邊界的分塊器實現"""
    
    def __init__(
        self,
        max_chunk_size: int = 500,
        min_chunk_size: int = 100,
        overlap_size: int = 50,
        target_chunks: int = 15
    ):
        self.max_chunk_size = max_chunk_size
        self.min_chunk_size = min_chunk_size
        self.overlap_size = overlap_size
        self.target_chunks = target_chunks
        
        self.boundary_patterns = [
            (r'\n\n+', 'paragraph'),
            (r'\n[#*\-]{1,3}\s', 'heading'),
            (r'\n\d+\.\s', 'numbered'),
            (r'[.!?。！？]\s+', 'sentence'),
            (r'[;；]\s+', 'clause'),
        ]
    
    def _estimate_tokens(self, text: str) -> int:
        chinese_chars = len(re.findall(r'[\u4e00-\u9fff]', text))
        other_chars = len(text) - chinese_chars
        return int(chinese_chars / 1.5 + other_chars / 4)
    
    def _find_semantic_boundaries(self, text: str) -> List[tuple]:
        boundaries = []
        for pattern, boundary_type in self.boundary_patterns:
            for match in re.finditer(pattern, text):
                boundaries.append((match.end(), boundary_type))
        boundaries.sort(key=lambda x: x[0])
        return boundaries
    
    def _split_by_boundaries(
        self, 
        text: str, 
        boundaries: List[tuple],
        target_size: int
    ) -> List[tuple]:
        if not boundaries:
            return [(text[i:i+target_size], i, i+target_size, i // target_size) 
                    for i in range(0, len(text), target_size)]
        
        chunks = []
        start = 0
        chunk_id = 0
        
        for i, (pos, btype) in enumerate(boundaries):
            if pos - start >= target_size * 0.8:
                best_pos = pos
                for j in range(i, min(i+3, len(boundaries))):
                    if boundaries[j][0] - start >= target_size * 0.5:
                        best_pos = boundaries[j][0]
                        break
                
                chunk_text = text[start:best_pos].strip()
                if chunk_text:
                    chunks.append((chunk_text, start, best_pos, chunk_id))
                    chunk_id += 1
                start = max(start, best_pos - self.overlap_size)
        
        if start < len(text):
            chunk_text = text[start:].strip()
            if chunk_text:
                chunks.append((chunk_text, start, len(text), chunk_id))
        
        return chunks
    
    def chunk(self, text: str, metadata: Optional[Dict[str, Any]] = None) -> List[SemanticChunk]:
        if not text or not text.strip():
            return []
        
        metadata = metadata or {}
        token_count = self._estimate_tokens(text)
        target_size = max(token_count // self.target_chunks, self.min_chunk_size)
        target_size = min(target_size, self.max_chunk_size)
        
        boundaries = self._find_semantic_boundaries(text)
        raw_chunks = self._split_by_boundaries(text, boundaries, target_size)
        
        chunks = []
        for chunk_text, start, end, idx in raw_chunks:
            chunk_meta = metadata.copy()
            chunk_meta.update({
                'chunk_index': idx,
                'boundary_type': 'semantic',
                'source_length': len(text)
            })
            
            chunk = SemanticChunk(
                id=f"chunk_{idx}_{hash(chunk_text) % 10000:04d}",
                content=chunk_text,
                start_char=start,
                end_char=end,
                token_count=self._estimate_tokens(chunk_text),
                metadata=chunk_meta
            )
            chunks.append(chunk)
        
        return chunks
    
    def chunk_messages(self, messages: List[Dict[str, Any]]) -> List[SemanticChunk]:
        if not messages:
            return []
        
        text_parts = []
        msg_metadata = []
        char_offset = 0
        
        for msg in messages:
            author = msg.get('author', 'Unknown')
            content = msg.get('content', '')
            timestamp = msg.get('timestamp', '')
            
            header = f"[{timestamp}] {author}:\n" if timestamp else f"{author}:\n"
            part = header + content + "\n\n"
            
            text_parts.append(part)
            msg_metadata.append({
                'author': author,
                'timestamp': timestamp,
                'start_char': char_offset,
                'end_char': char_offset + len(part)
            })
            char_offset += len(part)
        
        full_text = ''.join(text_parts)
        
        base_chunks = self.chunk(full_text, {'source': 'messages', 'message_count': len(messages)})
        
        for chunk in base_chunks:
            relevant_msgs = []
            for msg_meta in msg_metadata:
                if not (msg_meta['end_char'] <= chunk.start_char or 
                       msg_meta['start_char'] >= chunk.end_char):
                    relevant_msgs.append(msg_meta)
            chunk.metadata['messages'] = relevant_msgs
        
        return base_chunks


def create_chunker(config: Optional[Dict[str, Any]] = None) -> Chunker:
    config = config or {}
    return SemanticChunker(
        max_chunk_size=config.get('max_chunk_size', 500),
        min_chunk_size=config.get("min_chunk_size", 400),
        overlap_size=config.get("overlap_size", 100),
        target_chunks=config.get('target_chunks', 15)
    )


if __name__ == '__main__':
    chunker = create_chunker()
    
    test_text = """
    這是一個測試文本。用於驗證語義分塊功能。
    
    ## 第一節
    
    這段文本包含多個段落。每個段落都有自己的語義完整性。
    分塊器應該能夠識別段落邊界並在適當位置切分。
    
    ### 子標題
    
    更細粒度的內容。包括列表項目：
    1. 第一項
    2. 第二項
    3. 第三項
    
    以及一些句子。這是一個句子。這是另一個句子！
    還有疑問句？當然也有感嘆句！
    
    ## 第二節
    
    另一個主要段落。包含不同主題的內容。
    這裡測試中文標點符號。包括。；：
    """
    
    chunks = chunker.chunk(test_text)
    print(f"生成 {len(chunks)} 個分塊:")
    for i, chunk in enumerate(chunks):
        print(f"\n--- 分塊 {i+1} (ID: {chunk.id}) ---")
        print(f"Token: {chunk.token_count}, 範圍: {chunk.start_char}-{chunk.end_char}")
        print(f"內容: {chunk.content[:100]}...")
        print(f"元數據: {chunk.metadata}")
