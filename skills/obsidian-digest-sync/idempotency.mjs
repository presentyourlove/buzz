/**
 * Idempotency Manager - 內容指紋冪等性管理器
 * 功能：SHA-256 內容指紋計算、同步記錄持久化、重複內容跳過判斷
 */

import fs from 'node:fs';
import path from 'node:path';
import { createHash } from 'node:crypto';

const INDEX_FILE = '.idempotency-index.json';
const DEFAULT_INDEX_DIR = '/opt/buzz-obsidian/wiki/.sync-index';

/**
 * 計算內容 SHA-256 指紋
 * @param {string|Buffer} content - 內容
 * @returns {string} 16 字元十六進位指紋
 */
export function computeFingerprint(content) {
  const hash = createHash('sha256');
  hash.update(content);
  return hash.digest('hex').slice(0, 16);
}

/**
 * 計算檔案指紋
 * @param {string} filePath - 檔案路徑
 * @returns {Promise<string>} 指紋
 */
export async function computeFileFingerprint(filePath) {
  const content = await fs.promises.readFile(filePath);
  return computeFingerprint(content);
}

/**
 * 冪等性索引管理類別
 */
export class IdempotencyIndex {
  /**
   * @param {string} indexDir - 索引儲存目錄
   */
  constructor(indexDir = DEFAULT_INDEX_DIR) {
    this.indexDir = indexDir;
    this.indexPath = path.join(indexDir, INDEX_FILE);
    this.index = new Map(); // remotePath -> { fingerprint, syncedAt, size }
    this.loaded = false;
  }
  
  /**
   * 載入索引
   */
  async load() {
    if (this.loaded) return;
    
    try {
      await fs.promises.mkdir(this.indexDir, { recursive: true });
      const data = await fs.promises.readFile(this.indexPath, 'utf-8');
      const parsed = JSON.parse(data);
      this.index = new Map(Object.entries(parsed));
      this.loaded = true;
    } catch (err) {
      if (err.code !== 'ENOENT') {
        console.warn(`[Idempotency] 載入索引失敗: ${err.message}`);
      }
      this.index = new Map();
      this.loaded = true;
    }
  }
  
  /**
   * 儲存索引
   */
  async save() {
    if (!this.loaded) return;
    const data = Object.fromEntries(this.index);
    await fs.promises.writeFile(this.indexPath, JSON.stringify(data, null, 2), 'utf-8');
  }
  
  /**
   * 檢查是否需同步 (內容已變更)
   * @param {string} remotePath - 遠端路徑
   * @param {string|Buffer} content - 本地內容
   * @returns {Promise<boolean>} true=需同步, false=可跳過
   */
  async needsSync(remotePath, content) {
    await this.load();
    const fingerprint = computeFingerprint(content);
    const record = this.index.get(remotePath);
    
    if (!record) return true; // 首次同步
    if (record.fingerprint !== fingerprint) return true; // 內容異動
    
    console.log(`[Idempotency] 跳過同步 (內容未變更): ${remotePath} [${fingerprint}]`);
    return false;
  }
  
  /**
   * 記錄成功同步
   * @param {string} remotePath - 遠端路徑
   * @param {string|Buffer} content - 同步的內容
   * @param {Object} meta - 額外中繼資料
   */
  async recordSync(remotePath, content, meta = {}) {
    await this.load();
    const fingerprint = computeFingerprint(content);
    const stat = typeof content === 'string' ? Buffer.byteLength(content, 'utf-8') : content.length;
    
    this.index.set(remotePath, {
      fingerprint,
      syncedAt: new Date().toISOString(),
      size: stat,
      ...meta
    });
    
    await this.save();
    console.log(`[Idempotency] 記錄同步: ${remotePath} [${fingerprint}] ${stat} bytes`);
  }
  
  /**
   * 取得同步記錄
   * @param {string} remotePath
   * @returns {Promise<Object|null>}
   */
  async getRecord(remotePath) {
    await this.load();
    return this.index.get(remotePath) || null;
  }
  
  /**
   * 移除記錄 (檔案刪除時)
   * @param {string} remotePath
   */
  async removeRecord(remotePath) {
    await this.load();
    this.index.delete(remotePath);
    await this.save();
  }
  
  /**
   * 清理過期記錄 (保留最近 N 天)
   * @param {number} maxAgeDays - 最大保留天數
   */
  async prune(maxAgeDays = 30) {
    await this.load();
    const cutoff = Date.now() - maxAgeDays * 86400000;
    let removed = 0;
    
    for (const [key, record] of this.index.entries()) {
      if (new Date(record.syncedAt).getTime() < cutoff) {
        this.index.delete(key);
        removed++;
      }
    }
    
    if (removed > 0) {
      await this.save();
      console.log(`[Idempotency] 清理 ${removed} 筆過期記錄`);
    }
  }
  
  /**
   * 取得統計資訊
   */
  async getStats() {
    await this.load();
    return {
      totalRecords: this.index.size,
      indexPath: this.indexPath,
      indexDir: this.indexDir
    };
  }
}

/**
 * 預設單例
 */
let defaultInstance = null;

export function getDefaultIndex(indexDir) {
  if (!defaultInstance || indexDir) {
    defaultInstance = new IdempotencyIndex(indexDir);
  }
  return defaultInstance;
}

/**
 * 便利函數：檢查並記錄同步 (一站式)
 * @param {string} remotePath
 * @param {string|Buffer} content
 * @param {Function} syncFn - 實際同步函數，回傳 Promise
 * @param {Object} options
 * @returns {Promise<{skipped: boolean, result: *}>}
 */
export async function syncIfChanged(remotePath, content, syncFn, options = {}) {
  const index = getDefaultIndex(options.indexDir);
  const changed = await index.needsSync(remotePath, content);
  
  if (!changed) {
    return { skipped: true, result: null };
  }
  
  const result = await syncFn();
  await index.recordSync(remotePath, content, options.meta);
  return { skipped: false, result };
}

export default {
  computeFingerprint,
  computeFileFingerprint,
  IdempotencyIndex,
  getDefaultIndex,
  syncIfChanged
};
