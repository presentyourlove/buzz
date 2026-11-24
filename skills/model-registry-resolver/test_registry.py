#!/usr/bin/env python3
"""
Model Registry Resolver - 單元測試

測試覆蓋：註冊、解析、回退鏈、熱切換、健康檢查、併發安全
"""

import sys
import os
import threading
import time
from pathlib import Path

# 動態添加路徑
CURRENT_DIR = Path(__file__).parent
sys.path.insert(0, str(CURRENT_DIR))

from registry import (
    ModelRegistry,
    ProviderType,
    CredentialsManager,
    register_model,
    resolve_model,
    unregister_model,
    list_models,
    get_fallback_chain,
    health_check_all,
    get_registry
)


def test_credentials_hash():
    """測試憑證雜湊"""
    creds1 = {"api_key": "test-123", "base_url": "https://api.test.com"}
    creds2 = {"base_url": "https://api.test.com", "api_key": "test-123"}
    creds3 = {"api_key": "different-key"}
    
    hash1 = CredentialsManager.hash_credentials(creds1)
    hash2 = CredentialsManager.hash_credentials(creds2)
    hash3 = CredentialsManager.hash_credentials(creds3)
    
    assert hash1 == hash2, "相同憑證不同順序應產生相同雜湊"
    assert hash1 != hash3, "不同憑證應產生不同雜湊"
    assert len(hash1) == 16, "雜湊長度應為 16 字符"
    
    assert CredentialsManager.validate_credentials(creds1, hash1)
    assert not CredentialsManager.validate_credentials(creds3, hash1)
    
    print("test_credentials_hash 通過")


def test_register_and_resolve():
    """測試註冊與解析基本功能"""
    registry = ModelRegistry()
    
    entry = registry.register_model(
        name="gpt-4-turbo",
        provider="openai",
        model_id="gpt-4-turbo-preview",
        credentials={"api_key": "sk-test-123"},
        params={"temperature": 0.7, "max_tokens": 4000}
    )
    
    assert entry.name == "gpt-4-turbo"
    assert entry.provider == ProviderType.OPENAI
    assert entry.model_id == "gpt-4-turbo-preview"
    assert entry.credentials_hash == CredentialsManager.hash_credentials({"api_key": "sk-test-123"})
    assert entry.params == {"temperature": 0.7, "max_tokens": 4000}
    assert entry.fallback is None
    assert entry.is_active is True
    
    resolved = registry.resolve_model("gpt-4-turbo")
    assert resolved.entry.name == "gpt-4-turbo"
    assert resolved.client is not None
    assert resolved.effective_params == {"temperature": 0.7, "max_tokens": 4000}
    assert resolved.fallback_chain == []
    
    print("test_register_and_resolve 通過")


def test_fallback_chain():
    """測試回退鏈構建"""
    registry = ModelRegistry()
    
    registry.register_model("primary", "openai", "gpt-4", {"api_key": "key-1"}, {"temperature": 0.7})
    registry.register_model("fallback1", "anthropic", "claude-3", {"api_key": "key-2"}, {"temperature": 0.5})
    registry.register_model("fallback2", "openrouter", "fallback-model", {"api_key": "key-3"}, {"temperature": 0.3})
    
    registry.unregister_model("primary")
    registry.register_model("primary", "openai", "gpt-4", {"api_key": "key-1"}, {"temperature": 0.7}, fallback="fallback1")
    
    registry.unregister_model("fallback1")
    registry.register_model("fallback1", "anthropic", "claude-3", {"api_key": "key-2"}, {"temperature": 0.5}, fallback="fallback2")
    
    resolved = registry.resolve_model("primary")
    assert resolved.fallback_chain == ["fallback1", "fallback2"]
    
    chain = registry.get_fallback_chain("primary")
    assert chain == ["fallback1", "fallback2"]
    
    print("test_fallback_chain 通過")


def test_fallback_cycle_detection():
    """測試回退環檢測"""
    registry = ModelRegistry()
    
    registry.register_model("a", "openai", "m1", {"k": "1"}, {})
    registry.register_model("b", "anthropic", "m2", {"k": "2"}, {})
    
    # 創建回退鏈 a -> b
    registry.unregister_model("a")
    registry.register_model("a", "openai", "m1", {"k": "1"}, {}, fallback="b")
    
    # 測試 _would_create_cycle 方法直接檢測環
    # 當前狀態: a -> b (b 無 fallback)
    
    # 如果嘗試讓 b 的 fallback 指向 a，會形成環: a -> b -> a
    assert registry._would_create_cycle("b", "a") is True
    
    # 如果嘗試讓 a 的 fallback 指向 b（已經是這樣），不會形成新環
    # 因為 a -> b 已經存在，重複設置不會形成環
    assert registry._would_create_cycle("a", "b") is False
    
    # 正常情況不形成環
    registry.register_model("c", "openrouter", "m3", {"k": "3"}, {})
    assert registry._would_create_cycle("c", "a") is False  # c -> a -> b，無環
    
    print("test_fallback_cycle_detection 通過")


