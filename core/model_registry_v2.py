"""
Smart Model Registry V2 - Admin-First Model Management System
Fourth Prompt Implementation - Future-proof model governance
"""
import os
import json
import asyncio
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Set, Tuple
from pydantic import BaseModel, Field
from enum import Enum
import hashlib
import httpx
from cryptography.fernet import Fernet

from .openrouter_client import openrouter_client
from auth import auth_manager

logger = logging.getLogger(__name__)

class ModelCapability(str, Enum):
    TEXT = "text"
    IMAGE = "image"
    AUDIO = "audio"
    VIDEO = "video"
    CODE = "code"
    REASONING = "reasoning"
    MULTIMODAL = "multimodal"

class LatencyClass(str, Enum):
    FAST = "fast"
    MEDIUM = "medium"
    HEAVY = "heavy"

class ModelStatus(str, Enum):
    ENABLED = "enabled"
    DISABLED = "disabled"
    TESTING = "testing"
    FAILED = "failed"

class ProviderType(str, Enum):
    OPENROUTER = "openrouter"
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GOOGLE = "google"
    CUSTOM = "custom"

class ModelEntry(BaseModel):
    """Core model registry entry"""
    model_id: str
    display_name: str
    provider: ProviderType
    capabilities: Set[ModelCapability]
    context_window: int
    cost_multiplier: float = 1.0
    latency_class: LatencyClass
    status: ModelStatus = ModelStatus.ENABLED
    openrouter_id: Optional[str] = None
    api_endpoint: Optional[str] = None
    max_tokens: Optional[int] = None
    temperature_range: Tuple[float, float] = (0.0, 2.0)
    description: Optional[str] = None
    tags: Set[str] = Field(default_factory=set)
    health_score: float = 1.0
    last_health_check: Optional[datetime] = None
    error_rate: float = 0.0
    avg_latency: float = 0.0
    usage_count: int = 0
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

class LogicalAlias(BaseModel):
    """Logical model alias representing a role"""
    alias_name: str
    description: str
    primary_model_id: str
    backup_model_ids: List[str] = Field(default_factory=list)
    ir_modes: List[str] = Field(default_factory=list)
    required_capabilities: Set[ModelCapability] = Field(default_factory=set)
    enabled: bool = True
    fallback_strategy: str = "sequential"  # sequential, random, weighted
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

class APIKeyEntry(BaseModel):
    """Encrypted API key entry"""
    key_id: str
    provider: str
    encrypted_key: str
    key_name: str
    is_active: bool = True
    priority: int = 1
    usage_count: int = 0
    last_used: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

class ModelRegistryConfig(BaseModel):
    """Registry configuration"""
    default_timeout: int = 30
    health_check_interval: int = 300  # 5 minutes
    max_retry_attempts: int = 3
    fallback_enabled: bool = True
    cost_optimization_enabled: bool = False
    auto_failover_enabled: bool = True

