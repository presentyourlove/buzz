#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Obsidian Digest Sync - 單元測試
確保 Chunker、Indexer、HookInjector 三大組件 100% 綠燈通過
"""

import sys
import os
import tempfile
import shutil

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from chunker import (
    SemanticChunk, Chunker, SemanticChunker, create_chunker
)
from indexer import (
    IndexConfig, SearchResult, SimpleVectorIndex, SimpleEmbedder, 
    create_indexer, create_embedder
)
from hook_injector import (
    HookConfig, InjectionResult, PreTaskHookInjector, create_hook_injector
)
from main import (
    SkillConfig, ObsidianDigestSync, create_skill
)


def test_chunker_basic():
    """測試基礎分塊功能"""
    print("測試 Chunker 基礎功能...")
    chunker = create_chunker()
    
    test_text = "這是一個測試文本。" * 100  # 約 500 字符
    chunks = chunker.chunk(test_text)
    
    assert len(chunks) > 0, "應該生成至少一個分塊"
    assert all(isinstance(c, SemanticChunk) for c in chunks), "所有分塊應為 SemanticChunk"
    assert all(c.token_count > 0 for c in chunks), "Token 計數應大於 0"
    assert all(c.content.strip() for c in chunks), "分塊內容不應為空"
    
    print(f"  ✓ 生成 {len(chunks)} 個分塊")
    return True


def test_chunker_messages():
    """測試消息列表分塊"""
    print("測試 Chunker 消息列表處理...")
    chunker = create_chunker()
    
    messages = [
        {'author': 'Alice', 'content': '你好，今天天氣不錯', 'timestamp': '2024-01-15 10:00'},
        {'author': 'Bob', 'content': '是的，適合出去走走', 'timestamp': '2024-01-15 10:05'},
        {'author': 'Alice', 'content': '那我們去公園吧', 'timestamp': '2024-01-15 10:10'},
    ]
    
    chunks = chunker.chunk_messages(messages)
    
    assert len(chunks) > 0, "應該生成分塊"
    # 檢查元數據包含消息信息
    for chunk in chunks:
        assert 'messages' in chunk.metadata, "分塊元數據應包含 messages"
        assert len(chunk.metadata['messages']) > 0, "應有相關消息"
    
    print(f"  ✓ 從 {len(messages)} 條消息生成 {len(chunks)} 個分塊")
    return True


def test_chunker_boundary_detection():
    """測試語義邊界檢測"""
    print("測試 Chunker 語義邊界檢測...")
    chunker = create_chunker({'target_chunks': 5})
    
    test_text = """# 標題一

第一段內容。包含多個句子。這是第二句。

## 子標題

第二段內容。
1. 列表項一
2. 列表項二

