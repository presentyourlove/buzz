/**
 * Circuit Breaker - 熔斷器模式實作
 * 狀態：CLOSED (正常) -> OPEN (熔斷) -> HALF_OPEN (半開試探) -> CLOSED/OPEN
 */

import { EventEmitter } from 'node:events';

/**
 * 熔斷器狀態
 * @readonly
 * @enum {string}
 */
export const CircuitState = {
  CLOSED: 'CLOSED',     // 正常：請求通過
  OPEN: 'OPEN',         // 熔斷：請求直接失敗
  HALF_OPEN: 'HALF_OPEN' // 半開：允許少量請求試探
};

/**
 * 熔斷器配置
 * @typedef {Object} CircuitBreakerOptions
 * @property {number} failureThreshold - 失敗閾值 (預設: 5)
 * @property {number} successThreshold - 半開狀態成功閾值 (預設: 2)
 * @property {number} timeoutMs - 熔斷持續時間毫秒 (預設: 30000)
 * @property {Function} isFailure - 判斷是否為失敗 (預設: 任何拋出錯誤)
 */

/**
 * 熔斷器事件
 * @typedef {Object} CircuitBreakerEvents
 * @property {Function} onStateChange - 狀態變更回調 (newState, oldState)
 * @property {Function} onFailure - 失敗記錄回調 (error)
 * @property {Function} onSuccess - 成功記錄回調
 */

const DEFAULT_OPTIONS = {
  failureThreshold: 5,
  successThreshold: 2,
  timeoutMs: 30000,
  isFailure: (error) => error instanceof Error
};

/**
 * 熔斷器核心類別
 */
export class CircuitBreaker extends EventEmitter {
  constructor(name, options = {}) {
    super();
    this.name = name;
    this.options = { ...DEFAULT_OPTIONS, ...options };
    
    this.state = CircuitState.CLOSED;
    this.failureCount = 0;
    this.successCount = 0;
    this.lastFailureTime = null;
    this.lastStateChange = Date.now();
    
    // 統計
    this.stats = {
      totalCalls: 0,
      successfulCalls: 0,
      failedCalls: 0,
      rejectedCalls: 0,
      stateChanges: 0
    };
  }
  
  /**
   * 取得當前狀態
   */
  getState() {
    // 檢查是否該從 OPEN 轉為 HALF_OPEN
    if (this.state === CircuitState.OPEN) {
      const elapsed = Date.now() - this.lastFailureTime;
      if (elapsed >= this.options.timeoutMs) {
        this._transitionTo(CircuitState.HALF_OPEN);
      }
    }
    return this.state;
  }
  
  /**
   * 執行受保護的操作
   * @template T
   * @param {Function} fn - 要執行的非同步函數
   * @returns {Promise<T>}
   */
  async execute(fn) {
    const currentState = this.getState();
    this.stats.totalCalls++;
    
    // OPEN 狀態直接拒絕
    if (currentState === CircuitState.OPEN) {
      this.stats.rejectedCalls++;
      throw new Error(`Circuit breaker "${this.name}" is OPEN - calls rejected`);
    }
    
    try {
      const result = await fn();
      this._onSuccess();
      return result;
    } catch (error) {
      this._onFailure(error);
      throw error;
    }
  }
  
  /**
   * 成功處理
   */
  _onSuccess() {
    this.stats.successfulCalls++;
    
    if (this.state === CircuitState.HALF_OPEN) {
      this.successCount++;
      if (this.successCount >= this.options.successThreshold) {
        this._transitionTo(CircuitState.CLOSED);
      }
    } else if (this.state === CircuitState.CLOSED) {
      // 重置失敗計數
      this.failureCount = 0;
    }
    
    this.emit('success');
  }
  
  /**
   * 失敗處理
   */
  _onFailure(error) {
    this.stats.failedCalls++;
    this.lastFailureTime = Date.now();
    
    if (this.state === CircuitState.HALF_OPEN) {
      // 半開狀態任何失敗直接回到 OPEN
      this._transitionTo(CircuitState.OPEN);
    } else if (this.state === CircuitState.CLOSED) {
      this.failureCount++;
      if (this.failureCount >= this.options.failureThreshold) {
        this._transitionTo(CircuitState.OPEN);
      }
    }
    
    this.emit('failure', error);
  }
  
  /**
   * 狀態轉換
   */
  _transitionTo(newState) {
    const oldState = this.state;
    if (oldState === newState) return;
    
    this.state = newState;
    this.lastStateChange = Date.now();
    this.stats.stateChanges++;
    
    // 重置計數器
    if (newState === CircuitState.CLOSED) {
      this.failureCount = 0;
      this.successCount = 0;
    } else if (newState === CircuitState.HALF_OPEN) {
      this.successCount = 0;
    } else if (newState === CircuitState.OPEN) {
      this.successCount = 0;
    }
    
    console.log(`[CircuitBreaker:${this.name}] 狀態變更: ${oldState} -> ${newState}`);
    this.emit('stateChange', newState, oldState);
  }
  
  /**
   * 手動重置
   */
  reset() {
    this._transitionTo(CircuitState.CLOSED);
    this.failureCount = 0;
    this.successCount = 0;
    this.lastFailureTime = null;
  }
  
  /**
   * 取得統計資訊
   */
  getStats() {
    return {
      name: this.name,
      state: this.getState(),
      failureCount: this.failureCount,
      successCount: this.successCount,
      ...this.stats,
      uptimeMs: Date.now() - this.lastStateChange
    };
  }
  
  /**
   * 強制開啟/關閉 (運維用)
   */
  forceOpen() {
    this._transitionTo(CircuitState.OPEN);
  }
  
  forceClosed() {
    this._transitionTo(CircuitState.CLOSED);
  }
}

/**
 * 熔斷器註冊表 (單例管理多個熔斷器)
 */
class CircuitBreakerRegistry {
  constructor() {
    this.breakers = new Map();
  }
  
  get(name, options) {
    if (!this.breakers.has(name)) {
      this.breakers.set(name, new CircuitBreaker(name, options));
    }
    return this.breakers.get(name);
  }
  
  remove(name) {
    return this.breakers.delete(name);
  }
  
  getAllStats() {
    const stats = {};
    for (const [name, breaker] of this.breakers.entries()) {
      stats[name] = breaker.getStats();
    }
    return stats;
  }
  
  resetAll() {
    for (const breaker of this.breakers.values()) {
      breaker.reset();
    }
  }
}

const registry = new CircuitBreakerRegistry();

export function getCircuitBreaker(name, options) {
  return registry.get(name, options);
}

export function getAllCircuitBreakerStats() {
  return registry.getAllStats();
}

export function resetAllCircuitBreakers() {
  registry.resetAll();
}

export default {
  CircuitBreaker,
  CircuitState,
  getCircuitBreaker,
  getAllCircuitBreakerStats,
  resetAllCircuitBreakers
};
