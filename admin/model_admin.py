"""
Model Admin Panel - Smart Model Registry Management
Fourth Prompt Implementation - Admin Control Plane
"""
import os
import json
import asyncio
from datetime import datetime
from typing import Dict, List, Optional, Any
from fastapi import HTTPException, status
from pydantic import BaseModel, Field
import logging

from core.model_registry_v2 import (
    smart_model_registry, 
    ModelEntry, 
    LogicalAlias, 
    APIKeyEntry,
    ModelCapability,
    ProviderType,
    LatencyClass,
    ModelStatus
)
from auth import auth_manager

logger = logging.getLogger(__name__)

# Request/Response Models
class ModelRegistrationRequest(BaseModel):
    model_id: str
    display_name: str
    provider: ProviderType
    capabilities: List[str]
    context_window: int
    cost_multiplier: float = 1.0
    latency_class: LatencyClass
    openrouter_id: Optional[str] = None
    api_endpoint: Optional[str] = None
    max_tokens: Optional[int] = None
    temperature_range: tuple[float, float] = (0.0, 2.0)
    description: Optional[str] = None
    tags: List[str] = []

class AliasCreationRequest(BaseModel):
    alias_name: str
    description: str
    primary_model_id: str
    backup_model_ids: List[str] = []
    ir_modes: List[str] = []
    required_capabilities: List[str] = []
    fallback_strategy: str = "sequential"

class APIKeyRequest(BaseModel):
    key_id: Optional[str] = None
    provider: str
    key: str
    key_name: str
    priority: int = 1
    expires_at: Optional[datetime] = None

