---
name: mcp-resilience
description: "提供統一的 MCP 客戶端包裝器：內建連線池、指數退避重試（含 jitter）、斷路器狀態機、請求冪等鍵、健康探針快取與降級回應，供所有特工透過 `from skills.mcp_resilience import resilient_call` 替換原生呼叫"
version: "1.0.0"
status: "READY_FOR_SENTRY_REVIEW"
---

# MCP 韌性適配器

> **類型**：新流程技能產出 (New Skill)  
> **提煉來源**：Pollen 實際遭遇 connection closed -32000 錯誤且無自動恢復；高風險建議 A2 需要通用程式庫而非單點修補  
> **狀態**：正式生效 (Active)  
> **規格標準**：Buzz Native Skill v1.0

---

## 🎯 觸發場景 (Trigger Conditions)
- MCP 連線錯誤
- 斷路器開啟狀態
- 健康探針失敗超過 3 次

---

## 📋 輸入與前置需求 (Prerequisites)
- Python 3.10+
- 遵守 Buzz 安全門禁與本機工作目錄規範
- 需安裝 `rmcp` 相依套件（透過 pip 或 cargo 取得）

---

## 🛠️ 標準作業程序 (Standard Operating Procedure)
1. 實作 `ResilientMCPClient` 類別繼承/包裝原生客戶端
2. 加入 `CircuitBreaker` 狀態機（CLOSED/OPEN/HALF_OPEN）
3. 實作 `retry_with_backoff` 裝飾器支援自訂重試條件
4. 暴露 `/healthz/mcp` 子探針供系統級監控掛載
5. 發布為 `skills/mcp_resilience/__init__.py` 並更新 `skills.lock`

---

## 🔒 安全與授權約束 (Security & Authorization Constraints)
- 須經主理人同意並通過 Sentry 四大語意審核後掛載
- 嚴格遵循 Buzz 代理人通訊紀律與老闆審批關卡 (Boss Approval Gatekeeper)
- 禁止私自執行未授權的高風險系統命令

---

## 📦 公開介面 (Public API)

```python
from skills.mcp_resilience import (
    ResilientMCPClient,
    CircuitBreaker,
    CircuitState,
    retry_with_backoff,
    resilient_call,
    health_check,
)

# 基本使用
client = ResilientMCPClient(server_params)
result = await resilient_call(client, "tool_name", {"param": "value"})

# 自訂重試策略
@retry_with_backoff(max_attempts=5, base_delay=1.0, max_delay=30.0)
async def my_operation():
    ...

# 斷路器狀態查詢
state = client.circuit_breaker.state
```

---

## 🧪 測試驗收

```bash
cd skills/mcp_resilience
python -m pytest test_mcp_resilience.py -v
```

驗收標準：
- [ ] 所有單元測試通過
- [ ] 斷路器狀態機正確轉換 (CLOSED -> OPEN -> HALF_OPEN -> CLOSED)
- [ ] 指數退避重試含 jitter 正確運作
- [ ] 健康探針回傳正確狀態
- [ ] 冪等鍵正確去重
- [ ] 降級回應在斷路器開啟時觸發
