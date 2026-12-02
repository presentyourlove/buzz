#!/usr/bin/env python3
"""
Obsidian Digest Sync - CLI 入口
語義分塊 + 向量索引 + pre_task_hook 冷記憶植入三位一體

用法:
    python -m src.main --vault /path/to/vault sync [--force]
    python -m src.main --vault /path/to/vault sync-thread <thread_id>
    python -m src.main --vault /path/to/vault search "查詢關鍵詞" [--top-k 5]
    python -m src.main --vault /path/to/vault hook "任務描述" [--thread-id <id>]
    python -m src.main --vault /path/to/vault stats
"""
import sys
import argparse
import json
from pathlib import Path

# 動態添加路徑
CURRENT_DIR = Path(__file__).parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

from digest_sync import DigestSync, create_default_config
from models import DigestSyncConfig, EmbeddingModel


def setup_config(args) -> DigestSyncConfig:
    """從參數創建配置"""
    config = create_default_config(args.vault)
    
    if args.conversations_path:
        config.conversations_path = args.conversations_path
    if args.index_path:
        config.index_path = args.index_path
    if args.embedding_model:
        config.embedding_model = EmbeddingModel(args.embedding_model)
    if args.chunk_size:
        config.chunk_size = args.chunk_size
    if args.chunk_overlap:
        config.chunk_overlap = args.chunk_overlap
    if args.similarity_threshold:
        config.similarity_threshold = args.similarity_threshold
    if args.top_k:
        config.top_k = args.top_k
    if args.disable_hook:
        config.enable_pre_task_hook = False
    
    return config


def cmd_sync(args):
    """全量同步命令"""
    config = setup_config(args)
    sync = DigestSync(config)
    
    print(f"🔄 開始全量同步: {config.vault_path}")
    report = sync.sync_all(force_reindex=args.force)
    
    print(f"✅ 同步完成")
    print(f"   線程數: {report.total_threads}")
    print(f"   訊息數: {report.total_messages}")
    print(f"   創建分塊: {report.chunks_created}")
    print(f"   索引分塊: {report.chunks_indexed}")
    print(f"   耗時: {report.duration_ms}ms")
    
    if report.errors:
        print(f"   ⚠️  錯誤: {len(report.errors)}")
        for err in report.errors[:5]:
            print(f"      - {err}")
    
    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    
    return 0 if not report.errors else 1


def cmd_sync_thread(args):
    """單線程同步命令"""
    config = setup_config(args)
    sync = DigestSync(config)
    
    print(f"🔄 同步線程: {args.thread_id}")
    report = sync.sync_thread(args.thread_id)
    
    print(f"✅ 同步完成")
    print(f"   訊息數: {report.total_messages}")
    print(f"   創建分塊: {report.chunks_created}")
    print(f"   索引分塊: {report.chunks_indexed}")
    print(f"   耗時: {report.duration_ms}ms")
    
    if report.errors:
        print(f"   ⚠️  錯誤: {len(report.errors)}")
        for err in report.errors:
            print(f"      - {err}")
    
    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    
    return 0 if not report.errors else 1


def cmd_search(args):
    """搜索命令"""
    config = setup_config(args)
    sync = DigestSync(config)
    
    print(f"🔍 搜索: {args.query}")
    results = sync.search(
        query=args.query,
        top_k=args.top_k,
        thread_id=args.thread_id,
        chunk_types=args.chunk_types.split(',') if args.chunk_types else None
    )
    
    print(f"📋 找到 {len(results)} 個結果:")
    for r in results:
        chunk = r['chunk']
        print(f"  #{r['rank']} (分數: {r['score']:.4f}) [{chunk['chunk_type']}] {chunk['content'][:100]}...")
        print(f"      ID: {chunk['id']} | Thread: {chunk['source_thread_id']}")
    
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    
    return 0


def cmd_hook(args):
    """激活 pre_task_hook"""
    config = setup_config(args)
    sync = DigestSync(config)
    
    print(f"🪝 激活冷記憶鉤子: {args.task_description[:50]}...")
    result = sync.activate_hook(args.task_description, args.thread_id)
    
    if result:
        print("✅ 鉤子已激活，上下文已注入")
        print(result)
    else:
        print("⚠️  無相關冷記憶或鉤子未啟用")
    
    return 0


def cmd_stats(args):
    """統計命令"""
    config = setup_config(args)
    sync = DigestSync(config)
    
    stats = sync.stats()
    print(f"📊 統計信息:")
    print(f"   Vault: {stats['vault_path']}")
    print(f"   對話目錄: {stats['conversations_path']}")
    print(f"   索引統計: {stats['index_stats']}")
    
    if args.json:
        print(json.dumps(stats, ensure_ascii=False, indent=2))
    
    return 0


def main():
    parser = argparse.ArgumentParser(
        description="Obsidian Digest Sync - 語義分塊 + 向量索引 + 冷記憶植入",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    
    # 全局參數
    parser.add_argument('--vault', required=True, help='Obsidian Vault 路徑')
    parser.add_argument('--conversations-path', default='wiki/02-Conversation-Digest', help='對話摘要相對路徑')
    parser.add_argument('--index-path', default='.digest_index', help='索引存儲相對路徑')
    parser.add_argument('--embedding-model', choices=[m.value for m in EmbeddingModel], help='嵌入模型')
    parser.add_argument('--chunk-size', type=int, help='分塊大小')
    parser.add_argument('--chunk-overlap', type=int, help='分塊重疊')
    parser.add_argument('--similarity-threshold', type=float, help='相似度閾值')
    parser.add_argument('--top-k', type=int, help='返回結果數')
    parser.add_argument('--disable-hook', action='store_true', help='禁用 pre_task_hook')
    parser.add_argument('--json', action='store_true', help='輸出 JSON 格式')
    
    subparsers = parser.add_subparsers(dest='command', required=True)
    
    # sync 命令
    sync_parser = subparsers.add_parser('sync', help='全量同步所有對話摘要')
    sync_parser.add_argument('--force', action='store_true', help='強制重建索引')
    
    # sync-thread 命令
    thread_parser = subparsers.add_parser('sync-thread', help='同步單個線程')
    thread_parser.add_argument('thread_id', help='線程 ID')
    
    # search 命令
    search_parser = subparsers.add_parser('search', help='搜索相關分塊')
    search_parser.add_argument('query', help='搜索查詢')
    search_parser.add_argument('--thread-id', help='限定線程')
    search_parser.add_argument('--chunk-types', help='限定塊類型（逗號分隔）')
    
    # hook 命令
    hook_parser = subparsers.add_parser('hook', help='激活 pre_task_hook 冷記憶植入')
    hook_parser.add_argument('task_description', help='任務描述')
    hook_parser.add_argument('--thread-id', help='線程 ID')
    
    # stats 命令
    subparsers.add_parser('stats', help='顯示統計信息')
    
    args = parser.parse_args()
    
    # 分派命令
    commands = {
        'sync': cmd_sync,
        'sync-thread': cmd_sync_thread,
        'search': cmd_search,
        'hook': cmd_hook,
        'stats': cmd_stats
    }
    
    return commands[args.command](args)


if __name__ == '__main__':
    sys.exit(main())
