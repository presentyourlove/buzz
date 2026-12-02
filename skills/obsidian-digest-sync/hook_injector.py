#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
HookInjector - pre_task_hook 冷記憶植入器
端到端 ≤ 200ms 寫入 /opt/buzz-obsidian/pre_task_hook.md
"""

import json
import time
import hashlib
from typing import List, Dict, Any, Optional, Callable
from dataclasses import dataclass, asdict
from abc import ABC, abstractmethod
import sys
import os
from pathlib import Path

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from chunker import SemanticChunk, Chunker
from indexer import Indexer, SearchResult, create_indexer, create_embedder, IndexConfig


@dataclass
class HookConfig:
    """Hook 植入配置"""
    obsidian_vault: str = '/opt/buzz-obsidian'
    hook_filename: str = 'pre_task_hook.md'
    max_hook_size: int = 10000        # 最大 hook 文件大小（字符）
    max_chunks_per_hook: int = 5      # 每次植入的最大分塊數
    target_latency_ms: int = 200      # 目標延遲（毫秒）
    enable_cache: bool = True         # 啟用緩存
    cache_ttl_seconds: int = 300      # 緩存 TTL


@dataclass
class InjectionResult:
    """植入結果"""
    success: bool
    latency_ms: float
    chunks_injected: int
    hook_path: str
    error: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class HookInjector(ABC):
    """Hook 植入器抽象基類"""
    
    @abstractmethod
    def inject(
        self, 
        query: str, 
        context: Optional[Dict[str, Any]] = None
    ) -> InjectionResult:
        """
        執行冷記憶植入
        
        Args:
            query: 查詢文本（任務描述、關鍵詞等）
            context: 上下文信息（如當前任務類型、優先級等）
            
        Returns:
            植入結果
        """
        pass
    
    @abstractmethod
    def inject_from_chunks(
        self, 
        chunks: List[SemanticChunk],
        query: str,
        context: Optional[Dict[str, Any]] = None
    ) -> InjectionResult:
        """直接從分塊列表植入"""
        pass
    
    @abstractmethod
    def get_hook_content(self) -> str:
        """獲取當前 hook 文件內容"""
        pass


class PreTaskHookInjector(HookInjector):
    """pre_task_hook 冷記憶植入器實現"""
    
    def __init__(
        self,
        chunker: Chunker,
        indexer: Indexer,
        embedder,
        config: Optional[HookConfig] = None
    ):
        self.chunker = chunker
        self.indexer = indexer
        self.embedder = embedder
        self.config = config or HookConfig()
        
        self.hook_path = Path(self.config.obsidian_vault) / self.config.hook_filename
        self._cache: Dict[str, Tuple[float, InjectionResult]] = {}
        
        # 確保目錄存在
        self.hook_path.parent.mkdir(parents=True, exist_ok=True)
    
    def inject(
        self, 
        query: str, 
        context: Optional[Dict[str, Any]] = None
    ) -> InjectionResult:
        """執行冷記憶植入主流程"""
        start_time = time.perf_counter()
        
        try:
            # 檢查緩存
            cache_key = self._get_cache_key(query, context)
            if self.config.enable_cache and cache_key in self._cache:
                cached_time, cached_result = self._cache[cache_key]
                if time.time() - cached_time < self.config.cache_ttl_seconds:
                    cached_result.metadata = cached_result.metadata or {}
                    cached_result.metadata['cache_hit'] = True
                    return cached_result
            
            # 生成查詢嵌入
            query_embedding = self.embedder.embed(query)
            
            # 搜索相關分塊
            results = self.indexer.search(
                query_embedding, 
                k=self.config.max_chunks_per_hook
            )
            
            # 構建 hook 內容
            hook_content = self._build_hook_content(query, results, context)
            
            # 寫入文件
            self._write_hook(hook_content)
            
            latency_ms = (time.perf_counter() - start_time) * 1000
            
            result = InjectionResult(
                success=True,
                latency_ms=latency_ms,
                chunks_injected=len(results),
                hook_path=str(self.hook_path),
                metadata={
                    'query': query,
                    'context': context,
                    'chunks': [
                        {
                            'id': r.chunk.id,
                            'score': r.score,
                            'content_preview': r.chunk.content[:100]
                        }
                        for r in results
                    ]
                }
            )
            
            # 更新緩存
            if self.config.enable_cache:
                self._cache[cache_key] = (time.time(), result)
            
            return result
            
        except Exception as e:
            latency_ms = (time.perf_counter() - start_time) * 1000
            return InjectionResult(
                success=False,
                latency_ms=latency_ms,
                chunks_injected=0,
                hook_path=str(self.hook_path),
                error=str(e)
            )
    
    def inject_from_chunks(
        self, 
        chunks: List[SemanticChunk],
        query: str,
        context: Optional[Dict[str, Any]] = None
    ) -> InjectionResult:
        """直接從分塊列表植入（用於已有分塊的場景）"""
        start_time = time.perf_counter()
        
        try:
            # 為分塊生成嵌入（如果沒有）
            for chunk in chunks:
                if chunk.embedding is None:
                    chunk.embedding = self.embedder.embed(chunk.content)
            
            # 添加到索引
            embeddings = [c.embedding for c in chunks]
            self.indexer.add(chunks, embeddings)
            
            # 搜索
            query_embedding = self.embedder.embed(query)
            results = self.indexer.search(
                query_embedding, 
                k=min(self.config.max_chunks_per_hook, len(chunks))
            )
            
            # 構建並寫入 hook
            hook_content = self._build_hook_content(query, results, context)
            self._write_hook(hook_content)
            
            latency_ms = (time.perf_counter() - start_time) * 1000
            
            return InjectionResult(
                success=True,
                latency_ms=latency_ms,
                chunks_injected=len(results),
                hook_path=str(self.hook_path),
                metadata={
                    'query': query,
                    'context': context,
                    'source_chunks': len(chunks)
                }
            )
            
        except Exception as e:
            latency_ms = (time.perf_counter() - start_time) * 1000
            return InjectionResult(
                success=False,
                latency_ms=latency_ms,
                chunks_injected=0,
                hook_path=str(self.hook_path),
                error=str(e)
            )
    
    def _build_hook_content(
        self, 
        query: str, 
        results: List[SearchResult],
        context: Optional[Dict[str, Any]]
    ) -> str:
        """構建 hook 文件內容"""
        lines = [
            "# Pre-Task Hook - 冷記憶植入",
            f"",
            f"**查詢**: {query}",
            f"**時間**: {time.strftime('%Y-%m-%d %H:%M:%S')}",
            f"**上下文**: {json.dumps(context, ensure_ascii=False) if context else '無'}",
            f"**檢索到 {len(results)} 個相關分塊**",
            f"",
            f"---",
            f""
        ]
        
        for i, result in enumerate(results, 1):
            chunk = result.chunk
            lines.extend([
                f"## 相關片段 {i} (相似度: {result.score:.3f})",
                f"",
                f"**來源**: {chunk.metadata.get('source', '未知')}",
                f"**Token**: {chunk.token_count}",
                f"**位置**: {chunk.start_char}-{chunk.end_char}",
                f"",
                f"```markdown",
                chunk.content[:2000],  # 限制單個片段長度
                f"```",
                f"",
                f"---",
                f""
            ])
        
        # 確保不超過最大大小
        content = '\n'.join(lines)
        if len(content) > self.config.max_hook_size:
            content = content[:self.config.max_hook_size] + '\n\n... (內容已截斷)'
        
        return content
    
    def _write_hook(self, content: str) -> None:
        """寫入 hook 文件（原子寫入）"""
        temp_path = self.hook_path.with_suffix('.tmp')
        temp_path.write_text(content, encoding='utf-8')
        temp_path.replace(self.hook_path)
    
    def get_hook_content(self) -> str:
        """獲取當前 hook 文件內容"""
        if self.hook_path.exists():
            return self.hook_path.read_text(encoding='utf-8')
        return ""
    
    def _get_cache_key(self, query: str, context: Optional[Dict[str, Any]]) -> str:
        """生成緩存鍵"""
        key_data = query + json.dumps(context or {}, sort_keys=True)
        return hashlib.md5(key_data.encode()).hexdigest()
    
    def clear_cache(self) -> None:
        """清除緩存"""
        self._cache.clear()


def create_hook_injector(
    chunker: Chunker,
    indexer: Indexer,
    embedder,
    config: Optional[HookConfig] = None
) -> HookInjector:
    """工廠函數：創建 Hook 植入器實例"""
    return PreTaskHookInjector(chunker, indexer, embedder, config)


if __name__ == '__main__':
    # 簡單測試
    from chunker import create_chunker
    from indexer import create_indexer, create_embedder, IndexConfig
    
    print("測試 HookInjector...")
    
    # 創建組件
    chunker = create_chunker()
    embedder = create_embedder('simple', dim=384)
    indexer = create_indexer(IndexConfig(dim=384, max_elements=100))
    
    # 測試數據
    test_messages = [
        {'author': 'Alice', 'content': '我們需要優化數據庫查詢性能', 'timestamp': '2024-01-15 10:00'},
        {'author': 'Bob', 'content': '建議添加索引並使用連接池', 'timestamp': '2024-01-15 10:05'},
        {'author': 'Charlie', 'content': '還要注意查詢計劃分析', 'timestamp': '2024-01-15 10:10'},
    ]
    
    chunks = chunker.chunk_messages(test_messages)
    embeddings = embedder.embed_batch([c.content for c in chunks])
    for chunk, emb in zip(chunks, embeddings):
        chunk.embedding = emb
    
    indexer.add(chunks, embeddings)
    
    # 創建 Hook 注入器
    hook_injector = create_hook_injector(chunker, indexer, embedder)
    
    # 執行植入
    result = hook_injector.inject("數據庫 性能 優化 索引")
    
    print(f"植入結果: 成功={result.success}, 延遲={result.latency_ms:.2f}ms, 分塊數={result.chunks_injected}")
    print(f"Hook 路徑: {result.hook_path}")
    
    if result.success:
        content = hook_injector.get_hook_content()
        print(f"Hook 內容預覽:\n{content[:500]}...")
    
    print("測試完成！")
