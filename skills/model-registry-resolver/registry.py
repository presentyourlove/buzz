#!/usr/bin/env python3
"""
Model Registry Resolver - 動態模型註冊解析器

提供統一介面動態註冊、解析、驗證 AI 模型配置
支援：OpenRouter、Anthropic、OpenAI、Local 等 Provider
功能：熱切換、回退鏈、Credentials 安全存儲
"""

import hashlib
import json
import time
import threading
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class ProviderType(Enum):
    """支援的 Provider 類型"""
    OPENROUTER = "openrouter"
    ANTHROPIC = "anthropic"
    OPENAI = "openai"
    LOCAL = "local"


@dataclass
class ModelEntry:
    """模型註冊條目"""
    name: str
    provider: ProviderType
    model_id: str
    credentials_hash: str
    params: dict
    fallback: Optional[str] = None
    is_active: bool = True
    health_status: str = "unknown"
    last_health_check: float = 0
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)


@dataclass
class ResolvedModel:
    """解析後的模型實例"""
    entry: ModelEntry
    client: Any
    effective_params: dict
    fallback_chain: list


class CredentialsManager:
    """憑證安全管理器"""
    
    @staticmethod
    def hash_credentials(credentials: dict) -> str:
        """生成憑證雜湊（用於驗證與去重）"""
        canonical = json.dumps(credentials, sort_keys=True, separators=(',', ':'))
        return hashlib.sha256(canonical.encode()).hexdigest()[:16]
    
    @staticmethod
    def validate_credentials(credentials: dict, expected_hash: str) -> bool:
        """驗證憑證是否匹配"""
        return CredentialsManager.hash_credentials(credentials) == expected_hash


