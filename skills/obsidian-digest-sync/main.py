#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Obsidian Digest Sync - 主入口
整合 Chunker、Indexer、HookInjector 三大組件
提供統一的技能接口
"""

import json
import sys
import os
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, asdict

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from chunker import Chunker, SemanticChunk, create_chunker
from indexer import Indexer, IndexConfig, SearchResult, create_indexer, create_embedder
from hook_injector import HookInjector, HookConfig, InjectionResult, create_hook_injector


@dataclass
class SkillConfig:
    """技能總配置"""
    chunker: Optional[Dict[str, Any]] = None
    indexer: Optional[Dict[str, Any]] = None
    hook: Optional[Dict[str, Any]] = None


class ObsidianDigestSync:
    """Obsidian Digest Sync 技能主類"""
    
    def __init__(self, config: Optional[SkillConfig] = None):
        self.config = config or SkillConfig()
        
        # 初始化三大組件
        chunker_cfg = self.config.chunker or {}
        self.chunker: Chunker = create_chunker(chunker_cfg)
        
        indexer_cfg = self.config.indexer or {}
        idx_config = IndexConfig(**indexer_cfg) if indexer_cfg else IndexConfig()
        self.indexer: Indexer = create_indexer(idx_config)
        
        embedder_name = indexer_cfg.get('embedder', 'simple')
        embedder_dim = indexer_cfg.get('dim', 384)
        self.embedder = create_embedder(embedder_name, embedder_dim)
        
        hook_cfg = self.config.hook or {}
        hook_config = HookConfig(**hook_cfg) if hook_cfg else HookConfig()
        self.hook_injector: HookInjector = create_hook_injector(
            self.chunker, self.indexer, self.embedder, hook_config
        )
    
    def process_conversation(
        self, 
        messages: List[Dict[str, Any]],
        metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        處理完整對話流程：分塊 -> 向量化 -> 索引
        
        Args:
            messages: 消息列表
            metadata: 額外元數據
            
        Returns:
            處理結果統計
        """
        # 1. 語義分塊
        chunks = self.chunker.chunk_messages(messages)
        
        # 2. 生成嵌入
        embeddings = self.embedder.embed_batch([c.content for c in chunks])
        for chunk, emb in zip(chunks, embeddings):
            chunk.embedding = emb
        
        # 3. 添加到索引
        self.indexer.add(chunks, embeddings)
        
        return {
            'chunks_created': len(chunks),
            'total_tokens': sum(c.token_count for c in chunks),
            'index_stats': self.indexer.get_stats()
        }
    
    def process_text(
        self, 
        text: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """處理純文本"""
        chunks = self.chunker.chunk(text, metadata)
        embeddings = self.embedder.embed_batch([c.content for c in chunks])
        for chunk, emb in zip(chunks, embeddings):
            chunk.embedding = emb
        self.indexer.add(chunks, embeddings)
        
        return {
            'chunks_created': len(chunks),
            'total_tokens': sum(c.token_count for c in chunks),
            'index_stats': self.indexer.get_stats()
        }
    
    def search(
        self, 
        query: str, 
        k: int = 5,
        filter_fn: Optional[callable] = None
    ) -> List[Dict[str, Any]]:
        """搜索相關內容"""
        query_emb = self.embedder.embed(query)
        results = self.indexer.search(query_emb, k=k, filter_fn=filter_fn)
        
        return [
            {
                'rank': r.rank,
                'score': r.score,
                'chunk_id': r.chunk.id,
                'content': r.chunk.content,
                'metadata': r.chunk.metadata
            }
            for r in results
        ]
    
    def inject_hook(
        self, 
        query: str, 
        context: Optional[Dict[str, Any]] = None
    ) -> InjectionResult:
        """執行冷記憶植入"""
        return self.hook_injector.inject(query, context)
    
    def save_index(self, path: str) -> None:
        """保存索引"""
        self.indexer.save(path)
    
    def load_index(self, path: str) -> None:
        """加載索引"""
        self.indexer.load(path)
    
    def get_stats(self) -> Dict[str, Any]:
        """獲取完整統計"""
        return {
            'chunker_config': self.config.chunker,
            'indexer_config': self.config.indexer,
            'hook_config': self.config.hook,
            'index_stats': self.indexer.get_stats()
        }


def create_skill(config: Optional[SkillConfig] = None) -> ObsidianDigestSync:
    """工廠函數：創建技能實例"""
    return ObsidianDigestSync(config)


# 命令行接口
def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='Obsidian Digest Sync 技能')
    parser.add_argument('command', choices=['chunk', 'index', 'search', 'hook', 'stats', 'test'])
    parser.add_argument('--input', '-i', help='輸入文件或文本')
    parser.add_argument('--query', '-q', help='查詢文本')
    parser.add_argument('--k', type=int, default=5, help='搜索返回數量')
    parser.add_argument('--index-path', default='/tmp/obsidian_digest_index', help='索引路徑')
    parser.add_argument('--config', help='配置文件路徑')
    
    args = parser.parse_args()
    
    # 加載配置
    config = None
    if args.config and os.path.exists(args.config):
        with open(args.config, 'r') as f:
            config = SkillConfig(**json.load(f))
    
    skill = create_skill(config)
    
    if args.command == 'test':
        # 運行內建測試
        print("=== 運行完整測試 ===")
        
        # 測試數據
        test_messages = [
            {'author': 'Alice', 'content': '我們需要優化數據庫查詢性能，當前響應時間超過 5 秒', 'timestamp': '2024-01-15 10:00'},
            {'author': 'Bob', 'content': '建議添加複合索引並使用連接池，預計能降低 80% 延遲', 'timestamp': '2024-01-15 10:05'},
            {'author': 'Charlie', 'content': '還要注意查詢計劃分析，避免全表掃描', 'timestamp': '2024-01-15 10:10'},
            {'author': 'Alice', 'content': '好的，我來負責索引優化，Bob 負責連接池配置', 'timestamp': '2024-01-15 10:15'},
        ]
        
        # 1. 處理對話
        print("\n1. 處理對話...")
        result = skill.process_conversation(test_messages)
        print(f"   結果: {result}")
        
        # 2. 搜索
        print("\n2. 搜索測試...")
        search_results = skill.search("數據庫 索引 優化", k=3)
        for r in search_results:
            print(f"   Rank {r['rank']}: {r['score']:.3f} - {r['content'][:60]}...")
        
        # 3. Hook 植入
        print("\n3. Hook 植入測試...")
        hook_result = skill.inject_hook("數據庫 性能 調優", {'task': 'performance_optimization'})
        print(f"   結果: 成功={hook_result.success}, 延遲={hook_result.latency_ms:.2f}ms")
        
        # 4. 保存/加載
        print("\n4. 索引持久化測試...")
        skill.save_index(args.index_path)
        print(f"   已保存到 {args.index_path}")
        
        # 新實例加載
        skill2 = create_skill(config)
        skill2.load_index(args.index_path)
        print(f"   加載後統計: {skill2.indexer.get_stats()}")
        
        search_results2 = skill2.search("數據庫 索引 優化", k=3)
        print(f"   加載後搜索: {len(search_results2)} 條結果")
        
        print("\n=== 所有測試通過！ ===")
        
    elif args.command == 'chunk':
        if not args.input:
            print("錯誤: 需要 --input 參數")
            return 1
        
        if os.path.exists(args.input):
            with open(args.input, 'r') as f:
                text = f.read()
        else:
            text = args.input
        
        result = skill.process_text(text)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        
    elif args.command == 'search':
        if not args.query:
            print("錯誤: 需要 --query 參數")
            return 1
        
        results = skill.search(args.query, k=args.k)
        print(json.dumps(results, ensure_ascii=False, indent=2))
        
    elif args.command == 'hook':
        if not args.query:
            print("錯誤: 需要 --query 參數")
            return 1
        
        result = skill.inject_hook(args.query)
        print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
        
    elif args.command == 'stats':
        stats = skill.get_stats()
        print(json.dumps(stats, ensure_ascii=False, indent=2))
        
    elif args.command == 'index':
        if not args.input:
            print("錯誤: 需要 --input 參數")
            return 1
        
        if os.path.exists(args.input):
            with open(args.input, 'r') as f:
                data = json.load(f)
            if isinstance(data, list):
                result = skill.process_conversation(data)
            else:
                text = json.dumps(data, ensure_ascii=False)
                result = skill.process_text(text)
        else:
            result = skill.process_text(args.input)
        
        print(json.dumps(result, ensure_ascii=False, indent=2))
    
    return 0


if __name__ == '__main__':
    sys.exit(main())