class SmartModelRegistry:
    """Smart Model Registry with Admin Control"""
    
    def __init__(self):
        self.models: Dict[str, ModelEntry] = {}
        self.aliases: Dict[str, LogicalAlias] = {}
        self.api_keys: Dict[str, APIKeyEntry] = {}
        self.config = ModelRegistryConfig()
        self.encryption_key = self._get_or_create_encryption_key()
        self.cipher_suite = Fernet(self.encryption_key)
        
        # Initialize default models and aliases
        self._initialize_default_models()
        self._initialize_default_aliases()
        
        # Start health monitoring
        self._health_monitor_task = None
        
    def _get_or_create_encryption_key(self) -> bytes:
        """Get or create encryption key for API keys"""
        key_file = "model_registry_key.key"
        try:
            if os.path.exists(key_file):
                with open(key_file, 'rb') as f:
                    return f.read()
            else:
                key = Fernet.generate_key()
                with open(key_file, 'wb') as f:
                    f.write(key)
                return key
        except Exception as e:
            logger.error(f"Error handling encryption key: {e}")
            return Fernet.generate_key()
    
    def _initialize_default_models(self):
        """Initialize default OpenRouter models"""
        default_models = [
            # Flash IR Models
            ModelEntry(
                model_id="flash_text_model",
                display_name="Flash Text Model",
                provider=ProviderType.OPENROUTER,
                capabilities={ModelCapability.TEXT, ModelCapability.REASONING},
                context_window=4096,
                cost_multiplier=0.5,
                latency_class=LatencyClass.FAST,
                openrouter_id="meta-llama/llama-3.1-8b-instruct:free",
                description="Fast model for quick responses"
            ),
            
            # Deep IR Models
            ModelEntry(
                model_id="seed_flash_model",
                display_name="Seed-1.6-Flash",
                provider=ProviderType.OPENROUTER,
                capabilities={ModelCapability.TEXT, ModelCapability.REASONING, ModelCapability.CODE},
                context_window=65536,
                cost_multiplier=1.2,
                latency_class=LatencyClass.MEDIUM,
                openrouter_id="meta-llama/llama-3.1-405b-instruct",
                description="Large context reasoning model"
            ),
            
            ModelEntry(
                model_id="qwen3_model",
                display_name="Qwen-3",
                provider=ProviderType.OPENROUTER,
                capabilities={ModelCapability.TEXT, ModelCapability.REASONING},
                context_window=32768,
                cost_multiplier=1.0,
                latency_class=LatencyClass.MEDIUM,
                openrouter_id="qwen/qwen-2.5-72b-instruct",
                description="Balanced reasoning model"
            ),
            
            ModelEntry(
                model_id="gamma_three_model",
                display_name="Gamma Three",
                provider=ProviderType.OPENROUTER,
                capabilities={ModelCapability.TEXT, ModelCapability.MULTIMODAL},
                context_window=128000,
                cost_multiplier=1.5,
                latency_class=LatencyClass.HEAVY,
                openrouter_id="google/gemini-2.0-flash-exp",
                description="Multimodal large model"
            ),
            
            # Hyper Auto Models
            ModelEntry(
                model_id="deepseek_r1_model",
                display_name="DeepSeek R1",
                provider=ProviderType.OPENROUTER,
                capabilities={ModelCapability.TEXT, ModelCapability.REASONING, ModelCapability.CODE},
                context_window=65536,
                cost_multiplier=2.0,
                latency_class=LatencyClass.HEAVY,
                openrouter_id="deepseek/deepseek-r1-distill-llama-70b",
                description="Advanced reasoning model"
            ),
            
            ModelEntry(
                model_id="qwen_reasoning_model",
                display_name="Qwen Reasoning",
                provider=ProviderType.OPENROUTER,
                capabilities={ModelCapability.TEXT, ModelCapability.REASONING},
                context_window=32768,
                cost_multiplier=1.3,
                latency_class=LatencyClass.MEDIUM,
                openrouter_id="qwen/qwen-2.5-32b-instruct",
                description="Focused reasoning model"
            ),
            
            ModelEntry(
                model_id="minimax_m1_model",
                display_name="MiniMax M1 80k",
                provider=ProviderType.OPENROUTER,
                capabilities={ModelCapability.TEXT, ModelCapability.REASONING},
                context_window=80000,
                cost_multiplier=1.8,
                latency_class=LatencyClass.HEAVY,
                openrouter_id="minimax/minimax-01",
                description="Large context specialized model"
            ),
            
            ModelEntry(
                model_id="gpt_oss_120b_model",
                display_name="GPT-OSS 120B",
                provider=ProviderType.OPENROUTER,
                capabilities={ModelCapability.TEXT, ModelCapability.REASONING, ModelCapability.CODE},
                context_window=128000,
                cost_multiplier=2.5,
                latency_class=LatencyClass.HEAVY,
                openrouter_id="microsoft/phi-4",
                description="Large open-source model"
            ),
            
            # Hyper Pro Models
            ModelEntry(
                model_id="gemini_pro_model",
                display_name="Gemini 3.0 Pro",
                provider=ProviderType.OPENROUTER,
                capabilities={ModelCapability.TEXT, ModelCapability.MULTIMODAL, ModelCapability.REASONING},
                context_window=2000000,
                cost_multiplier=3.0,
                latency_class=LatencyClass.HEAVY,
                openrouter_id="google/gemini-2.0-flash-thinking-exp",
                description="Premium multimodal model"
            ),
            
            ModelEntry(
                model_id="openai_pro_model",
                display_name="OpenAI 5 Pro",
                provider=ProviderType.OPENROUTER,
                capabilities={ModelCapability.TEXT, ModelCapability.REASONING, ModelCapability.CODE},
                context_window=200000,
                cost_multiplier=4.0,
                latency_class=LatencyClass.HEAVY,
                openrouter_id="openai/gpt-4o",
                description="Premium OpenAI model"
            ),
            
            # Native Model
            ModelEntry(
                model_id="native_primary_model",
                display_name="Native LLaMA 3.3 Lemotron",
                provider=ProviderType.CUSTOM,
                capabilities={ModelCapability.TEXT, ModelCapability.REASONING, ModelCapability.CODE},
                context_window=128000,
                cost_multiplier=0.1,
                latency_class=LatencyClass.MEDIUM,
                api_endpoint="http://localhost:11434/api/generate",
                description="Local native model for synthesis"
            ),
            
            # Image Generation
            ModelEntry(
                model_id="image_generation_model",
                display_name="Stable Diffusion",
                provider=ProviderType.OPENROUTER,
                capabilities={ModelCapability.IMAGE},
                context_window=0,
                cost_multiplier=2.0,
                latency_class=LatencyClass.HEAVY,
                openrouter_id="stability-ai/stable-diffusion-3",
                description="Image generation model"
            )
        ]
        
        for model in default_models:
            self.models[model.model_id] = model
    
    def _initialize_default_aliases(self):
        """Initialize default logical aliases"""
        default_aliases = [
            LogicalAlias(
                alias_name="flash_text_model",
                description="Primary model for Flash IR mode",
                primary_model_id="flash_text_model",
                backup_model_ids=["qwen3_model"],
                ir_modes=["flash"],
                required_capabilities={ModelCapability.TEXT, ModelCapability.REASONING}
            ),
            
            LogicalAlias(
                alias_name="deep_reasoning_model",
                description="Primary model for Deep IR mode",
                primary_model_id="seed_flash_model",
                backup_model_ids=["qwen3_model", "gamma_three_model"],
                ir_modes=["deep"],
                required_capabilities={ModelCapability.TEXT, ModelCapability.REASONING}
            ),
            
            LogicalAlias(
                alias_name="hyper_verifier_model",
                description="Primary model for Hyper Auto verification",
                primary_model_id="deepseek_r1_model",
                backup_model_ids=["qwen_reasoning_model", "minimax_m1_model"],
                ir_modes=["hyper_auto"],
                required_capabilities={ModelCapability.TEXT, ModelCapability.REASONING}
            ),
            
            LogicalAlias(
                alias_name="hyper_pro_model",
                description="Premium model for Hyper Pro mode",
                primary_model_id="gemini_pro_model",
                backup_model_ids=["openai_pro_model", "deepseek_r1_model"],
                ir_modes=["hyper_pro"],
                required_capabilities={ModelCapability.TEXT, ModelCapability.MULTIMODAL}
            ),
            
            LogicalAlias(
                alias_name="native_primary_model",
                description="Native model for final synthesis",
                primary_model_id="native_primary_model",
                backup_model_ids=[],
                ir_modes=["deep", "hyper_auto", "hyper_pro"],
                required_capabilities={ModelCapability.TEXT, ModelCapability.REASONING}
            ),
            
            LogicalAlias(
                alias_name="image_generation_model",
                description="Model for image generation",
                primary_model_id="image_generation_model",
                backup_model_ids=[],
                ir_modes=[],
                required_capabilities={ModelCapability.IMAGE}
            )
        ]
        
        for alias in default_aliases:
            self.aliases[alias.alias_name] = alias
    
    async def register_model(self, model_data: Dict[str, Any], admin_user_id: str) -> ModelEntry:
        """Register a new model (admin only)"""
        # Verify admin permissions
        user = auth_manager.get_user_by_id(admin_user_id)
        if not user or user.role != "admin":
            raise PermissionError("Admin access required")
        
        # Create model entry
        model = ModelEntry(**model_data)
        model.updated_at = datetime.utcnow()
        
        # Validate model exists on OpenRouter if applicable
        if model.provider == ProviderType.OPENROUTER and model.openrouter_id:
            try:
                await self._test_openrouter_model(model.openrouter_id)
                model.status = ModelStatus.ENABLED
            except Exception as e:
                logger.error(f"Model validation failed: {e}")
                model.status = ModelStatus.FAILED
        
        self.models[model.model_id] = model
        await self._log_admin_action("register_model", admin_user_id, model.model_id)
        
        return model
    
    async def update_model(self, model_id: str, updates: Dict[str, Any], admin_user_id: str) -> ModelEntry:
        """Update existing model (admin only)"""
        user = auth_manager.get_user_by_id(admin_user_id)
        if not user or user.role != "admin":
            raise PermissionError("Admin access required")
        
        if model_id not in self.models:
            raise ValueError(f"Model {model_id} not found")
        
        model = self.models[model_id]
        for key, value in updates.items():
            if hasattr(model, key):
                setattr(model, key, value)
        
        model.updated_at = datetime.utcnow()
        await self._log_admin_action("update_model", admin_user_id, model_id)
        
        return model
    
    async def delete_model(self, model_id: str, admin_user_id: str) -> bool:
        """Delete model (admin only)"""
        user = auth_manager.get_user_by_id(admin_user_id)
        if not user or user.role != "admin":
            raise PermissionError("Admin access required")
        
        if model_id not in self.models:
            return False
        
        # Check if model is in use by any alias
        for alias in self.aliases.values():
            if alias.primary_model_id == model_id or model_id in alias.backup_model_ids:
                raise ValueError(f"Model {model_id} is in use by alias {alias.alias_name}")
        
        del self.models[model_id]
        await self._log_admin_action("delete_model", admin_user_id, model_id)
        
        return True
    
    async def create_alias(self, alias_data: Dict[str, Any], admin_user_id: str) -> LogicalAlias:
        """Create logical alias (admin only)"""
        user = auth_manager.get_user_by_id(admin_user_id)
        if not user or user.role != "admin":
            raise PermissionError("Admin access required")
        
        alias = LogicalAlias(**alias_data)
        alias.updated_at = datetime.utcnow()
        
        # Validate primary model exists
        if alias.primary_model_id not in self.models:
            raise ValueError(f"Primary model {alias.primary_model_id} not found")
        
        # Validate backup models exist
        for backup_id in alias.backup_model_ids:
            if backup_id not in self.models:
                raise ValueError(f"Backup model {backup_id} not found")
        
        self.aliases[alias.alias_name] = alias
        await self._log_admin_action("create_alias", admin_user_id, alias.alias_name)
        
        return alias
    
    async def update_alias(self, alias_name: str, updates: Dict[str, Any], admin_user_id: str) -> LogicalAlias:
        """Update logical alias (admin only)"""
        user = auth_manager.get_user_by_id(admin_user_id)
        if not user or user.role != "admin":
            raise PermissionError("Admin access required")
        
        if alias_name not in self.aliases:
            raise ValueError(f"Alias {alias_name} not found")
        
        alias = self.aliases[alias_name]
        for key, value in updates.items():
            if hasattr(alias, key):
                setattr(alias, key, value)
        
        alias.updated_at = datetime.utcnow()
        await self._log_admin_action("update_alias", admin_user_id, alias_name)
        
        return alias
    
    async def delete_alias(self, alias_name: str, admin_user_id: str) -> bool:
        """Delete logical alias (admin only)"""
        user = auth_manager.get_user_by_id(admin_user_id)
        if not user or user.role != "admin":
            raise PermissionError("Admin access required")
        
        if alias_name not in self.aliases:
            return False
        
        del self.aliases[alias_name]
        await self._log_admin_action("delete_alias", admin_user_id, alias_name)
        
        return True
    
    async def add_api_key(self, key_data: Dict[str, Any], admin_user_id: str) -> APIKeyEntry:
        """Add API key (admin only)"""
        user = auth_manager.get_user_by_id(admin_user_id)
        if not user or user.role != "admin":
            raise PermissionError("Admin access required")
        
        # Encrypt the key
        encrypted_key = self.cipher_suite.encrypt(key_data["key"].encode()).decode()
        
        api_key = APIKeyEntry(
            key_id=key_data.get("key_id", f"key_{datetime.utcnow().timestamp()}"),
            provider=key_data["provider"],
            encrypted_key=encrypted_key,
            key_name=key_data["key_name"],
            priority=key_data.get("priority", 1),
            expires_at=key_data.get("expires_at")
        )
        
        self.api_keys[api_key.key_id] = api_key
        await self._log_admin_action("add_api_key", admin_user_id, api_key.key_id)
        
        return api_key
    
    async def get_api_key(self, provider: str) -> Optional[str]:
        """Get decrypted API key for provider"""
        # Find active keys for provider
        provider_keys = [
            key for key in self.api_keys.values()
            if key.provider == provider and key.is_active and
            (not key.expires_at or key.expires_at > datetime.utcnow())
        ]
        
        if not provider_keys:
            return None
        
        # Sort by priority and usage
        provider_keys.sort(key=lambda k: (k.priority, k.usage_count))
        
        # Get the best key
        best_key = provider_keys[0]
        best_key.usage_count += 1
        best_key.last_used = datetime.utcnow()
        
        # Decrypt and return
        try:
            decrypted_key = self.cipher_suite.decrypt(best_key.encrypted_key.encode()).decode()
            return decrypted_key
        except Exception as e:
            logger.error(f"Error decrypting API key: {e}")
            return None
    
    async def resolve_alias(self, alias_name: str) -> Optional[ModelEntry]:
        """Resolve logical alias to actual model with fallback"""
        if alias_name not in self.aliases:
            return None
        
        alias = self.aliases[alias_name]
        if not alias.enabled:
            return None
        
        # Try primary model first
        primary_model = self.models.get(alias.primary_model_id)
        if primary_model and primary_model.status == ModelStatus.ENABLED:
            return primary_model
        
        # Try backup models
        for backup_id in alias.backup_model_ids:
            backup_model = self.models.get(backup_id)
            if backup_model and backup_model.status == ModelStatus.ENABLED:
                return backup_model
        
        return None
    
    async def get_models_for_ir_mode(self, ir_mode: str) -> List[ModelEntry]:
        """Get available models for specific IR mode"""
        available_models = []
        
        for alias in self.aliases.values():
            if ir_mode in alias.ir_modes and alias.enabled:
                model = await self.resolve_alias(alias.alias_name)
                if model:
                    available_models.append(model)
        
        return available_models
    
    async def health_check_all_models(self) -> Dict[str, Dict[str, Any]]:
        """Perform health check on all models"""
        results = {}
        
        for model_id, model in self.models.items():
            try:
                start_time = datetime.utcnow()
                
                if model.provider == ProviderType.OPENROUTER and model.openrouter_id:
                    # Test OpenRouter model
                    await self._test_openrouter_model(model.openrouter_id)
                    model.health_score = 1.0
                    model.status = ModelStatus.ENABLED
                elif model.provider == ProviderType.CUSTOM and model.api_endpoint:
                    # Test custom model
                    await self._test_custom_model(model.api_endpoint)
                    model.health_score = 1.0
                    model.status = ModelStatus.ENABLED
                else:
                    model.health_score = 0.5
                    model.status = ModelStatus.DISABLED
                
                end_time = datetime.utcnow()
                model.avg_latency = (end_time - start_time).total_seconds()
                model.last_health_check = end_time
                
                results[model_id] = {
                    "status": "healthy",
                    "latency": model.avg_latency,
                    "health_score": model.health_score
                }
                
            except Exception as e:
                logger.error(f"Health check failed for {model_id}: {e}")
                model.health_score = 0.0
                model.status = ModelStatus.FAILED
                model.error_rate = min(model.error_rate + 0.1, 1.0)
                
                results[model_id] = {
                    "status": "failed",
                    "error": str(e),
                    "health_score": model.health_score
                }
        
        return results
    
    async def _test_openrouter_model(self, model_id: str) -> bool:
        """Test OpenRouter model availability"""
        try:
            # Use OpenRouter client to test model
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(
                    f"https://openrouter.ai/api/v1/models/{model_id}",
                    headers={"Authorization": f"Bearer {await self.get_api_key('openrouter')}"}
                )
                return response.status_code == 200
        except Exception as e:
            logger.error(f"OpenRouter model test failed: {e}")
            return False
    
    async def _test_custom_model(self, endpoint: str) -> bool:
        """Test custom model endpoint"""
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    endpoint,
                    json={"model": "test", "prompt": "test", "stream": False}
                )
                return response.status_code == 200
        except Exception as e:
            logger.error(f"Custom model test failed: {e}")
            return False
    
    async def _log_admin_action(self, action: str, admin_id: str, target: str):
        """Log admin actions for audit"""
        log_entry = {
            "action": action,
            "admin_id": admin_id,
            "target": target,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        # In production, store in database
        logger.info(f"Admin action: {log_entry}")
    
    def get_registry_stats(self) -> Dict[str, Any]:
        """Get registry statistics"""
        total_models = len(self.models)
        enabled_models = len([m for m in self.models.values() if m.status == ModelStatus.ENABLED])
        total_aliases = len(self.aliases)
        enabled_aliases = len([a for a in self.aliases.values() if a.enabled])
        total_keys = len(self.api_keys)
        active_keys = len([k for k in self.api_keys.values() if k.is_active])
        
        return {
            "total_models": total_models,
            "enabled_models": enabled_models,
            "total_aliases": total_aliases,
            "enabled_aliases": enabled_aliases,
            "total_api_keys": total_keys,
            "active_api_keys": active_keys,
            "health_check_interval": self.config.health_check_interval,
            "auto_failover_enabled": self.config.auto_failover_enabled
        }
    
    def export_config(self) -> Dict[str, Any]:
        """Export registry configuration (admin only)"""
        return {
            "models": {k: v.dict() for k, v in self.models.items()},
            "aliases": {k: v.dict() for k, v in self.aliases.items()},
            "config": self.config.dict(),
            "exported_at": datetime.utcnow().isoformat()
        }
    
    async def import_config(self, config_data: Dict[str, Any], admin_user_id: str) -> bool:
        """Import registry configuration (admin only)"""
        user = auth_manager.get_user_by_id(admin_user_id)
        if not user or user.role != "admin":
            raise PermissionError("Admin access required")
        
        try:
            # Import models
            if "models" in config_data:
                for model_id, model_data in config_data["models"].items():
                    model = ModelEntry(**model_data)
                    self.models[model_id] = model
            
            # Import aliases
            if "aliases" in config_data:
                for alias_name, alias_data in config_data["aliases"].items():
                    alias = LogicalAlias(**alias_data)
                    self.aliases[alias_name] = alias
            
            # Import config
            if "config" in config_data:
                self.config = ModelRegistryConfig(**config_data["config"])
            
            await self._log_admin_action("import_config", admin_user_id, "registry")
            return True
            
        except Exception as e:
            logger.error(f"Config import failed: {e}")
            return False

# Global registry instance
smart_model_registry = SmartModelRegistry()