class ModelAdminPanel:
    """Admin Control Panel for Model Registry"""
    
    def __init__(self):
        self.registry = smart_model_registry
    
    async def get_model_registry_overview(self, admin_user_id: str) -> Dict[str, Any]:
        """Get complete model registry overview"""
        user = auth_manager.get_user_by_id(admin_user_id)
        if not user or user.role != "admin":
            raise HTTPException(status_code=403, detail="Admin access required")
        
        models = []
        for model_id, model in self.registry.models.items():
            models.append({
                "model_id": model.model_id,
                "display_name": model.display_name,
                "provider": model.provider.value,
                "capabilities": list(model.capabilities),
                "context_window": model.context_window,
                "cost_multiplier": model.cost_multiplier,
                "latency_class": model.latency_class.value,
                "status": model.status.value,
                "health_score": model.health_score,
                "avg_latency": model.avg_latency,
                "error_rate": model.error_rate,
                "usage_count": model.usage_count,
                "last_health_check": model.last_health_check.isoformat() if model.last_health_check else None,
                "created_at": model.created_at.isoformat(),
                "updated_at": model.updated_at.isoformat()
            })
        
        aliases = []
        for alias_name, alias in self.registry.aliases.items():
            aliases.append({
                "alias_name": alias.alias_name,
                "description": alias.description,
                "primary_model_id": alias.primary_model_id,
                "backup_model_ids": alias.backup_model_ids,
                "ir_modes": alias.ir_modes,
                "required_capabilities": list(alias.required_capabilities),
                "enabled": alias.enabled,
                "fallback_strategy": alias.fallback_strategy,
                "created_at": alias.created_at.isoformat(),
                "updated_at": alias.updated_at.isoformat()
            })
        
        api_keys = []
        for key_id, key in self.registry.api_keys.items():
            api_keys.append({
                "key_id": key.key_id,
                "provider": key.provider,
                "key_name": key.key_name,
                "is_active": key.is_active,
                "priority": key.priority,
                "usage_count": key.usage_count,
                "last_used": key.last_used.isoformat() if key.last_used else None,
                "expires_at": key.expires_at.isoformat() if key.expires_at else None,
                "created_at": key.created_at.isoformat(),
                "updated_at": key.updated_at.isoformat()
            })
        
        return {
            "models": models,
            "aliases": aliases,
            "api_keys": api_keys,
            "stats": self.registry.get_registry_stats()
        }
    
    async def register_new_model(self, request: ModelRegistrationRequest, admin_user_id: str) -> ModelEntry:
        """Register a new model in the registry"""
        user = auth_manager.get_user_by_id(admin_user_id)
        if not user or user.role != "admin":
            raise HTTPException(status_code=403, detail="Admin access required")
        
        # Validate model ID uniqueness
        if request.model_id in self.registry.models:
            raise HTTPException(
                status_code=400, 
                detail=f"Model with ID '{request.model_id}' already exists"
            )
        
        # Convert capabilities
        capabilities = set()
        for cap in request.capabilities:
            try:
                capabilities.add(ModelCapability(cap))
            except ValueError:
                raise HTTPException(status_code=400, detail=f"Invalid capability: {cap}")
        
        # Create model entry
        model_data = request.dict()
        model_data["capabilities"] = capabilities
        
        try:
            model = await self.registry.register_model(model_data, admin_user_id)
            return model
        except Exception as e:
            logger.error(f"Model registration failed: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    async def update_model_config(self, model_id: str, updates: Dict[str, Any], admin_user_id: str) -> ModelEntry:
        """Update existing model configuration"""
        user = auth_manager.get_user_by_id(admin_user_id)
        if not user or user.role != "admin":
            raise HTTPException(status_code=403, detail="Admin access required")
        
        # Convert capabilities if present
        if "capabilities" in updates:
            capabilities = set()
            for cap in updates["capabilities"]:
                try:
                    capabilities.add(ModelCapability(cap))
                except ValueError:
                    raise HTTPException(status_code=400, detail=f"Invalid capability: {cap}")
            updates["capabilities"] = capabilities
        
        try:
            model = await self.registry.update_model(model_id, updates, admin_user_id)
            return model
        except ValueError as e:
            raise HTTPException(status_code=404, detail=str(e))
        except Exception as e:
            logger.error(f"Model update failed: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    async def delete_model(self, model_id: str, admin_user_id: str) -> bool:
        """Delete model from registry"""
        user = auth_manager.get_user_by_id(admin_user_id)
        if not user or user.role != "admin":
            raise HTTPException(status_code=403, detail="Admin access required")
        
        try:
            success = await self.registry.delete_model(model_id, admin_user_id)
            if not success:
                raise HTTPException(status_code=404, detail="Model not found")
            return True
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except Exception as e:
            logger.error(f"Model deletion failed: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    async def create_logical_alias(self, request: AliasCreationRequest, admin_user_id: str) -> LogicalAlias:
        """Create new logical alias"""
        user = auth_manager.get_user_by_id(admin_user_id)
        if not user or user.role != "admin":
            raise HTTPException(status_code=403, detail="Admin access required")
        
        # Validate alias name uniqueness
        if request.alias_name in self.registry.aliases:
            raise HTTPException(
                status_code=400,
                detail=f"Alias with name '{request.alias_name}' already exists"
            )
        
        # Convert required capabilities
        required_capabilities = set()
        for cap in request.required_capabilities:
            try:
                required_capabilities.add(ModelCapability(cap))
            except ValueError:
                raise HTTPException(status_code=400, detail=f"Invalid capability: {cap}")
        
        alias_data = request.dict()
        alias_data["required_capabilities"] = required_capabilities
        
        try:
            alias = await self.registry.create_alias(alias_data, admin_user_id)
            return alias
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except Exception as e:
            logger.error(f"Alias creation failed: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    async def update_logical_alias(self, alias_name: str, updates: Dict[str, Any], admin_user_id: str) -> LogicalAlias:
        """Update logical alias configuration"""
        user = auth_manager.get_user_by_id(admin_user_id)
        if not user or user.role != "admin":
            raise HTTPException(status_code=403, detail="Admin access required")
        
        # Convert capabilities if present
        if "required_capabilities" in updates:
            capabilities = set()
            for cap in updates["required_capabilities"]:
                try:
                    capabilities.add(ModelCapability(cap))
                except ValueError:
                    raise HTTPException(status_code=400, detail=f"Invalid capability: {cap}")
            updates["required_capabilities"] = capabilities
        
        try:
            alias = await self.registry.update_alias(alias_name, updates, admin_user_id)
            return alias
        except ValueError as e:
            raise HTTPException(status_code=404, detail=str(e))
        except Exception as e:
            logger.error(f"Alias update failed: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    async def delete_logical_alias(self, alias_name: str, admin_user_id: str) -> bool:
        """Delete logical alias"""
        user = auth_manager.get_user_by_id(admin_user_id)
        if not user or user.role != "admin":
            raise HTTPException(status_code=403, detail="Admin access required")
        
        try:
            success = await self.registry.delete_alias(alias_name, admin_user_id)
            if not success:
                raise HTTPException(status_code=404, detail="Alias not found")
            return True
        except Exception as e:
            logger.error(f"Alias deletion failed: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    async def add_api_key(self, request: APIKeyRequest, admin_user_id: str) -> APIKeyEntry:
        """Add new API key"""
        user = auth_manager.get_user_by_id(admin_user_id)
        if not user or user.role != "admin":
            raise HTTPException(status_code=403, detail="Admin access required")
        
        key_data = request.dict()
        if not key_data.get("key_id"):
            key_data["key_id"] = f"key_{datetime.utcnow().timestamp()}"
        
        try:
            api_key = await self.registry.add_api_key(key_data, admin_user_id)
            return api_key
        except Exception as e:
            logger.error(f"API key addition failed: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    async def test_model_health(self, model_id: str, admin_user_id: str) -> Dict[str, Any]:
        """Test specific model health"""
        user = auth_manager.get_user_by_id(admin_user_id)
        if not user or user.role != "admin":
            raise HTTPException(status_code=403, detail="Admin access required")
        
        if model_id not in self.registry.models:
            raise HTTPException(status_code=404, detail="Model not found")
        
        model = self.registry.models[model_id]
        
        try:
            start_time = datetime.utcnow()
            
            if model.provider == ProviderType.OPENROUTER and model.openrouter_id:
                success = await self.registry._test_openrouter_model(model.openrouter_id)
            elif model.provider == ProviderType.CUSTOM and model.api_endpoint:
                success = await self.registry._test_custom_model(model.api_endpoint)
            else:
                success = False
            
            end_time = datetime.utcnow()
            latency = (end_time - start_time).total_seconds()
            
            return {
                "model_id": model_id,
                "status": "healthy" if success else "failed",
                "latency": latency,
                "timestamp": end_time.isoformat()
            }
            
        except Exception as e:
            logger.error(f"Model health test failed: {e}")
            return {
                "model_id": model_id,
                "status": "failed",
                "error": str(e),
                "timestamp": datetime.utcnow().isoformat()
            }
    
    async def run_full_health_check(self, admin_user_id: str) -> Dict[str, Any]:
        """Run health check on all models"""
        user = auth_manager.get_user_by_id(admin_user_id)
        if not user or user.role != "admin":
            raise HTTPException(status_code=403, detail="Admin access required")
        
        try:
            results = await self.registry.health_check_all_models()
            return {
                "health_check_results": results,
                "timestamp": datetime.utcnow().isoformat(),
                "total_models": len(results),
                "healthy_models": len([r for r in results.values() if r["status"] == "healthy"])
            }
        except Exception as e:
            logger.error(f"Full health check failed: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    async def get_ir_mode_models(self, ir_mode: str, admin_user_id: str) -> List[Dict[str, Any]]:
        """Get models configured for specific IR mode"""
        user = auth_manager.get_user_by_id(admin_user_id)
        if not user or user.role != "admin":
            raise HTTPException(status_code=403, detail="Admin access required")
        
        try:
            models = await self.registry.get_models_for_ir_mode(ir_mode)
            return [
                {
                    "model_id": model.model_id,
                    "display_name": model.display_name,
                    "provider": model.provider.value,
                    "status": model.status.value,
                    "health_score": model.health_score,
                    "cost_multiplier": model.cost_multiplier
                }
                for model in models
            ]
        except Exception as e:
            logger.error(f"Failed to get IR mode models: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    async def switch_alias_model(self, alias_name: str, new_primary_model_id: str, admin_user_id: str) -> LogicalAlias:
        """Switch primary model for alias (hot-swap)"""
        user = auth_manager.get_user_by_id(admin_user_id)
        if not user or user.role != "admin":
            raise HTTPException(status_code=403, detail="Admin access required")
        
        if alias_name not in self.registry.aliases:
            raise HTTPException(status_code=404, detail="Alias not found")
        
        if new_primary_model_id not in self.registry.models:
            raise HTTPException(status_code=404, detail="New model not found")
        
        # Get current alias
        alias = self.registry.aliases[alias_name]
        old_primary = alias.primary_model_id
        
        # Update alias
        updates = {
            "primary_model_id": new_primary_model_id,
            "backup_model_ids": [old_primary] + [b for b in alias.backup_model_ids if b != new_primary_model_id]
        }
        
        try:
            updated_alias = await self.registry.update_alias(alias_name, updates, admin_user_id)
            logger.info(f"Alias {alias_name} switched from {old_primary} to {new_primary_model_id}")
            return updated_alias
        except Exception as e:
            logger.error(f"Alias model switch failed: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    async def export_registry_config(self, admin_user_id: str) -> Dict[str, Any]:
        """Export complete registry configuration"""
        user = auth_manager.get_user_by_id(admin_user_id)
        if not user or user.role != "admin":
            raise HTTPException(status_code=403, detail="Admin access required")
        
        try:
            return self.registry.export_config()
        except Exception as e:
            logger.error(f"Config export failed: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    async def import_registry_config(self, config_data: Dict[str, Any], admin_user_id: str) -> bool:
        """Import registry configuration"""
        user = auth_manager.get_user_by_id(admin_user_id)
        if not user or user.role != "admin":
            raise HTTPException(status_code=403, detail="Admin access required")
        
        try:
            success = await self.registry.import_config(config_data, admin_user_id)
            if success:
                logger.info(f"Registry config imported by admin {admin_user_id}")
            return success
        except Exception as e:
            logger.error(f"Config import failed: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    async def get_model_usage_stats(self, admin_user_id: str, days: int = 30) -> Dict[str, Any]:
        """Get model usage statistics"""
        user = auth_manager.get_user_by_id(admin_user_id)
        if not user or user.role != "admin":
            raise HTTPException(status_code=403, detail="Admin access required")
        
        # Calculate usage stats
        total_usage = sum(model.usage_count for model in self.registry.models.values())
        
        model_stats = []
        for model_id, model in self.registry.models.items():
            model_stats.append({
                "model_id": model_id,
                "display_name": model.display_name,
                "usage_count": model.usage_count,
                "usage_percentage": (model.usage_count / total_usage * 100) if total_usage > 0 else 0,
                "health_score": model.health_score,
                "avg_latency": model.avg_latency,
                "error_rate": model.error_rate
            })
        
        # Sort by usage
        model_stats.sort(key=lambda x: x["usage_count"], reverse=True)
        
        return {
            "period_days": days,
            "total_usage": total_usage,
            "model_stats": model_stats,
            "generated_at": datetime.utcnow().isoformat()
        }

# Global admin panel instance
model_admin_panel = ModelAdminPanel()
