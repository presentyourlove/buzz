"""
Obsidian Digest Sync - 向量索引器
分塊向量化存儲，支援相似度檢索
"""
import json
import pickle
import numpy as np
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime

from models import (
    SemanticChunk, VectorIndexEntry, SearchResult, DigestSyncConfig,
    EmbeddingModel
)


class VectorIndexer:
    """向量索引器 - 支援內積/餘弦相似度檢索"""
    
    def __init__(self, config: DigestSyncConfig):
        self.config = config
        self.index_path = Path(config.vault_path) / config.index_path
        self.index_path.mkdir(parents=True, exist_ok=True)
        
        self._embeddings: Dict[str, np.ndarray] = {}  # chunk_id -> embedding
        self._metadata: Dict[str, Dict[str, Any]] = {}  # chunk_id -> metadata
        self._chunk_contents: Dict[str, str] = {}  # chunk_id -> content
        self._model = None
        self._embedding_dim = 0
    
    def _load_model(self):
        """延遲加載嵌入模型"""
        if self._model is not None:
            return
        
        try:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.config.embedding_model.value)
            self._embedding_dim = self._model.get_sentence_embedding_dimension()
        except ImportError:
            # 回退：使用簡單的 TF-IDF 或哈希嵌入
            self._model = None
            self._embedding_dim = 384  # 默認維度
    
    def _get_embedding(self, text: str) -> np.ndarray:
        """獲取文本嵌入向量"""
        self._load_model()
        
        if self._model is not None:
            embedding = self._model.encode(text, normalize_embeddings=True)
            return embedding.astype(np.float32)
        
        # 回退：簡單哈希嵌入（用於測試/無依賴環境）
        return self._hash_embedding(text)
    
    def _hash_embedding(self, text: str, dim: int = 384) -> np.ndarray:
        """基於哈希的簡單嵌入（無依賴回退）"""
        import hashlib
        hash_obj = hashlib.sha256(text.encode())
        hash_bytes = hash_obj.digest()
        
        # 將哈希字節擴展到目標維度
        result = np.zeros(dim, dtype=np.float32)
        for i in range(dim):
            byte_idx = i % len(hash_bytes)
            result[i] = (hash_bytes[byte_idx] / 255.0) * 2 - 1  # 映射到 [-1, 1]
        
        # 正規化
        norm = np.linalg.norm(result)
        if norm > 0:
            result = result / norm
        return result
    
    def add_chunks(self, chunks: List[SemanticChunk]) -> int:
        """添加分塊到索引"""
        added = 0
        for chunk in chunks:
            if chunk.embedding is None:
                chunk.embedding = self._get_embedding(chunk.content).tolist()
            
            embedding = np.array(chunk.embedding, dtype=np.float32)
            self._embeddings[chunk.id] = embedding
            self._metadata[chunk.id] = {
                "chunk_type": chunk.chunk_type.value,
                "source_thread_id": chunk.source_thread_id,
                "source_message_ids": chunk.source_message_ids,
                "start_char": chunk.start_char,
                "end_char": chunk.end_char,
                "metadata": chunk.metadata,
                "created_at": chunk.created_at.isoformat()
            }
            self._chunk_contents[chunk.id] = chunk.content
            added += 1
        
        return added
    
    def search(
        self,
        query: str,
        top_k: Optional[int] = None,
        similarity_threshold: Optional[float] = None,
        filter_thread_id: Optional[str] = None,
        filter_chunk_types: Optional[List[str]] = None
    ) -> List[SearchResult]:
        """相似度搜索"""
        if not self._embeddings:
            return []
        
        top_k = top_k or self.config.top_k
        threshold = similarity_threshold or self.config.similarity_threshold
        
        query_embedding = self._get_embedding(query)
        
        # 計算相似度
        results = []
        for chunk_id, embedding in self._embeddings.items():
            # 過濾
            meta = self._metadata.get(chunk_id, {})
            if filter_thread_id and meta.get("source_thread_id") != filter_thread_id:
                continue
            if filter_chunk_types and meta.get("chunk_type") not in filter_chunk_types:
                continue
            
            # 餘弦相似度（已正規化，內積即餘弦）
            score = float(np.dot(query_embedding, embedding))
            
            if score >= threshold:
                chunk = SemanticChunk(
                    id=chunk_id,
                    content=self._chunk_contents[chunk_id],
                    chunk_type=meta.get("chunk_type", "conversation"),
                    source_thread_id=meta.get("source_thread_id", ""),
                    source_message_ids=meta.get("source_message_ids", []),
                    start_char=meta.get("start_char", 0),
                    end_char=meta.get("end_char", 0),
                    metadata=meta.get("metadata", {}),
                    embedding=embedding.tolist()
                )
                results.append(SearchResult(chunk=chunk, score=score, rank=0))
        
        # 排序並截取 top_k
        results.sort(key=lambda x: x.score, reverse=True)
        for i, r in enumerate(results[:top_k]):
            r.rank = i + 1
        
        return results[:top_k]
    
    def get_chunk(self, chunk_id: str) -> Optional[SemanticChunk]:
        """獲取單個分塊"""
        if chunk_id not in self._embeddings:
            return None
        
        meta = self._metadata[chunk_id]
        return SemanticChunk(
            id=chunk_id,
            content=self._chunk_contents[chunk_id],
            chunk_type=meta.get("chunk_type", "conversation"),
            source_thread_id=meta.get("source_thread_id", ""),
            source_message_ids=meta.get("source_message_ids", []),
            start_char=meta.get("start_char", 0),
            end_char=meta.get("end_char", 0),
            metadata=meta.get("metadata", {}),
            embedding=self._embeddings[chunk_id].tolist()
        )
    
    def remove_chunk(self, chunk_id: str) -> bool:
        """移除分塊"""
        if chunk_id in self._embeddings:
            del self._embeddings[chunk_id]
            del self._metadata[chunk_id]
            del self._chunk_contents[chunk_id]
            return True
        return False
    
    def clear_thread(self, thread_id: str) -> int:
        """清除某個 thread 的所有分塊"""
        to_remove = [
            cid for cid, meta in self._metadata.items()
            if meta.get("source_thread_id") == thread_id
        ]
        for cid in to_remove:
            self.remove_chunk(cid)
        return len(to_remove)
    
    def persist(self) -> bool:
        """持久化索引到磁盤"""
        try:
            # 保存嵌入矩陣
            embeddings_file = self.index_path / "embeddings.npy"
            if self._embeddings:
                ids = list(self._embeddings.keys())
                matrix = np.stack([self._embeddings[cid] for cid in ids])
                np.save(embeddings_file, matrix)
                
                # 保存 ID 映射
                with open(self.index_path / "embedding_ids.json", 'w', encoding='utf-8') as f:
                    json.dump(ids, f, ensure_ascii=False)
            
            # 保存元數據
            with open(self.index_path / "metadata.json", 'w', encoding='utf-8') as f:
                json.dump(self._metadata, f, ensure_ascii=False, indent=2)
            
            # 保存內容
            with open(self.index_path / "contents.json", 'w', encoding='utf-8') as f:
                json.dump(self._chunk_contents, f, ensure_ascii=False, indent=2)
            
            # 保存配置
            with open(self.index_path / "config.json", 'w', encoding='utf-8') as f:
                json.dump(self.config.to_dict(), f, ensure_ascii=False, indent=2)
            
            return True
        except Exception as e:
            print(f"持久化失敗: {e}")
            return False
    
    def load(self) -> bool:
        """從磁盤加載索引"""
        try:
            # 加載配置
            config_file = self.index_path / "config.json"
            if config_file.exists():
                with open(config_file, 'r', encoding='utf-8') as f:
                    saved_config = json.load(f)
            
            # 加載嵌入
            embeddings_file = self.index_path / "embeddings.npy"
            ids_file = self.index_path / "embedding_ids.json"
            
            if embeddings_file.exists() and ids_file.exists():
                matrix = np.load(embeddings_file)
                with open(ids_file, 'r', encoding='utf-8') as f:
                    ids = json.load(f)
                
                for i, cid in enumerate(ids):
                    self._embeddings[cid] = matrix[i]
            
            # 加載元數據
            meta_file = self.index_path / "metadata.json"
            if meta_file.exists():
                with open(meta_file, 'r', encoding='utf-8') as f:
                    self._metadata = json.load(f)
            
            # 加載內容
            content_file = self.index_path / "contents.json"
            if content_file.exists():
                with open(content_file, 'r', encoding='utf-8') as f:
                    self._chunk_contents = json.load(f)
            
            return True
        except Exception as e:
            print(f"加載索引失敗: {e}")
            return False
    
    def stats(self) -> Dict[str, Any]:
        """獲取索引統計"""
        return {
            "total_chunks": len(self._embeddings),
            "embedding_dim": self._embedding_dim,
            "index_path": str(self.index_path),
            "threads": len(set(
                m.get("source_thread_id") for m in self._metadata.values()
            )),
            "chunk_types": list(set(
                m.get("chunk_type") for m in self._metadata.values()
            ))
        }
