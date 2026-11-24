---
name: "system-health-guardian"
description: "系統健康守護技能 - 監控系統資源、依賴健康、自動熔斷與自愈恢復"
---

# System Health Guardian (系統健康守護者)

## 技能定位

提供系統級健康監控、異常檢測、熔斷保護機制與自動恢復能力，確保 Buzz Agent 叢集在高負載、資源耗盡或依賴失效時仍能穩定運行。

## 核心能力

1. **系統指標監控** - 即時監控記憶體使用率、CPU 負載、磁碟空間、網路連線狀態
2. **異常檢測與告警** - 基於閾值與趨勢分析自動檢測異常，支援多級告警（資訊/警告/嚴重）
3. **熔斷器模式** - 實作 Circuit Breaker 狀態機（CLOSED/OPEN/HALF_OPEN），防止級聯失效
4. **自動恢復與自愈** - 熔斷開啟後自動嘗試恢復，支援降級策略與重試機制
5. **健康檢查 Hook** - 提供標準化 Hook 接口供編排層調用

## 配置選項

| 參數 | 類型 | 預設值 | 說明 |
|------|------|--------|------|
| `check_interval_ms` | integer | 30000 | 健康檢查間隔（毫秒） |
| `thresholds.memory_percent` | number | 85 | 記憶體使用率告警閾值（%） |
| `thresholds.error_rate_per_min` | number | 10 | 每分鐘錯誤率告警閾值 |
| `circuit_breaker.threshold` | integer | 5 | 熔斷觸發失敗次數 |
| `circuit_breaker.timeout` | integer | 30000 | 熔斷恢復等待時間（毫秒） |

## 使用方式

```javascript
import SystemHealthGuardian from './main.js';

const guardian = new SystemHealthGuardian({
  check_interval_ms: 30000,
  thresholds: {
    memory_percent: 85,
    error_rate_per_min: 10
  }
});

// 單次健康檢查
const result = guardian.checkMetrics();
console.log(result);
// { healthy: true, metrics: { memory_percent: 45, cpu_count: 8, load_avg_1m: 1.2 }, circuit_state: 'CLOSED', timestamp: '...' }

// 熔斷器手動控制
guardian.circuitBreaker.recordFailure();
guardian.circuitBreaker.recordSuccess();
const canExecute = guardian.circuitBreaker.canExecute();
```

## Hook 接口

| Hook | 觸發時機 | 參數 |
|------|----------|------|
| `on_health_check` | 定期健康檢查完成 | `{ healthy, metrics, circuit_state, timestamp }` |
| `on_anomaly_detected` | 檢測到異常指標 | `{ metric, value, threshold, severity }` |
| `on_circuit_open` | 熔斷器開啟 | `{ failure_count, last_failure_time }` |
| `on_recovery` | 熔斷器恢復關閉 | `{ previous_state, recovery_time }` |

## 測試

```bash
cd skills/system-health-guardian
node test_guardian.js
```

## 依賴

- Node.js 內建模組：`os`
- 無外部 npm 依賴
