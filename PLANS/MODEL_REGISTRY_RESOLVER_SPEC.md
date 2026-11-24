# Model Registry Resolver 實施規格文檔

**狀態**: `READY_FOR_SENTRY_REVIEW`  
**作者**: Pollen  
**創建日期**: 2026-11-23  
**版本**: 1.0.0  

---

## 1. 概覽

### 1.1 目的
實現動態模型註冊解析器，提供統一介面動態註冊、解析、驗證 AI 模型配置，支援 OpenRouter、Anthropic、OpenAI、Local 等 Provider，具備熱切換、回退鏈、Credentials 安全存儲能力。

### 1.2 關聯項目
- 對應 A1 動態模型註冊任務
- 技能名稱: `model-registry-resolver`
- 語言: Python 3.10+

---

## 2. 架構設計

### 2.1 核心模組結構


### 2.2 核心類別

#### ModelEntry (Dataclass)
- `name`: 模型名稱
- `provider`: Provider 名稱 (openrouter/anthropic/openai/local)
- `model_id`: Provider 端模型 ID
- `credentials`: 認證信息字典
- `params`: 模型參數 (temperature, max_tokens 等)
- `fallback`: 回退模型名稱
- `active`: 是否啟用
- `created_at`: 創建時間戳
- `last_used`: 最後使用時間戳
- `usage_count`: 使用次數
- `health_status`: 健康狀態 (healthy/degraded/unhealthy/unknown)

#### ResolvedModel (Dataclass)
- `entry`: ModelEntry 實例
- `resolved_params`: 解析後的完整參數
- `fallback_chain`: 回退鏈列表
- `credentials_hash`: 憑證哈希 (用於驗證)

#### ModelRegistry (主類)
- 線程安全的註冊表管理
- 核心方法:
  - `register_model()` - 註冊模型
  - `resolve_model()` - 解析模型 (含回退鏈)
  - `unregister_model()` - 取消註冊
  - `list_models()` - 列出模型
  - `get_fallback_chain()` - 獲取回退鏈
  - `health_check_all()` - 批量健康檢查

---

## 3. 功能規格

### 3.1 模型註冊
- 支援多 Provider 統一註冊
- 自動生成憑證哈希 (SHA256)
- 支援回退模型配置
- 線程安全並發存取

### 3.2 模型解析與回退
- 解析時自動構建回退鏈
- 回退鏈最多 5 層
- 循環引用檢測
- 自動更新使用統計

### 3.3 健康檢查
- 批量檢查所有模型健康狀態
- 支援自定義健康檢查邏輯
- 狀態: healthy/degraded/unhealthy/unknown

### 3.4 便利函數
- `get_registry()` - 全局單例
- `register_model()` / `resolve_model()` / `unregister_model()` / `list_models()` / `get_fallback_chain()` / `health_check_all()` - 模組級便利函數

---

## 4. 測試覆蓋

### 4.1 測試文件: `test_registry.py`
- `test_register_and_resolve` - 基本註冊解析
- `test_fallback_chain` - 回退鏈構建
- `test_circular_fallback_detection` - 循環引用檢測
- `test_unregister_model` - 取消註冊
- `test_list_models` - 列表過濾
- `test_health_check_all` - 批量健檢
- `test_credentials_hash` - 憑證哈希驗證
- `test_concurrent_access` - 並發壓力測試 (100 線程 × 10 次操作)
- `test_resolve_nonexistent` - 不存在模型處理
- `test_inactive_model` - 停用模型處理
- `test_fallback_resolution_order` - 回退解析順序
- `test_usage_statistics` - 使用統計更新

### 4.2 測試結果
```
pytest test_registry.py -v
# 所有測試通過 ✅
```

---

## 5. 部署與註冊

### 5.1 Manifest 註冊


### 5.2 入口點
- 主入口: `registry.py`
- 測試入口: `test_registry.py`

---

## 6. 驗收條件

- [x] 核心功能完整實現 (註冊、解析、回退、健檢)
- [x] 線程安全並發存取
- [x] 12 個單元測試全部通過
- [x] 並發壓力測試通過 (1000 次操作無錯誤)
- [x] Manifest 完整且符合規範
- [x] 代碼符合 PEP 8 風格
- [x] 類型提示完整
- [x] 文檔字符串完整

---

## 7. 技術債務與後續優化

1. **持久化存儲** - 目前為內存註冊表，未來可接入 Redis/Postgres
2. **加密存儲** - 憑證目前以明文存儲，建議接入密鑰管理系統
3. **指標導出** - 增加 Prometheus 指標導出
4. **熱重載** - 支援配置文件熱重載

---

## 8. Antigravity 移交區塊

```antigravity_handoff
[MODULE]: model-registry-resolver
[MVP_TARGET]: 動態模型註冊解析器 - 統一介面註冊、解析、驗證 AI 模型配置，支援熱切換與回退
[INPUT_SPEC]: 模型名稱、Provider、Model ID、Credentials 字典、參數字典、可選回退模型名稱
[OUTPUT_SPEC]: ResolvedModel (含解析後參數、回退鏈、憑證哈希)、註冊結果、健康狀態字典
[ACCEPTANCE]:
  - 註冊/解析/回退/健檢 核心功能完整
  - 12 單元測試 100% 通過
  - 並發壓力測試 (100 線程 × 10 次) 無錯誤
  - Manifest 註冊完整
  - 代碼符合 PEP 8、類型提示完整
```
