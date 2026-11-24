/**
 * System Health Guardian - 單元測試
 * 執行方式：node test_guardian.js
 */

import { describe, it, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { SystemHealthGuardian, CircuitBreaker } from './main.js';

// ==================== CircuitBreaker 測試 ====================
describe('CircuitBreaker', () => {
  let breaker;

  beforeEach(() => {
    breaker = new CircuitBreaker(3, 1000); // 3次失敗觸發，1秒恢復
  });

  it('初始狀態應為 CLOSED', () => {
    assert.strictEqual(breaker.state, 'CLOSED');
    assert.strictEqual(breaker.failureCount, 0);
    assert.strictEqual(breaker.canExecute(), true);
  });

  it('記錄成功後應重置失敗計數並保持 CLOSED', () => {
    breaker.recordFailure();
    breaker.recordFailure();
    assert.strictEqual(breaker.failureCount, 2);
    
    breaker.recordSuccess();
    assert.strictEqual(breaker.failureCount, 0);
    assert.strictEqual(breaker.state, 'CLOSED');
  });

  it('達到失敗閾值後應開啟熔斷器', () => {
    breaker.recordFailure();
    breaker.recordFailure();
    assert.strictEqual(breaker.state, 'CLOSED');
    
    breaker.recordFailure(); // 第3次失敗
    assert.strictEqual(breaker.state, 'OPEN');
    assert.strictEqual(breaker.canExecute(), false);
  });

  it('熔斷器開啟後等待超時應進入 HALF_OPEN', async () => {
    breaker.recordFailure();
    breaker.recordFailure();
    breaker.recordFailure(); // OPEN
    
    // 等待超過 timeout
    await new Promise(resolve => setTimeout(resolve, 1100));
    
    // 必須先呼叫 canExecute() 觸發狀態轉換
    assert.strictEqual(breaker.canExecute(), true); 
    assert.strictEqual(breaker.state, 'HALF_OPEN');
  });

  it('HALF_OPEN 狀態下成功應恢復 CLOSED', async () => {
    breaker.recordFailure();
    breaker.recordFailure();
    breaker.recordFailure(); // OPEN
    
    await new Promise(resolve => setTimeout(resolve, 1100));
    // 先觸發狀態轉換
    breaker.canExecute(); 
    assert.strictEqual(breaker.state, 'HALF_OPEN');
    
    breaker.recordSuccess(); // 探測成功
    assert.strictEqual(breaker.state, 'CLOSED');
    assert.strictEqual(breaker.failureCount, 0);
  });

  it('HALF_OPEN 狀態下失敗應重新開啟熔斷器', async () => {
    breaker.recordFailure();
    breaker.recordFailure();
    breaker.recordFailure(); // OPEN
    
    await new Promise(resolve => setTimeout(resolve, 1100));
    // 先觸發狀態轉換
    breaker.canExecute();
    assert.strictEqual(breaker.state, 'HALF_OPEN');
    
    breaker.recordFailure(); // 探測失敗
    assert.strictEqual(breaker.state, 'OPEN');
  });
});

// ==================== SystemHealthGuardian 測試 ====================
describe('SystemHealthGuardian', () => {
  let guardian;

  beforeEach(() => {
    guardian = new SystemHealthGuardian({
      check_interval_ms: 30000,
      thresholds: {
        memory_percent: 85,
        error_rate_per_min: 10
      }
    });
  });

  it('checkMetrics 應返回健康狀態與指標', () => {
    const result = guardian.checkMetrics();
    
    assert.ok(typeof result.healthy === 'boolean');
    assert.ok(result.metrics && typeof result.metrics === 'object');
    assert.ok(typeof result.metrics.memory_percent === 'number');
    assert.ok(typeof result.metrics.cpu_count === 'number');
    assert.ok(typeof result.metrics.load_avg_1m === 'number');
    assert.ok(['CLOSED', 'OPEN', 'HALF_OPEN'].includes(result.circuit_state));
    assert.ok(typeof result.timestamp === 'string');
  });

  it('熔斷器狀態應正確反映在健康檢查中', () => {
    let result = guardian.checkMetrics();
    assert.strictEqual(result.circuit_state, 'CLOSED');
    
    // 觸發熔斷
    guardian.circuitBreaker.recordFailure();
    guardian.circuitBreaker.recordFailure();
    guardian.circuitBreaker.recordFailure();
    guardian.circuitBreaker.recordFailure();
    guardian.circuitBreaker.recordFailure();
    
    result = guardian.checkMetrics();
    assert.strictEqual(result.circuit_state, 'OPEN');
  });

  it('配置參數應正確套用', () => {
    const customGuardian = new SystemHealthGuardian({
      check_interval_ms: 60000,
      thresholds: {
        memory_percent: 90,
        error_rate_per_min: 20
      }
    });
    
    assert.strictEqual(customGuardian.config.check_interval_ms, 60000);
    assert.strictEqual(customGuardian.config.thresholds.memory_percent, 90);
    assert.strictEqual(customGuardian.config.thresholds.error_rate_per_min, 20);
  });
});

console.log('=== System Health Guardian 單元測試 ===');
console.log('運行中...\n');