class ModelRegistry:
    """模型註冊中心 - 線程安全、支援熱切換與回退鏈"""
    
    def __init__(self):
        self._models: dict[str, ModelEntry] = {}
        self._credentials_store: dict[str, dict] = {}
        self._lock = threading.RLock()
        self._client_cache: dict[str, Any] = {}
        self._client_cache_ttl = 300  # 5分鐘緩存
        self._client_cache_timestamps: dict[str, float] = {}
    
    def _get_provider_client(self, provider: ProviderType, model_id: str, credentials: dict) -> Any:
        """獲取 Provider 客戶端實例（帶緩存）"""
        cache_key = f"{provider.value}:{model_id}"
        now = time.time()
        
        with self._lock:
            if cache_key in self._client_cache:
                if now - self._client_cache_timestamps.get(cache_key, 0) < self._client_cache_ttl:
                    return self._client_cache[cache_key]
        
        # 創建新客戶端
        client = self._create_client(provider, model_id, credentials)
        
        with self._lock:
            self._client_cache[cache_key] = client
            self._client_cache_timestamps[cache_key] = now
        
        return client
    
    def _create_client(self, provider: ProviderType, model_id: str, credentials: dict) -> Any:
        """創建 Provider 客戶端"""
        if provider == ProviderType.OPENAI:
            try:
                from openai import OpenAI
                return OpenAI(
                    api_key=credentials.get("api_key"),
                    base_url=credentials.get("base_url", "https://api.openai.com/v1")
                )
            except ImportError:
                return {"type": "openai", "model": model_id, "config": credentials}
        
        elif provider == ProviderType.ANTHROPIC:
            try:
                from anthropic import Anthropic
                return Anthropic(
                    api_key=credentials.get("api_key"),
                    base_url=credentials.get("base_url", "https://api.anthropic.com")
                )
            except ImportError:
                return {"type": "anthropic", "model": model_id, "config": credentials}
        
        elif provider == ProviderType.OPENROUTER:
            try:
                from openai import OpenAI
                return OpenAI(
                    api_key=credentials.get("api_key"),
                    base_url=credentials.get("base_url", "https://openrouter.ai/api/v1")
                )
            except ImportError:
                return {"type": "openrouter", "model": model_id, "config": credentials}
        
        elif provider == ProviderType.LOCAL:
            return {"type": "local", "model": model_id, "config": credentials}
        
        raise ValueError(f"不支援的 Provider: {provider}")
    
    def register_model(
        self,
        name: str,
        provider: str,
        model_id: str,
        credentials: dict,
        params: dict,
        fallback: Optional[str] = None
    ) -> ModelEntry:
        """註冊模型"""
        with self._lock:
            if name in self._models:
                raise ValueError(f"模型 '{name}' 已存在")
            
            # 驗證 provider
            try:
                provider_type = ProviderType(provider.lower())
            except ValueError:
                raise ValueError(f"不支援的 Provider: {provider}")
            
            # 檢查 fallback 是否存在
            if fallback and fallback not in self._models:
                raise ValueError(f"回退模型 '{fallback}' 不存在")
            
            # 檢查回退環
            if fallback and self._would_create_cycle(name, fallback):
                raise ValueError(f"添加回退會形成環: {name} -> {fallback}")
            
            credentials_hash = CredentialsManager.hash_credentials(credentials)
            
            entry = ModelEntry(
                name=name,
                provider=provider_type,
                model_id=model_id,
                credentials_hash=credentials_hash,
                params=params,
                fallback=fallback,
                is_active=True
            )
            
            self._models[name] = entry
            self._credentials_store[name] = credentials
            
            logger.info(f"模型註冊成功: {name} ({provider_type.value}:{model_id})")
            return entry
    
    def _would_create_cycle(self, new_name: str, fallback: str) -> bool:
        """檢查添加回退是否會形成環"""
        visited = set()
        current = fallback
        while current:
            if current == new_name:
                return True
            if current in visited:
                return True
            visited.add(current)
            if current in self._models:
                current = self._models[current].fallback
            else:
                break
        return False
    
    def unregister_model(self, name: str) -> bool:
        """取消註冊模型"""
        with self._lock:
            if name not in self._models:
                return False
            
            # 檢查是否被其他模型作為 fallback
            for entry in self._models.values():
                if entry.fallback == name:
                    raise ValueError(f"模型 '{name}' 被其他模型作為回退，無法刪除")
            
            del self._models[name]
            if name in self._credentials_store:
                del self._credentials_store[name]
            
            # 清理緩存
            cache_keys_to_remove = []
            for cache_key in self._client_cache:
                if cache_key.startswith(f"{self._models.get(name, None)}"):
                    cache_keys_to_remove.append(cache_key)
            for key in cache_keys_to_remove:
                del self._client_cache[key]
                if key in self._client_cache_timestamps:
                    del self._client_cache_timestamps[key]
            
            logger.info(f"模型取消註冊: {name}")
            return True
    
    def resolve_model(self, name: str) -> ResolvedModel:
        """解析模型 - 含回退鏈構建"""
        with self._lock:
            if name not in self._models:
                raise KeyError(f"模型 '{name}' 不存在")
            
            entry = self._models[name]
            if not entry.is_active:
                raise RuntimeError(f"模型 '{name}' 已停用")
            
            # 獲取憑證
            credentials = self._credentials_store.get(name, {})
            
            # 驗證憑證
            if not CredentialsManager.validate_credentials(credentials, entry.credentials_hash):
                raise RuntimeError(f"模型 '{name}' 憑證驗證失敗")
            
            # 獲取客戶端
            client = self._get_provider_client(entry.provider, entry.model_id, credentials)
            
            # 構建回退鏈
            fallback_chain = self._build_fallback_chain(name)
            
            # 合併參數
            effective_params = {**entry.params}
            
            return ResolvedModel(
                entry=entry,
                client=client,
                effective_params=effective_params,
                fallback_chain=fallback_chain
            )
    
    def _build_fallback_chain(self, name: str) -> list:
        """構建回退鏈"""
        chain = []
        visited = set()
        current = self._models[name].fallback
        
        while current and current not in visited:
            if current not in self._models:
                break
            if not self._models[current].is_active:
                current = self._models[current].fallback
                continue
            
            chain.append(current)
            visited.add(current)
            current = self._models[current].fallback
        
        return chain
    
    def get_fallback_chain(self, name: str) -> list:
        """獲取回退鏈（不解析模型）"""
        with self._lock:
            if name not in self._models:
                raise KeyError(f"模型 '{name}' 不存在")
            return self._build_fallback_chain(name)
    
    def get_model(self, name: str) -> Optional[ModelEntry]:
        """獲取模型條目"""
        with self._lock:
            return self._models.get(name)
    
    def set_active(self, name: str, active: bool) -> bool:
        """設置模型啟用/停用狀態"""
        with self._lock:
            if name not in self._models:
                return False
            self._models[name].is_active = active
            self._models[name].updated_at = time.time()
            logger.info(f"模型 '{name}' 狀態變更: {'啟用' if active else '停用'}")
            return True
    
    def list_models(self, active_only: bool = False) -> list:
        """列出所有模型"""
        with self._lock:
            result = []
            for entry in self._models.values():
                if active_only and not entry.is_active:
                    continue
                result.append({
                    "name": entry.name,
                    "provider": entry.provider.value,
                    "model_id": entry.model_id,
                    "fallback": entry.fallback,
                    "is_active": entry.is_active,
                    "health_status": entry.health_status,
                    "created_at": entry.created_at,
                    "updated_at": entry.updated_at,
                })
            return result
    
    def health_check(self, name: str) -> bool:
        """單一模型健康檢查"""
        with self._lock:
            if name not in self._models:
                return False
            
            entry = self._models[name]
            if not entry.is_active:
                entry.health_status = "inactive"
                entry.last_health_check = time.time()
                return False
            
            try:
                credentials = self._credentials_store.get(name, {})
                if not CredentialsManager.validate_credentials(credentials, entry.credentials_hash):
                    entry.health_status = "invalid_credentials"
                    entry.last_health_check = time.time()
                    return False
                
                client = self._get_provider_client(entry.provider, entry.model_id, credentials)
                entry.health_status = "healthy"
                entry.last_health_check = time.time()
                return True
            except Exception as e:
                logger.warning(f"健康檢查失敗 {name}: {e}")
                entry.health_status = "unhealthy"
                entry.last_health_check = time.time()
                return False
    
    def health_check_all(self) -> dict[str, bool]:
        """批量健康檢查"""
        with self._lock:
            results = {}
            for name in self._models:
                results[name] = self.health_check(name)
            return results
    
    def clear_client_cache(self):
        """清理客戶端緩存"""
        with self._lock:
            self._client_cache.clear()
            self._client_cache_timestamps.clear()


# 全局註冊表單例
_global_registry: Optional[ModelRegistry] = None


def get_registry() -> ModelRegistry:
    """獲取全局註冊表單例"""
    global _global_registry
    if _global_registry is None:
        _global_registry = ModelRegistry()
    return _global_registry


def register_model(
    name: str,
    provider: str,
    model_id: str,
    credentials: dict,
    params: dict,
    fallback: Optional[str] = None
) -> ModelEntry:
    """便捷函數：註冊模型"""
    return get_registry().register_model(name, provider, model_id, credentials, params, fallback)


def resolve_model(name: str) -> ResolvedModel:
    """便捷函數：解析模型"""
    return get_registry().resolve_model(name)


def unregister_model(name: str) -> bool:
    """便捷函數：取消註冊模型"""
    return get_registry().unregister_model(name)


def list_models(active_only: bool = False) -> list:
    """便捷函數：列出模型"""
    return get_registry().list_models(active_only)


def get_fallback_chain(name: str) -> list:
    """便捷函數：獲取回退鏈"""
    return get_registry().get_fallback_chain(name)


def health_check_all() -> dict[str, bool]:
    """便捷函數：批量健康檢查"""
    return get_registry().health_check_all()
