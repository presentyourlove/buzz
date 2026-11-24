/**
 * Obsidian Digest Sync - 單元測試
 * 執行方式：node test_sync.js
 * 僅測試 DigestSync 類別公共介面與配置（Mock 外部依賴）
 */

import { describe, it, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'fs/promises';
import path from 'path';
import { fileURLToPath } from 'url';
import { DigestSync } from './digest_sync.mjs';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// 測試用的暫存目錄
const TEST_VAULT = path.join(__dirname, '.test_vault');
const TEST_DAILY_FOLDER = path.join(TEST_VAULT, 'wiki/02-Conversation-Digest/Daily');

// ==================== 輔助函數 ====================
async function cleanupTestVault() {
  try {
    await fs.rm(TEST_VAULT, { recursive: true, force: true });
  } catch (e) {
    // 忽略錯誤
  }
}

async function createTestSync() {
  await cleanupTestVault();
  await fs.mkdir(TEST_DAILY_FOLDER, { recursive: true });
  
  return new DigestSync({
    vault_path: TEST_VAULT,
    output_dir: 'wiki/02-Conversation-Digest',
    enabled: true,
    sync_command: 'echo "mock sync"'  // 避免實際調用外部命令
  });
}

// ==================== 測試套件 ====================
describe('DigestSync (digest_sync.mjs)', () => {
  let sync;

  beforeEach(async () => {
    sync = await createTestSync();
    // Mock runSync 避免實際執行外部命令
    sync.runSync = async () => ({ success: true, message: 'mock sync ok' });
  });

  afterEach(async () => {
    await cleanupTestVault();
  });

  it('應正確初始化配置', () => {
    assert.strictEqual(sync.config.vault_path, TEST_VAULT);
    assert.strictEqual(sync.config.output_dir, 'wiki/02-Conversation-Digest');
    assert.strictEqual(sync.config.enabled, true);
  });

  it('getYesterday 應返回昨天日期字串 (YYYY-MM-DD)', () => {
    const yesterday = sync.getYesterday();
    const expected = new Date();
    expected.setDate(expected.getDate() - 1);
    assert.strictEqual(yesterday, expected.toISOString().slice(0, 10));
  });

  it('runOnce 應處理無訊息情況並返回成功結果（因無訊息也視為完成）', async () => {
    // Mock collector 返回空訊息
    const originalCollect = sync.collector.collect;
    sync.collector.collect = async () => ({
      date: '2026-11-22',
      message_count: 0,
      participant_count: 0,
      messages: [],
      raw_messages: []
    });
    
    const result = await sync.runOnce('2026-11-22');
    
    // 實際行為：無訊息也視為成功完成
    assert.strictEqual(result.success, true);
    assert.strictEqual(result.date, '2026-11-22');
    assert.ok(typeof result.message === 'string');
    assert.ok(result.message.includes('無訊息'));
    
    // 恢復
    sync.collector.collect = originalCollect;
  });

  it('runOnce 應接受日期參數並返回對應日期結果', async () => {
    // Mock collector
    const originalCollect = sync.collector.collect;
    sync.collector.collect = async () => ({
      date: '2026-11-20',
      message_count: 2,
      participant_count: 1,
      messages: [
        { id: 'msg-1', content: '測試 1', created_at: Math.floor(Date.now()/1000) },
        { id: 'msg-2', content: '測試 2', created_at: Math.floor(Date.now()/1000) }
      ],
      raw_messages: []
    });
    
    // Mock extractor
    const originalExtract = sync.extractor.extract;
    sync.extractor.extract = async () => ({
      key_decisions: [], architecture_consensus: [], action_items: [],
      open_questions: [], risks: [], summary: '摘要'
    });
    
    // Mock formatter
    const originalFormat = sync.formatter.format;
    sync.formatter.format = () => ({
      fileName: '2026-11-20.md', content: 'test', meta: { date: '2026-11-20', messageCount: 2 }
    });
    
    // Mock writer
    const originalWrite = sync.writer.writeDigest;
    sync.writer.writeDigest = () => ({ success: true, filePath: 'test.md' });
    
    const result = await sync.runOnce('2026-11-20');
    
    assert.strictEqual(result.success, true);
    assert.strictEqual(result.date, '2026-11-20');
    
    // 恢復
    sync.collector.collect = originalCollect;
    sync.extractor.extract = originalExtract;
    sync.formatter.format = originalFormat;
    sync.writer.writeDigest = originalWrite;
  });

  it('runBatch 應依序處理多個日期並返回結果陣列', async () => {
    // Mock collector
    const originalCollect = sync.collector.collect;
    let callCount = 0;
    sync.collector.collect = async () => {
      callCount++;
      return {
        date: `2026-11-${19 + callCount}`,
        message_count: 2,
        participant_count: 1,
        messages: [
          { id: 'msg-1', content: '測試 1', created_at: Math.floor(Date.now()/1000) },
          { id: 'msg-2', content: '測試 2', created_at: Math.floor(Date.now()/1000) }
        ],
        raw_messages: []
      };
    };
    
    // Mock extractor
    const originalExtract = sync.extractor.extract;
    sync.extractor.extract = async () => ({
      key_decisions: [], architecture_consensus: [], action_items: [],
      open_questions: [], risks: [], summary: '摘要'
    });
    
    // Mock formatter
    const originalFormat = sync.formatter.format;
    sync.formatter.format = () => ({
      fileName: 'test.md', content: 'test', meta: {}
    });
    
    // Mock writer
    const originalWrite = sync.writer.writeDigest;
    sync.writer.writeDigest = () => ({ success: true, filePath: 'test.md' });
    
    const results = await sync.runBatch('2026-11-20', '2026-11-21');
    
    assert.ok(Array.isArray(results));
    assert.strictEqual(results.length, 2);
    assert.strictEqual(callCount, 2);
    assert.strictEqual(results[0].date, '2026-11-20');
    assert.strictEqual(results[1].date, '2026-11-21');
    
    // 恢復
    sync.collector.collect = originalCollect;
    sync.extractor.extract = originalExtract;
    sync.formatter.format = originalFormat;
    sync.writer.writeDigest = originalWrite;
  });

  it('runBatch 應處理同一天的區間', async () => {
    // Mock collector
    const originalCollect = sync.collector.collect;
    sync.collector.collect = async () => ({
      date: '2026-11-20',
      message_count: 2,
      participant_count: 1,
      messages: [],
      raw_messages: []
    });
    
    const results = await sync.runBatch('2026-11-20', '2026-11-20');
    
    assert.ok(Array.isArray(results));
    assert.strictEqual(results.length, 1);
    assert.strictEqual(results[0].date, '2026-11-20');
    
    sync.collector.collect = originalCollect;
  });

  it('prepareNotification 應生成正確的通知格式', () => {
    const mockResult = {
      success: true,
      date: '2026-11-22',
      fileName: '2026-11-22.md',
      extraction: {
        key_decisions: ['決策 1', '決策 2'],
        summary: '測試摘要'
      }
    };
    
    const notification = sync.prepareNotification(mockResult);
    
    assert.ok(notification !== null);
    assert.ok(notification.content.includes('每日對話摘要已沉澱'));
    assert.ok(notification.content.includes('2026-11-22'));
    assert.ok(notification.content.includes('2026-11-22.md'));
    assert.ok(notification.content.includes('決策 1；決策 2'));
    assert.ok(Array.isArray(notification.tags));
    assert.ok(notification.tags.some(t => t[0] === 'h' && t[1] === '5ca019f6-1a27-592a-b015-4baf0eb33572'));
    assert.ok(notification.tags.some(t => t[0] === 't' && t[1] === 'buzz-digest'));
  });

  it('prepareNotification 失敗結果應返回 null', () => {
    const mockResult = {
      success: false,
      date: '2026-11-22',
      error: '測試錯誤'
    };
    
    const notification = sync.prepareNotification(mockResult);
    
    assert.strictEqual(notification, null);
  });
});

console.log('=== Obsidian Digest Sync 單元測試 ===');
console.log('運行中...\n');
