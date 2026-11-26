/**
 * Retry Manager - 指數退避重試管理器 (含 Jitter)
 * 支援：可配置最大重試次數、基礎延遲、最大延遲、Jitter 因子
 */

import { randomBytes } from 'node:crypto';

/**
 * 重試配置選項
 * @typedef {Object} RetryOptions
 * @property {number} maxRetries - 最大重試次數 (預設: 5)
 * @property {number} baseDelayMs - 基礎延遲毫秒 (預設: 1000)
 * @property {number} maxDelayMs - 最大延遲毫秒 (預設: 30000)
 * @property {number} jitterFactor - 抖動因子 0-1 (預設: 0.2)
 * @property {Function} isRetryable - 判斷錯誤是否可重試 (預設: 網路/超時/5xx)
 */

/**
 * 重試結果
 * @typedef {Object} RetryResult
 * @property {boolean} success - 是否最終成功
 * @property {*} result - 成功時的返回值
 * @property {Error} error - 最終錯誤 (若失敗)
 * @property {number} attempts - 總嘗試次數
 * @property {number} totalDelayMs - 總延遲時間
 */

const DEFAULT_OPTIONS = {
  maxRetries: 5,
  baseDelayMs: 1000,
  maxDelayMs: 30000,
  jitterFactor: 0.2,
  isRetryable: (error) => {
    if (!error) return false;
    // 網路錯誤碼
    const networkCodes = ['ECONNREFUSED', 'ETIMEDOUT', 'ENOTFOUND', 'EAI_AGAIN', 'ECONNRESET', 'EPIPE'];
    if (error.code && networkCodes.includes(error.code)) return true;
    // HTTP 狀態碼
    if (error.status >= 500 && error.status < 600) return true;
    if (error.status === 429) return true; // Rate limit
    // 訊息關鍵字
    const retryableMessages = ['timeout', 'network', 'connection', 'eof', 'socket hang up'];
    const msg = (error.message || '').toLowerCase();
    return retryableMessages.some(kw => msg.includes(kw));
  }
};

/**
 * 產生帶 Jitter 的延遲時間
 * @param {number} attempt - 當前嘗試次數 (0-based)
 * @param {RetryOptions} options - 配置選項
 * @returns {number} 延遲毫秒
 */
function calculateDelay(attempt, options) {
  const exponentialDelay = Math.min(
    options.baseDelayMs * Math.pow(2, attempt),
    options.maxDelayMs
  );
  // Full Jitter: random value between 0 and exponentialDelay
  const jitterRange = exponentialDelay * options.jitterFactor;
  const jitter = (Math.random() * 2 - 1) * jitterRange; // -jitterRange to +jitterRange
  return Math.max(0, Math.floor(exponentialDelay + jitter));
}

/**
 * 睡眠函數
 * @param {number} ms - 毫秒
 * @returns {Promise<void>}
 */
function sleep(ms) {
  return new Promise(resolve => setTimeout(resolve, ms));
}

/**
 * 執行帶重試的非同步函數
 * @template T
 * @param {Function} fn - 要執行的非同步函數
 * @param {Partial<RetryOptions>} userOptions - 使用者配置 (會合併預設值)
 * @returns {Promise<RetryResult<T>>}
 */
export async function executeWithRetry(fn, userOptions = {}) {
  const options = { ...DEFAULT_OPTIONS, ...userOptions };
  let lastError;
  let totalDelay = 0;
  
  for (let attempt = 0; attempt <= options.maxRetries; attempt++) {
    try {
      const result = await fn();
      return {
        success: true,
        result,
        error: null,
        attempts: attempt + 1,
        totalDelayMs: totalDelay
      };
    } catch (error) {
      lastError = error;
      
      // 最後一次嘗試不再重試
      if (attempt === options.maxRetries) break;
      
      // 判斷是否可重試
      if (!options.isRetryable(error)) {
        break;
      }
      
      const delay = calculateDelay(attempt, options);
      totalDelay += delay;
      
      console.log(`[RetryManager] 第 ${attempt + 1} 次嘗試失敗: ${error.message}，${delay}ms 後重試 (第 ${attempt + 2}/${options.maxRetries + 1} 次)`);
      await sleep(delay);
    }
  }
  
  return {
    success: false,
    result: null,
    error: lastError,
    attempts: options.maxRetries + 1,
    totalDelayMs: totalDelay
  };
}

/**
 * 建立可重試的函數包裝器
 * @param {Function} fn - 原始函數
 * @param {Partial<RetryOptions>} options - 重試選項
 * @returns {Function} 包裝後的函數
 */
export function withRetry(fn, options = {}) {
  return async (...args) => {
    const result = await executeWithRetry(() => fn(...args), options);
    if (!result.success) {
      throw result.error;
    }
    return result.result;
  };
}

/**
 * 重試管理器類別 (提供更豐富的狀態追蹤)
 */
export class RetryManager {
  constructor(options = {}) {
    this.options = { ...DEFAULT_OPTIONS, ...options };
    this.history = [];
  }
  
  /**
   * 執行並記錄歷史
   */
  async execute(fn, context = {}) {
    const startTime = Date.now();
    const result = await executeWithRetry(fn, this.options);
    const duration = Date.now() - startTime;
    
    const record = {
      timestamp: new Date().toISOString(),
      context,
      ...result,
      durationMs: duration
    };
    this.history.push(record);
    
    // 只保留最近 100 筆
    if (this.history.length > 100) {
      this.history.shift();
    }
    
    return result;
  }
  
  /**
   * 取得重試統計
   */
  getStats() {
    const total = this.history.length;
    if (total === 0) return { total: 0, successRate: 0, avgAttempts: 0, avgDelayMs: 0 };
    
    const successful = this.history.filter(r => r.success).length;
    const totalAttempts = this.history.reduce((sum, r) => sum + r.attempts, 0);
    const totalDelay = this.history.reduce((sum, r) => sum + r.totalDelayMs, 0);
    
    return {
      total,
      successRate: successful / total,
      avgAttempts: totalAttempts / total,
      avgDelayMs: totalDelay / total,
      recentFailures: this.history.filter(r => !r.success).slice(-5)
    };
  }
  
  /**
   * 清除歷史
   */
  clearHistory() {
    this.history = [];
  }
}

export default { executeWithRetry, withRetry, RetryManager, calculateDelay };