def test_hot_swap():
    """測試熱切換"""
    registry = ModelRegistry()
    
    registry.register_model("model1", "openai", "gpt-4", {"k": "1"}, {})
    registry.register_model("model2", "anthropic", "claude-3", {"k": "2"}, {})
    
    assert registry.get_model("model1").is_active is True
    
    assert registry.set_active("model1", False) is True
    assert registry.get_model("model1").is_active is False
    
    try:
        registry.resolve_model("model1")
        assert False, "應拋出異常"
    except RuntimeError as e:
        assert "已停用" in str(e)
    
    assert registry.set_active("model1", True) is True
    assert registry.get_model("model1").is_active is True
    
    resolved = registry.resolve_model("model1")
    assert resolved.entry.name == "model1"
    
    print("test_hot_swap 通過")


def test_unregister_protection():
    """測試取消註冊保護"""
    registry = ModelRegistry()
    
    registry.register_model("fallback", "openai", "gpt-3.5", {"k": "1"}, {})
    registry.register_model("primary", "anthropic", "claude", {"k": "2"}, {}, fallback="fallback")
    
    try:
        registry.unregister_model("fallback")
        assert False, "應拋出異常"
    except ValueError as e:
        assert "被其他模型作為回退" in str(e)
    
    assert registry.unregister_model("primary") is True
    assert registry.unregister_model("fallback") is True
    
    print("test_unregister_protection 通過")


def test_list_models():
    """測試列出模型"""
    registry = ModelRegistry()
    
    registry.register_model("active1", "openai", "gpt-4", {"k": "1"}, {})
    registry.register_model("active2", "anthropic", "claude", {"k": "2"}, {})
    registry.register_model("inactive", "openrouter", "model", {"k": "3"}, {})
    registry.set_active("inactive", False)
    
    active = registry.list_models(active_only=True)
    assert len(active) == 2
    names = [m["name"] for m in active]
    assert "active1" in names
    assert "active2" in names
    assert "inactive" not in names
    
    all_models = registry.list_models(active_only=False)
    assert len(all_models) == 3
    
    print("test_list_models 通過")


def test_health_check():
    """測試健康檢查"""
    registry = ModelRegistry()
    
    registry.register_model("healthy", "openai", "gpt-4", {"api_key": "valid-key"}, {})
    registry.register_model("unhealthy", "openai", "gpt-4", {"api_key": ""}, {})
    
    results = registry.health_check_all()
    
    assert results["healthy"] is True
    assert results["unhealthy"] is False
    assert registry.get_model("healthy").health_status == "healthy"
    assert registry.get_model("unhealthy").health_status == "unhealthy"
    
    print("test_health_check 通過")


def test_concurrent_access():
    """測試併發安全"""
    registry = ModelRegistry()
    errors = []
    
    def register_models(start: int, count: int):
        try:
            for i in range(start, start + count):
                registry.register_model(
                    f"model-{i}",
                    "openai",
                    f"gpt-{i}",
                    {"api_key": f"key-{i}"},
                    {"temperature": 0.1 * i}
                )
        except Exception as e:
            errors.append(e)
    
    def resolve_models(start: int, count: int):
        try:
            for i in range(start, start + count):
                try:
                    registry.resolve_model(f"model-{i}")
                except KeyError:
                    pass
        except Exception as e:
            errors.append(e)
    
    threads = []
    for i in range(5):
        t = threading.Thread(target=register_models, args=(i * 10, 10))
        threads.append(t)
    
    for i in range(3):
        t = threading.Thread(target=resolve_models, args=(i * 10, 10))
        threads.append(t)
    
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5)
    
    assert len(errors) == 0, f"併發錯誤: {errors}"
    
    all_models = registry.list_models(active_only=False)
    assert len(all_models) == 50
    
    print("test_concurrent_access 通過")


def test_global_registry():
    """測試全局註冊表單例"""
    import registry as reg_module
    reg_module._global_registry = None
    
    r1 = get_registry()
    r2 = get_registry()
    
    assert r1 is r2
    
    # 測試便捷函數
    entry = register_model("global_test", "openrouter", "test-model", {"api_key": "key"}, {"temperature": 0.7})
    resolved = resolve_model("global_test")
    
    assert entry.name == "global_test"
    assert resolved.entry.name == "global_test"
    
    unregister_model("global_test")
    
    print("test_global_registry 通過")


