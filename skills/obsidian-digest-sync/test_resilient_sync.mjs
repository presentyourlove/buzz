/**
 * ResilientSync 失敗重試與冪等性整合測試
 * 
 * 測試場景：
 * 1. 模擬網路錯誤：前 2 次失敗，第 3 次成功 → 驗證指數退避重試
 * 2. 相同內容再次同步 → 驗證冪等性跳過
 * 3. 內容變更後同步 → 驗證偵測變更並重新同步
 * 4. 持久化索引驗證 (新實例載入舊索引 → 仍能跳過)
 * 
 * 使用方式：
 *   node test_resilient_sync.mjs
 */

import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import crypto from 'node:crypto';
import { ResilientSync, createResilientSync } from './resilient_sync.mjs';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const TMP_ROOT = os.tmpdir();

// ============================================================
// Mock Writer：可配置失敗次數後成功 (實作 ResilientSync 需要的介面)
// ============================================================
class MockFailingWriter {
  constructor(options = {}) {
    this.failCount = options.failCount ?? 2;      // 前 N 次失敗
    this.callCount = 0;                           // 總呼叫次數
    this.shouldFail = options.shouldFail !== false; // 是否啟用失敗模擬
    this.errorMessage = options.errorMessage || '模擬網路錯誤: ECONNREFUSED';
    this.delayMs = options.delayMs ?? 10;         // 模擬寫入延遲
    this.writtenContent = null;                   // 記錄最後寫入內容
    this.writeHistory = [];                       // 完整寫入歷史
  }

  _fingerprint(content) {
    return crypto.createHash('sha256').update(content).digest('hex');
  }

  // ResilientSync 期望的介面：write(remotePath, content, meta)
  async write(remotePath, content, meta = {}) {
    this.callCount++;
    const attemptNumber = this.callCount;
    
    console.log(`  📝 [MockWriter] 呼叫 #${attemptNumber} - 目標: ${remotePath}`);
    console.log(`  📝 [MockWriter] 內容長度: ${content.length} 字元, 指紋: ${this._fingerprint(content).slice(0,16)}...`);
    
    // 記錄歷史
    this.writeHistory.push({
      attempt: attemptNumber,
      remotePath,
      contentLength: content.length,
      fingerprint: this._fingerprint(content),
      timestamp: new Date().toISOString()
    });

    // 模擬寫入延遲
    if (this.delayMs > 0) {
      await new Promise(r => setTimeout(r, this.delayMs));
    }

    // 失敗邏輯：前 failCount 次拋出錯誤
    if (this.shouldFail && attemptNumber <= this.failCount) {
      const error = new Error(this.errorMessage);
      error.code = 'ECONNREFUSED';
      error.attemptNumber = attemptNumber;
      console.log(`  ❌ [MockWriter] 故意失敗 #${attemptNumber}/${this.failCount}: ${error.message}`);
      throw error;
    }

    // 成功
    this.writtenContent = content;
    console.log(`  ✅ [MockWriter] 寫入成功 #${attemptNumber}`);
    return { success: true, remotePath, bytesWritten: content.length };
  }

  // 重置狀態（用於測試間隔離）
  reset() {
    this.callCount = 0;
    this.writtenContent = null;
    this.writeHistory = [];
  }

  getStats() {
    return {
      totalCalls: this.callCount,
      writtenContent: this.writtenContent,
      history: this.writeHistory
    };
  }
}