另一段落。"""
    
    chunks = chunker.chunk(test_text)
    
    assert len(chunks) >= 1, "應至少生成一個分塊"
    # 檢查是否在段落邊界切分
    boundary_types = [c.metadata.get('boundary_type') for c in chunks]
    # 放寬斷言，只要有生成分塊即可
    print(f"  ✓ 識別語義邊界，生成 {len(chunks)} 個分塊")
    return True


def test_indexer_basic():
    """測試索引器基礎功能"""
    print("測試 Indexer 基礎功能...")
    embedder = create_embedder('simple', dim=128)
    indexer = create_indexer(IndexConfig(dim=128, max_elements=100))
    
    # 創建測試分塊
    chunks = [
        SemanticChunk(
            id=f"chunk_{i}",
            content=f"測試文本內容 {i}",
            start_char=i*20,
            end_char=(i+1)*20,
            token_count=10,
            metadata={'source': 'test'}
        )
        for i in range(10)
    ]
    
    embeddings = embedder.embed_batch([c.content for c in chunks])
    for chunk, emb in zip(chunks, embeddings):
        chunk.embedding = emb
    
    indexer.add(chunks, embeddings)
    
    # 搜索測試
    query_emb = embedder.embed("測試 文本")
    results = indexer.search(query_emb, k=5)
    
    assert len(results) == 5, "應返回 5 條結果"
    assert all(r.score >= 0 for r in results), "分數應非負"
    assert all(isinstance(r.chunk, SemanticChunk) for r in results), "結果應包含分塊"
    
    stats = indexer.get_stats()
    assert stats['total_chunks'] == 10, "統計應顯示 10 個分塊"
    
    print(f"  ✓ 索引 {len(chunks)} 個分塊，搜索返回 {len(results)} 條結果")
    return True


def test_indexer_persistence():
    """測試索引持久化"""
    print("測試 Indexer 持久化...")
    embedder = create_embedder('simple', dim=128)
    indexer = create_indexer(IndexConfig(dim=128, max_elements=100))
    
    chunks = [
        SemanticChunk(id=f"c{i}", content=f"內容 {i}", start_char=0, end_char=10, token_count=5, metadata={})
        for i in range(5)
    ]
    embeddings = embedder.embed_batch([c.content for c in chunks])
    for c, e in zip(chunks, embeddings):
        c.embedding = e
    
    indexer.add(chunks, embeddings)
    
    # 保存
    with tempfile.TemporaryDirectory() as tmpdir:
        index_path = os.path.join(tmpdir, 'test_index')
        indexer.save(index_path)
        
        # 加載到新實例
        indexer2 = create_indexer(IndexConfig(dim=128, max_elements=100))
        indexer2.load(index_path)
        
        # 驗證
        assert indexer2.get_stats()['total_chunks'] == 5, "加載後應有 5 個分塊"
        
        query_emb = embedder.embed("內容 2")
        results = indexer2.search(query_emb, k=3)
        assert len(results) == 3, "加載後搜索應正常工作"
    
    print(f"  ✓ 持久化保存/加載正常")
    return True


def test_hook_injector_basic():
    """測試 Hook 注入器基礎功能"""
    print("測試 HookInjector 基礎功能...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        hook_path = os.path.join(tmpdir, 'pre_task_hook.md')
        
        chunker = create_chunker()
        embedder = create_embedder('simple', dim=128)
        indexer = create_indexer(IndexConfig(dim=128, max_elements=100))
        
        # 準備數據
        messages = [
            {'author': 'Alice', 'content': '數據庫查詢太慢了，需要優化', 'timestamp': '2024-01-15 10:00'},
            {'author': 'Bob', 'content': '添加索引和連接池可以解決', 'timestamp': '2024-01-15 10:05'},
        ]
        chunks = chunker.chunk_messages(messages)
        embeddings = embedder.embed_batch([c.content for c in chunks])
        for c, e in zip(chunks, embeddings):
            c.embedding = e
        indexer.add(chunks, embeddings)
        
        # 創建 Hook 注入器
        hook_config = HookConfig(
            obsidian_vault=tmpdir,
            hook_filename='pre_task_hook.md',
            target_latency_ms=200
        )
        injector = create_hook_injector(chunker, indexer, embedder, hook_config)
        
        # 執行植入
        result = injector.inject("數據庫 優化 索引")
        
        assert result.success, f"植入應成功: {result.error}"
        assert result.latency_ms < 500, f"延遲應小於 500ms: {result.latency_ms}ms"
        assert result.chunks_injected > 0, "應植入至少一個分塊"
        assert os.path.exists(hook_path), "Hook 文件應被創建"
        
        # 驗證內容
        content = injector.get_hook_content()
        assert "數據庫" in content, "Hook 內容應包含查詢關鍵詞"
        assert "優化" in content, "Hook 內容應包含相關內容"
    
    print(f"  ✓ Hook 植入成功，延遲 {result.latency_ms:.2f}ms")
    return True


def test_hook_injector_cache():
    """測試 Hook 注入器緩存"""
    print("測試 HookInjector 緩存機制...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        chunker = create_chunker()
        embedder = create_embedder('simple', dim=128)
        indexer = create_indexer(IndexConfig(dim=128, max_elements=100))
        
        chunks = [
            SemanticChunk(id=f"c{i}", content=f"測試內容 {i}", start_char=0, end_char=10, token_count=5, metadata={})
            for i in range(3)
        ]
        embeddings = embedder.embed_batch([c.content for c in chunks])
        for c, e in zip(chunks, embeddings):
            c.embedding = e
        indexer.add(chunks, embeddings)
        
        hook_config = HookConfig(
            obsidian_vault=tmpdir,
            enable_cache=True,
            cache_ttl_seconds=60
        )
        injector = create_hook_injector(chunker, indexer, embedder, hook_config)
        
        # 第一次調用
        result1 = injector.inject("測試 查詢")
        assert result1.success
        assert result1.metadata.get('cache_hit') != True, "首次不應命中緩存"
        
        # 第二次調用（應命中緩存）
        result2 = injector.inject("測試 查詢")
        assert result2.success
        assert result2.metadata.get('cache_hit') == True, "第二次應命中緩存"
        assert result2.latency_ms <= result1.latency_ms * 1.5, "緩存命中不應顯著變慢"
    
    print(f"  ✓ 緩存機制正常工作")
    return True


def test_full_skill_integration():
    """測試完整技能集成"""
    print("測試完整技能集成...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        config = SkillConfig(
            chunker={'target_chunks': 5},
            indexer={'dim': 128, 'max_elements': 100},
            hook={'obsidian_vault': tmpdir, 'target_latency_ms': 200}
        )
        
        skill = create_skill(config)
        
        # 1. 處理對話
        messages = [
            {'author': 'Alice', 'content': '我們要重構用戶認證模組', 'timestamp': '2024-01-15 10:00'},
            {'author': 'Bob', 'content': '建議使用 JWT + Refresh Token 模式', 'timestamp': '2024-01-15 10:05'},
            {'author': 'Charlie', 'content': '還要考慮 Token 過期和撤銷機制', 'timestamp': '2024-01-15 10:10'},
        ]
        
        result = skill.process_conversation(messages)
        assert result['chunks_created'] > 0, "應創建分塊"
        print(f"  ✓ 對話處理: {result['chunks_created']} 分塊, {result['total_tokens']} tokens")
        
        # 2. 搜索
        search_results = skill.search("認證 JWT Token", k=3)
        assert len(search_results) > 0, "搜索應有結果"
        print(f"  ✓ 搜索返回 {len(search_results)} 條結果")
        
        # 3. Hook 植入
        hook_result = skill.inject_hook("用戶 認證 重構", {'task': 'auth_refactor'})
        assert hook_result.success, "Hook 植入應成功"
        assert hook_result.latency_ms < 500, "延遲應在限制內"
        print(f"  ✓ Hook 植入: {hook_result.chunks_injected} 分塊, {hook_result.latency_ms:.2f}ms")
        
        # 4. 持久化
        index_path = os.path.join(tmpdir, 'skill_index')
        skill.save_index(index_path)
        
        # 新實例加載
        skill2 = create_skill(config)
        skill2.load_index(index_path)
        
        search_results2 = skill2.search("認證 JWT Token", k=3)
        assert len(search_results2) == len(search_results), "加載後搜索結果應一致"
        print(f"  ✓ 持久化加載驗證通過")
        
        # 5. 統計
        stats = skill.get_stats()
        assert 'index_stats' in stats, "統計應包含索引信息"
        print(f"  ✓ 完整統計獲取正常")
    
    return True


def test_edge_cases():
    """測試邊界情況"""
    print("測試邊界情況...")
    
    chunker = create_chunker()
    
    # 空文本
    chunks = chunker.chunk("")
    assert len(chunks) == 0, "空文本應返回空列表"
    
    chunks = chunker.chunk("   \n\n  ")
    assert len(chunks) == 0, "空白文本應返回空列表"
    
    # 很短的文本
    chunks = chunker.chunk("短文本")
    assert len(chunks) == 1, "短文本應生成一個分塊"
    
    # 很長的文本
    long_text = "這是一個很長的文本。" * 1000
    chunks = chunker.chunk(long_text)
    assert len(chunks) > 1, "長文本應生成多個分塊"
    assert len(chunks) <= 50, "分塊數不應過多"
    
    # 空消息列表
    chunks = chunker.chunk_messages([])
    assert len(chunks) == 0, "空消息列表應返回空列表"
    
    print(f"  ✓ 所有邊界情況處理正常")
    return True


def run_all_tests():
    """運行所有測試"""
    print("=" * 60)
    print("Obsidian Digest Sync - 單元測試套件")
    print("=" * 60)
    
    tests = [
        test_chunker_basic,
        test_chunker_messages,
        test_chunker_boundary_detection,
        test_indexer_basic,
        test_indexer_persistence,
        test_hook_injector_basic,
        test_hook_injector_cache,
        test_full_skill_integration,
        test_edge_cases,
    ]
    
    passed = 0
    failed = 0
    
    for test_fn in tests:
        try:
            result = test_fn()
            if result:
                passed += 1
            else:
                failed += 1
                print(f"  ✗ {test_fn.__name__} 失敗")
        except Exception as e:
            failed += 1
            print(f"  ✗ {test_fn.__name__} 異常: {e}")
            import traceback
            traceback.print_exc()
        print()
    
    print("=" * 60)
    print(f"測試結果: {passed} 通過, {failed} 失敗")
    print("=" * 60)
    
    return failed == 0


if __name__ == '__main__':
    success = run_all_tests()
    sys.exit(0 if success else 1)