def test_fallback_chain():
    """測試回退鏈構建"""
    registry = ModelRegistry()
    
    # 註冊主模型
    registry.register_model("primary", "openrouter", "model-a", {"api_key": "key1"}, {"temperature": 0.5})
    
    # 註冊第一級回退
    registry.register_model("fallback1", "openrouter", "model-b", {"api_key": "key2"}, {"temperature": 0.7}, fallback="primary")
    
    # 註冊第二級回退
    registry.register_model("fallback2", "openrouter", "model-c", {"api_key": "key3"}, {"temperature": 0.9}, fallback="fallback1")
    
    # 獲取回退鏈
    chain = registry.get_fallback_chain("fallback2")
    
    assert chain == ["fallback1", "primary"]
    
    # 解析模型驗證回退鏈
    resolved = registry.resolve_model("fallback2")
    assert resolved.fallback_chain == ["fallback1", "primary"]
    
    # 測試跳過停用模型
    registry.set_active("fallback1", False)
    chain_skip = registry.get_fallback_chain("fallback2")
    assert chain_skip == ["primary"]  # 應跳過停用的 fallback1
    
    registry.set_active("fallback1", True)
    
    print("test_fallback_chain 通過")


def test_health_check():
    """測試健康檢查"""
    registry = ModelRegistry()
    
    registry.register_model("health_test", "openrouter", "model-x", {"api_key": "valid-key"}, {"temperature": 0.5})
    
    # 健康檢查
    result = registry.health_check("health_test")
    assert result is True
    
    # 測試停用模型
    registry.set_active("health_test", False)
    result_inactive = registry.health_check("health_test")
    assert result_inactive is False
    
    # 測試不存在的模型
    result_missing = registry.health_check("non_existent")
    assert result_missing is False
    
    # 批量健康檢查
    registry.register_model("health_test2", "openrouter", "model-y", {"api_key": "valid-key2"}, {"temperature": 0.7})
    results = registry.health_check_all()
    
    assert "health_test" in results
    assert "health_test2" in results
    assert results["health_test"] is False  # 已停用
    assert results["health_test2"] is True
    
    print("test_health_check 通過")


def test_clear_client_cache():
    """測試清理客戶端緩存"""
    registry = ModelRegistry()
    
    registry.register_model("cache_test", "openrouter", "model-cache", {"api_key": "key"}, {"temperature": 0.5})
    
    # 解析一次填充緩存
    registry.resolve_model("cache_test")
    
    # 清理緩存
    registry.clear_client_cache()
    
    # 再次解析應重新創建客戶端
    resolved = registry.resolve_model("cache_test")
    assert resolved.client is not None
    
    print("test_clear_client_cache 通過")


def test_invalid_provider():
    """測試無效 Provider"""
    registry = ModelRegistry()
    
    try:
        registry.register_model("invalid", "invalid_provider", "model", {"api_key": "key"}, {})
        assert False, "應該拋出異常"
    except ValueError as e:
        assert "不支援的 Provider" in str(e)
    
    print("test_invalid_provider 通過")


def test_cycle_detection():
    """測試環檢測"""
    registry = ModelRegistry()
    
    registry.register_model("cycle_a", "openrouter", "model-a", {"api_key": "key1"}, {})
    registry.register_model("cycle_b", "openrouter", "model-b", {"api_key": "key2"}, {}, fallback="cycle_a")
    
    # 嘗試創建環：cycle_a -> cycle_b -> cycle_a
    try:
        registry.register_model("cycle_c", "openrouter", "model-c", {"api_key": "key3"}, {}, fallback="cycle_b")
        # 現在 cycle_c -> cycle_b -> cycle_a
        # 嘗試讓 cycle_a 的 fallback 指向 cycle_c
        registry._models["cycle_a"].fallback = "cycle_c"  # 直接修改內部狀態測試
        # 檢查是否檢測到環
        assert registry._would_create_cycle("cycle_a", "cycle_c") is True
    except ValueError:
        pass  # 可能在註冊時就檢測到
    
    print("test_cycle_detection 通過")


def test_credentials_hash():
    """測試憑證雜湊"""
    creds1 = {"api_key": "test-key-123", "base_url": "https://api.test.com"}
    creds2 = {"api_key": "test-key-123", "base_url": "https://api.test.com"}
    creds3 = {"api_key": "different-key", "base_url": "https://api.test.com"}
    
    hash1 = CredentialsManager.hash_credentials(creds1)
    hash2 = CredentialsManager.hash_credentials(creds2)
    hash3 = CredentialsManager.hash_credentials(creds3)
    
    assert hash1 == hash2  # 相同憑證產生相同雜湊
    assert hash1 != hash3  # 不同憑證產生不同雜湊
    
    assert CredentialsManager.validate_credentials(creds1, hash1) is True
    assert CredentialsManager.validate_credentials(creds3, hash1) is False
    
    print("test_credentials_hash 通過")


if __name__ == "__main__":
    test_register_and_resolve()
    test_fallback_chain()
    test_fallback_cycle_detection()
    test_hot_swap()
    test_unregister_protection()
    test_list_models()
    test_health_check()
    test_concurrent_access()
    test_global_registry()
    test_invalid_provider()
    test_cycle_detection()
    test_credentials_hash()
    print("\\n所有測試通過！")