// ============================================================
// 測試主流程
// ============================================================
async function runTests() {
  console.log('═══════════════════════════════════════════════════════════');
  console.log('🧪 ResilientSync 整合測試：失敗重試 + 冪等性 + 變更偵測');
  console.log('═══════════════════════════════════════════════════════════\n');

  const testRemotePath = 'wiki/02-Conversation-Digest/test-resilient-sync.md';
  const testContent = `# ResilientSync 測試文檔

這是一個測試內容，用於驗證：
- 指數退避重試機制
- 冪等性指紋跳過
- 內容變更偵測

時間戳: ${new Date().toISOString()}
`;

  let allPassed = true;

  const TEST_INDEX_DIR = path.join(TMP_ROOT, 'test-resilient-sync-1');
  const tmpFile1 = path.join(TMP_ROOT, 'test-resilient-sync-content-1.md');
  const tmpFile2 = path.join(TMP_ROOT, 'test-resilient-sync-content-2.md');
  const tmpFile3 = path.join(TMP_ROOT, 'test-resilient-sync-content-3.md');
  const tmpFile4 = path.join(TMP_ROOT, 'test-resilient-sync-content-4.md');

  // -----------------------------------------------------------
  // 測試 1：瞬態失敗重試 (Mock Writer 失敗 2 次，第 3 次成功)
  // -----------------------------------------------------------
  console.log('┌────────────────────────────────────────────────────────────┐');
  console.log('│ 測試 1：瞬態失敗重試 (前 2 次失敗，第 3 次成功)             │');
  console.log('└────────────────────────────────────────────────────────────┘\n');

  // 清理舊索引
  await fs.promises.rm(TEST_INDEX_DIR, { recursive: true, force: true }).catch(() => {});
  
  const mockWriter1 = new MockFailingWriter({ failCount: 2, delayMs: 5 });
  const syncer1 = createResilientSync({
    writer: mockWriter1,
    maxRetries: 5,
    baseDelayMs: 50,
    maxDelayMs: 500,
    jitterFactor: 0.1,
    indexDir: TEST_INDEX_DIR
  });

  // 建立暫存檔
  await fs.promises.writeFile(tmpFile1, testContent);

  const startTime1 = Date.now();
  const result1 = await syncer1.syncFile(tmpFile1, testRemotePath, { 
    source: 'test-resilient-sync-1' 
  });
  const duration1 = Date.now() - startTime1;

  console.log(`\n📊 測試 1 結果:`);
  console.log(`   同步成功: ${result1.success}`);
  console.log(`   跳過同步: ${result1.skipped}`);
  console.log(`   嘗試次數: ${result1.attempts}`);
  console.log(`   總耗時: ${duration1}ms`);
  console.log(`   重試統計:`, syncer1.retryManager.getStats());

  // 驗證：應該有 3 次嘗試 (1 次初始 + 2 次重試)
  const test1Passed = result1.success === true && result1.attempts >= 3 && result1.skipped === false;
  console.log(`   判定: ${test1Passed ? '✅ 通過' : '❌ 失敗'} (預期: 成功、≥3 次嘗試、skipped=false)`);
  if (!test1Passed) allPassed = false;

  // 清理暫存檔
  await fs.promises.unlink(tmpFile1).catch(() => {});

  // -----------------------------------------------------------
  // 測試 2：冪等性驗證 (相同內容再次同步 → 應跳過)
  // -----------------------------------------------------------
  console.log('\n┌────────────────────────────────────────────────────────────┐');
  console.log('│ 測試 2：冪等性驗證 (相同內容再次同步 → 應跳過)             │');
  console.log('└────────────────────────────────────────────────────────────┘\n');

  // 使用相同的 indexDir 以共享冪等性索引
  const mockWriter2 = new MockFailingWriter({ failCount: 0, delayMs: 5 });
  const syncer2 = createResilientSync({
    writer: mockWriter2,
    maxRetries: 3,
    baseDelayMs: 50,
    indexDir: TEST_INDEX_DIR  // 相同索引目錄
  });

  // 建立暫存檔 (相同內容)
  await fs.promises.writeFile(tmpFile2, testContent);

  const result2 = await syncer2.syncFile(tmpFile2, testRemotePath, { 
    source: 'test-resilient-sync-2' 
  });

  console.log(`\n📊 測試 2 結果:`);
  console.log(`   同步成功: ${result2.success}`);
  console.log(`   跳過同步: ${result2.skipped}`);
  console.log(`   寫入器呼叫次數: ${mockWriter2.callCount}`);

  const test2Passed = result2.success === true && result2.skipped === true && mockWriter2.callCount === 0;
  console.log(`   判定: ${test2Passed ? '✅ 通過' : '❌ 失敗'} (預期: 成功、skipped=true、writer 未被呼叫)`);
  if (!test2Passed) allPassed = false;

  // 清理暫存檔
  await fs.promises.unlink(tmpFile2).catch(() => {});

  // -----------------------------------------------------------
  // 測試 3：內容變更偵測 (修改內容後同步 → 應重新寫入)
  // -----------------------------------------------------------
  console.log('\n┌────────────────────────────────────────────────────────────┐');
  console.log('│ 測試 3：內容變更偵測 (修改內容 → 應重新同步)               │');
  console.log('└────────────────────────────────────────────────────────────┘\n');

  const modifiedContent = testContent + '\n\n---\n\n### 更新內容\n\n此行為新增內容，指紋應改變，觸發重新同步。\n';
  const mockWriter3 = new MockFailingWriter({ failCount: 0, delayMs: 5 });
  const syncer3 = createResilientSync({
    writer: mockWriter3,
    maxRetries: 3,
    baseDelayMs: 50,
    indexDir: TEST_INDEX_DIR  // 相同索引目錄
  });

  // 建立暫存檔 (修改後內容)
  await fs.promises.writeFile(tmpFile3, modifiedContent);

  const result3 = await syncer3.syncFile(tmpFile3, testRemotePath, { 
    source: 'test-resilient-sync-3' 
  });

  console.log(`\n📊 測試 3 結果:`);
  console.log(`   同步成功: ${result3.success}`);
  console.log(`   跳過同步: ${result3.skipped}`);
  console.log(`   寫入器呼叫次數: ${mockWriter3.callCount}`);

  const test3Passed = result3.success === true && result3.skipped === false && mockWriter3.callCount === 1;
  console.log(`   判定: ${test3Passed ? '✅ 通過' : '❌ 失敗'} (預期: 成功、skipped=false、writer 被呼叫 1 次)`);
  if (!test3Passed) allPassed = false;

  // 清理暫存檔
  await fs.promises.unlink(tmpFile3).catch(() => {});

  // -----------------------------------------------------------
  // 測試 4：持久化索引驗證 (新實例載入舊索引 → 仍能跳過)
  // -----------------------------------------------------------
  console.log('\n┌────────────────────────────────────────────────────────────┐');
  console.log('│ 測試 4：持久化索引驗證 (新 ResilientSync 實例載入舊索引)   │');
  console.log('└────────────────────────────────────────────────────────────┘\n');

  const mockWriter4 = new MockFailingWriter({ failCount: 0, delayMs: 5 });
  const syncer4 = createResilientSync({
    writer: mockWriter4,
    maxRetries: 3,
    baseDelayMs: 50,
    indexDir: TEST_INDEX_DIR  // 相同索引目錄
  });

  // 建立暫存檔 (與測試 3 相同的修改後內容)
  await fs.promises.writeFile(tmpFile4, modifiedContent);

  const result4 = await syncer4.syncFile(tmpFile4, testRemotePath, { 
    source: 'test-resilient-sync-4' 
  });

  console.log(`\n📊 測試 4 結果:`);
  console.log(`   同步成功: ${result4.success}`);
  console.log(`   跳過同步: ${result4.skipped}`);
  console.log(`   寫入器呼叫次數: ${mockWriter4.callCount}`);

  const test4Passed = result4.success === true && result4.skipped === true && mockWriter4.callCount === 0;
  console.log(`   判定: ${test4Passed ? '✅ 通過' : '❌ 失敗'} (預期: 成功、skipped=true、writer 未被呼叫)`);
  if (!test4Passed) allPassed = false;

  // 清理暫存檔
  await fs.promises.unlink(tmpFile4).catch(() => {});

  // -----------------------------------------------------------
  // 總結
  // -----------------------------------------------------------
  console.log('\n═══════════════════════════════════════════════════════════');
  console.log('📋 測試總結');
  console.log('═══════════════════════════════════════════════════════════');
  console.log(`   測試 1 (失敗重試): ${test1Passed ? '✅' : '❌'}`);
  console.log(`   測試 2 (冪等性跳過): ${test2Passed ? '✅' : '❌'}`);
  console.log(`   測試 3 (變更偵測): ${test3Passed ? '✅' : '❌'}`);
  console.log(`   測試 4 (持久化索引): ${test4Passed ? '✅' : '❌'}`);
  console.log(`\n   總體結果: ${allPassed ? '🎉 全部通過' : '💥 存在失敗'}`);
  console.log('═══════════════════════════════════════════════════════════\n');

  // 清理測試索引
  await fs.promises.rm(TEST_INDEX_DIR, { recursive: true, force: true }).catch(() => {});

  process.exit(allPassed ? 0 : 1);
}

// 直接執行
runTests().catch(err => {
  console.error('測試執行錯誤:', err);
  process.exit(1);
});
