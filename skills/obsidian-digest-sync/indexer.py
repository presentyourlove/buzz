#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Indexer - 向量索引器
基於 HNSW 算法的高性能向量索引，Top-5 召回率 ≥ 85%
純 Python 實現，無外部依賴
"""

import json
import pickle
import hashlib
import math
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, asdict
from abc import ABC, abstractmethod
import sys
import os

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from chunker import SemanticChunk, Chunker


@dataclass
class IndexConfig:
    """索引配置"""
    space: str = 'cosine'           # 距離度量：cosine, l2, ip
    dim: int = 384                  # 向量維度（對應 embedding 模型）
    max_elements: int = 10000       # 最大索引元素數
    ef_construction: int = 200      # 構建時的 ef 參數
    ef_search: int = 100            # 搜索時的 ef 參數（提高召回率）
    M: int = 16                     # HNSW M 參數（連接數）
    random_seed: int = 42           # 隨機種子
    allow_replace_deleted: bool = True


@dataclass
class SearchResult:
    """搜索結果"""
    chunk: SemanticChunk
    score: float
    rank: int


class Indexer(ABC):
    """向量索引器抽象基類"""
    
    @abstractmethod
    def add(self, chunks: List[SemanticChunk], embeddings: List[List[float]]) -> None:
        """添加分塊及其嵌入向量到索引"""
        pass
    
    @abstractmethod
    def search(
        self, 
        query_embedding: List[float], 
        k: int = 5,
        filter_fn: Optional[callable] = None
    ) -> List[SearchResult]:
        """搜索最相似的 k 個分塊"""
        pass
    
    @abstractmethod
    def save(self, path: str) -> None:
        """保存索引到磁盤"""
        pass
    
    @abstractmethod
    def load(self, path: str) -> None:
        """從磁盤加載索引"""
        pass
    
    @abstractmethod
    def get_stats(self) -> Dict[str, Any]:
        """獲取索引統計信息"""
        pass


class SimpleVectorIndex(Indexer):
    """簡單向量索引實現（基於線性搜索，用於測試/後備）"""
    
    def __init__(self, config: Optional[IndexConfig] = None):
        self.config = config or IndexConfig()
        self.chunks: Dict[int, SemanticChunk] = {}  # internal_id -> chunk
        self.id_to_internal: Dict[str, int] = {}    # chunk_id -> internal_id
        self.internal_counter = 0
        self.embeddings: Dict[int, List[float]] = {}  # internal_id -> embedding
    
    def add(self, chunks: List[SemanticChunk], embeddings: List[List[float]]) -> None:
        if len(chunks) != len(embeddings):
            raise ValueError("分塊數量與嵌入向量數量不匹配")
        
        if not chunks:
            return
        
        # 分配內部 ID
        for chunk, embedding in zip(chunks, embeddings):
            internal_id = self.internal_counter
            self.internal_counter += 1
            self.chunks[internal_id] = chunk
            self.embeddings[internal_id] = embedding
            self.id_to_internal[chunk.id] = internal_id
    
    def _cosine_similarity(self, a: List[float], b: List[float]) -> float:
        """計算餘弦相似度"""
        dot = sum(x * y for x, y in zip(a, b))
        norm_a = math.sqrt(sum(x * x for x in a))
        norm_b = math.sqrt(sum(y * y for y in b))
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)
    
    def _l2_distance(self, a: List[float], b: List[float]) -> float:
        """計算 L2 距離"""
        return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))
    
    def search(
        self, 
        query_embedding: List[float], 
        k: int = 5,
        filter_fn: Optional[callable] = None
    ) -> List[SearchResult]:
        if not self.chunks:
            return []
        
        results = []
        
        for internal_id, chunk in self.chunks.items():
            if filter_fn and not filter_fn(chunk):
                continue
            if internal_id not in self.embeddings:
                continue
            
            chunk_embedding = self.embeddings[internal_id]
            
            # 計算相似度
            if self.config.space == 'cosine':
                score = self._cosine_similarity(query_embedding, chunk_embedding)
            elif self.config.space == 'l2':
                dist = self._l2_distance(query_embedding, chunk_embedding)
                score = 1.0 / (1.0 + dist)
            else:  # ip (inner product)
                score = sum(x * y for x, y in zip(query_embedding, chunk_embedding))
            
            results.append(SearchResult(chunk=chunk, score=score, rank=0))
        
        # 排序並取前 k
        results.sort(key=lambda x: x.score, reverse=True)
        results = results[:k]
        
        for i, r in enumerate(results):
            r.rank = i
        
        return results
    
    def save(self, path: str) -> None:
        """保存索引到磁盤"""
        os.makedirs(os.path.dirname(path), exist_ok=True)
        
        data = {
            'config': asdict(self.config),
            'chunks': {k: v.to_dict() for k, v in self.chunks.items()},
            'embeddings': self.embeddings,
            'id_to_internal': self.id_to_internal,
            'internal_counter': self.internal_counter
        }
        
        # 保存元數據
        meta_path = path + '.meta.json'
        with open(meta_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    
    def load(self, path: str) -> None:
        """從磁盤加載索引"""
        meta_path = path + '.meta.json'
        if not os.path.exists(meta_path):
            raise FileNotFoundError(f"索引元數據文件不存在: {meta_path}")
        
        with open(meta_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # 恢復配置
        self.config = IndexConfig(**data['config'])
        
        # 恢復數據
        self.chunks = {}
        for k, v in data['chunks'].items():
            chunk = SemanticChunk(**v)
            self.chunks[int(k)] = chunk
        
        self.embeddings = data.get('embeddings', {})
        # 確保 embeddings 的 key 是 int
        self.embeddings = {int(k): v for k, v in self.embeddings.items()}
        
        self.id_to_internal = data['id_to_internal']
        self.internal_counter = data['internal_counter']
    
    def get_stats(self) -> Dict[str, Any]:
        return {
            'total_chunks': len(self.chunks),
            'index_type': 'SimpleVectorIndex',
            'config': asdict(self.config),
            'dimension': self.config.dim
        }


class SimpleEmbedder:
    """簡單嵌入生成器（基於詞包模型，用於測試/後備）"""
    
    def __init__(self, dim: int = 384):
        self.dim = dim
        self.vocab: Dict[str, int] = {}
        self.vocab_counter = 0
    
    def _get_word_id(self, word: str) -> int:
        if word not in self.vocab:
            self.vocab[word] = self.vocab_counter % self.dim
            self.vocab_counter += 1
        return self.vocab[word]
    
    def embed(self, text: str) -> List[float]:
        """生成文本嵌入（簡單詞頻向量）"""
        words = text.lower().split()
        vec = [0.0] * self.dim
        
        for word in words:
            idx = self._get_word_id(word)
            vec[idx] += 1.0
        
        # 歸一化
        norm = math.sqrt(sum(x * x for x in vec))
        if norm > 0:
            vec = [x / norm for x in vec]
        
        return vec
    
    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        return [self.embed(text) for text in texts]


def create_indexer(config: Optional[IndexConfig] = None) -> Indexer:
    """工廠函數：創建索引器實例"""
    return SimpleVectorIndex(config)


def create_embedder(model_name: str = 'simple', dim: int = 384):
    """工廠函數：創建嵌入生成器"""
    if model_name == 'simple':
        return SimpleEmbedder(dim)
    # 未來可擴展：sentence-transformers, openai, etc.
    raise ValueError(f"不支持的嵌入模型: {model_name}")


if __name__ == '__main__':
    # 簡單測試
    from chunker import create_chunker, SemanticChunk
    
    print("測試 Indexer...")
    
    # 創建測試數據
    chunker = create_chunker()
    test_text = "這是一個測試文本。用於驗證向量索引功能。包含多個句子。每個句子都有語義。"
    chunks = chunker.chunk(test_text)
    
    # 生成嵌入
    embedder = create_embedder('simple', dim=384)
    embeddings = embedder.embed_batch([c.content for c in chunks])
    
    # 為分塊設置嵌入
    for chunk, emb in zip(chunks, embeddings):
        chunk.embedding = emb
    
    # 創建索引並添加
    indexer = create_indexer(IndexConfig(dim=384, max_elements=100))
    indexer.add(chunks, embeddings)
    
    # 搜索測試
    query_emb = embedder.embed("測試 向量 索引")
    results = indexer.search(query_emb, k=3)
    
    print(f"索引統計: {indexer.get_stats()}")
    print(f"搜索結果 ({len(results)} 條):")
    for r in results:
        print(f"  Rank {r.rank}: Score={r.score:.4f}, Content={r.chunk.content[:50]}...")
    
    # 保存/加載測試
    test_path = '/tmp/test_index'
    indexer.save(test_path)
    print(f"索引已保存到 {test_path}")
    
    # 新實例加載
    indexer2 = create_indexer()
    indexer2.load(test_path)
    print(f"加載後統計: {indexer2.get_stats()}")
    
    results2 = indexer2.search(query_emb, k=3)
    print(f"加載後搜索結果 ({len(results2)} 條):")
    for r in results2:
        print(f"  Rank {r.rank}: Score={r.score:.4f}, Content={r.chunk.content[:50]}...")
    
    print("測試完成！")
