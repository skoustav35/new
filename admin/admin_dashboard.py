"""
Admin Dashboard - Green Room for Administrative Control
Complete admin control over API keys, models, credits, pricing, subscriptions, features, and users
"""
import os
import json
import uuid
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from pydantic import BaseModel, Field
from enum import Enum
from fastapi import HTTPException, status
import logging

from auth import auth_manager, UserRole, User
from credits import credit_manager, Tier
from core import openrouter_client, native_model, ir_engine, memory_engine
from payments import payment_processor, PaymentProvider
from supreme import multi_agent_system, search_supreme

logger = logging.getLogger(__name__)

class AdminAction(str, Enum):
    USER_MANAGEMENT = "user_management"
    API_KEY_MANAGEMENT = "api_key_management"
    MODEL_MANAGEMENT = "model_management"
    PRICING_MANAGEMENT = "pricing_management"
    CREDIT_MANAGEMENT = "credit_management"
    FEATURE_MANAGEMENT = "feature_management"
    SYSTEM_MONITORING = "system_monitoring"

class SystemFeature(BaseModel):
    id: str
    name: str
    description: str
    is_enabled: bool
    required_tier: Tier
    configuration: Dict[str, Any] = {}
    usage_stats: Dict[str, Any] = {}
    created_at: datetime
    updated_at: datetime

class AdminLog(BaseModel):
    id: str
    admin_id: str
    action: AdminAction
    target_id: Optional[str] = None
    target_type: Optional[str] = None
    details: Dict[str, Any]
    timestamp: datetime
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None

class PricingRule(BaseModel):
    id: str
    name: str
    tier: Tier
    request_type: str
    complexity: str
    base_cost: int
    tier_multiplier: float
    is_active: bool
    created_at: datetime
    updated_at: datetime

class AdminDashboard:
    """Complete administrative control system"""
    
    def __init__(self):
        self.features_db: Dict[str, SystemFeature] = {}
        self.pricing_rules_db: Dict[str, PricingRule] = {}
        self.admin_logs: List[AdminLog] = []
        self.system_settings: Dict[str, Any] = {
            "maintenance_mode": False,
            "new_user_credits": 10,
            "max_concurrent_requests": 100,
            "rate_limit_per_user": 60,
            "auto_refill_enabled": False,
            "debug_mode": False
        }
        
        self._initialize_default_features()
        self._initialize_pricing_rules()

    def _initialize_default_features(self):
        """Initialize default system features"""
        default_features = [
            SystemFeature(
                id="vix_search",
                name="V-I/X Search",
                description="Free multi-layer hybrid search engine",
                is_enabled=True,
                required_tier=Tier.FREE,
                configuration={
                    "max_results": 10,
                    "verification_modes": ["standard", "hyper"],
                    "sources": ["internal", "brave", "serper", "duckduckgo"]
                },
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ),
            SystemFeature(
                id="coding_supreme",
                name="Coding Supreme",
                description="Autonomous multi-agent coding platform",
                is_enabled=True,
                required_tier=Tier.PRO,
                configuration={
                    "max_projects_per_user": 5,
                    "max_file_size_mb": 10,
                    "supported_languages": ["javascript", "python", "java", "typescript"],
                    "deployment_platforms": ["vercel", "netlify", "render"]
                },
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ),
            SystemFeature(
                id="edu_supreme",
                name="EDU Supreme",
                description="AI tutor and educational tools",
                is_enabled=True,
                required_tier=Tier.PRO,
                configuration={
                    "max_sessions_per_day": 20,
                    "quiz_generation_enabled": True,
                    "personalized_learning": True
                },
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ),
            SystemFeature(
                id="trading_supreme",
                name="Trading Supreme",
                description="AI trading assistant and market analysis",
                is_enabled=True,
                required_tier=Tier.PRO,
                configuration={
                    "real_time_data": True,
                    "risk_analysis": True,
                    "portfolio_tracking": True
                },
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ),
            SystemFeature(
                id="creative_supreme",
                name="Creative Supreme",
                description="Image generation and creative tools",
                is_enabled=True,
                required_tier=Tier.PRO,
                configuration={
                    "max_images_per_day": 50,
                    "image_resolution": "1024x1024",
                    "style_transfer": True
                },
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ),
            SystemFeature(
                id="hyper_verification",
                name="Hyper Verification Mode",
                description="Enhanced verification with multi-model consensus",
                is_enabled=True,
                required_tier=Tier.PRO,
                configuration={
                    "max_models_parallel": 5,
                    "consensus_threshold": 0.8,
                    "conflict_resolution": "automatic"
                },
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
        ]
        
        for feature in default_features:
            self.features_db[feature.id] = feature

    def _initialize_pricing_rules(self):
        """Initialize default pricing rules"""
        pricing_rules = [
            # Free tier rules
            PricingRule(
                id="free_normal_search",
                name="Free Normal Search",
                tier=Tier.FREE,
                request_type="search",
                complexity="normal",
                base_cost=1,
                tier_multiplier=1.0,
                is_active=True,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ),
            PricingRule(
                id="free_hyper_search",
                name="Free Hyper Search",
                tier=Tier.FREE,
                request_type="search",
                complexity="hyper",
                base_cost=2,
                tier_multiplier=2.0,
                is_active=True,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ),
            PricingRule(
                id="free_coding",
                name="Free Coding",
                tier=Tier.FREE,
                request_type="coding",
                complexity="normal",
                base_cost=5,
                tier_multiplier=1.0,
                is_active=True,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ),
            
            # Pro tier rules
            PricingRule(
                id="pro_normal_search",
                name="Pro Normal Search",
                tier=Tier.PRO,
                request_type="search",
                complexity="normal",
                base_cost=1,
                tier_multiplier=0.0,
                is_active=True,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ),
            PricingRule(
                id="pro_hyper_search",
                name="Pro Hyper Search",
                tier=Tier.PRO,
                request_type="search",
                complexity="hyper",
                base_cost=2,
                tier_multiplier=0.5,
                is_active=True,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ),
            PricingRule(
                id="pro_coding",
                name="Pro Coding",
                tier=Tier.PRO,
                request_type="coding",
                complexity="normal",
                base_cost=5,
                tier_multiplier=1.0,
                is_active=True,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ),
            
            # Enterprise tier rules
            PricingRule(
                id="enterprise_search",
                name="Enterprise Search",
                tier=Tier.ENTERPRISE,
                request_type="search",
                complexity="normal",
                base_cost=1,
                tier_multiplier=0.0,
                is_active=True,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ),
            PricingRule(
                id="enterprise_coding",
                name="Enterprise Coding",
                tier=Tier.ENTERPRISE,
                request_type="coding",
                complexity="normal",
                base_cost=5,
                tier_multiplier=0.2,
                is_active=True,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
        ]
        
        for rule in pricing_rules:
            self.pricing_rules_db[rule.id] = rule

    def verify_admin_access(self, user_id: str) -> User:
        """Verify user has admin access"""
        user = auth_manager.get_user_by_id(user_id)
        if not user or user.role != UserRole.ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Admin access required"
            )
        return user

    def log_admin_action(self, admin_id: str, action: AdminAction, target_id: str = None, target_type: str = None, details: Dict[str, Any] = None, ip_address: str = None, user_agent: str = None):
        """Log administrative action"""
        log_entry = AdminLog(
            id=str(uuid.uuid4()),
            admin_id=admin_id,
            action=action,
            target_id=target_id,
            target_type=target_type,
            details=details or {},
            timestamp=datetime.utcnow(),
            ip_address=ip_address,
            user_agent=user_agent
        )
        
        self.admin_logs.append(log_entry)
        
        # Keep only last 1000 logs
        if len(self.admin_logs) > 1000:
            self.admin_logs = self.admin_logs[-1000:]

    # User Management
    def get_all_users(self, admin_id: str, limit: int = 100, offset: int = 0) -> List[User]:
        """Get all users with pagination"""
        self.verify_admin_access(admin_id)
        
        users = auth_manager.get_all_users()
        
        # Sort by creation date
        users.sort(key=lambda u: u.created_at, reverse=True)
        
        # Apply pagination
        paginated_users = users[offset:offset + limit]
        
        self.log_admin_action(
            admin_id=admin_id,
            action=AdminAction.USER_MANAGEMENT,
            details={"action": "list_users", "limit": limit, "offset": offset}
        )
        
        return paginated_users

    def update_user(self, admin_id: str, user_id: str, updates: Dict[str, Any]) -> Optional[User]:
        """Update user information"""
        self.verify_admin_access(admin_id)
        
        user = auth_manager.update_user(user_id, updates)
        
        if user:
            self.log_admin_action(
                admin_id=admin_id,
                action=AdminAction.USER_MANAGEMENT,
                target_id=user_id,
                target_type="user",
                details={"action": "update_user", "updates": updates}
            )
        
        return user

    def grant_credits_to_user(self, admin_id: str, user_id: str, amount: int, reason: str) -> bool:
        """Grant credits to a user"""
        self.verify_admin_access(admin_id)
        
        try:
            transaction = credit_manager.credit_user(
                user_id=user_id,
                amount=amount,
                description=f"Admin grant: {reason}",
                metadata={"admin_id": admin_id, "grant_reason": reason}
            )
            
            self.log_admin_action(
                admin_id=admin_id,
                action=AdminAction.CREDIT_MANAGEMENT,
                target_id=user_id,
                target_type="user",
                details={
                    "action": "grant_credits",
                    "amount": amount,
                    "reason": reason,
                    "transaction_id": transaction.id
                }
            )
            
            return True
            
        except Exception as e:
            logger.error(f"Error granting credits: {e}")
            return False

    # API Key Management
    def get_all_api_keys(self, admin_id: str, provider: str = None) -> List[Dict[str, Any]]:
        """Get all API keys (admin can view all)"""
        self.verify_admin_access(admin_id)
        
        api_keys = auth_manager.list_api_keys(provider)
        
        self.log_admin_action(
            admin_id=admin_id,
            action=AdminAction.API_KEY_MANAGEMENT,
            details={"action": "list_api_keys", "provider": provider}
        )
        
        return api_keys

    def add_api_key(self, admin_id: str, provider: str, api_key: str) -> str:
        """Add new API key (admin only)"""
        self.verify_admin_access(admin_id)
        
        key_id = auth_manager.store_api_key(provider, api_key, admin_id)
        
        self.log_admin_action(
            admin_id=admin_id,
            action=AdminAction.API_KEY_MANAGEMENT,
            target_id=key_id,
            target_type="api_key",
            details={
                "action": "add_api_key",
                "provider": provider,
                "key_id": key_id
            }
        )
        
        return key_id

    def delete_api_key(self, admin_id: str, key_id: str) -> bool:
        """Delete API key"""
        self.verify_admin_access(admin_id)
        
        success = auth_manager.delete_api_key(key_id)
        
        if success:
            self.log_admin_action(
                admin_id=admin_id,
                action=AdminAction.API_KEY_MANAGEMENT,
                target_id=key_id,
                target_type="api_key",
                details={"action": "delete_api_key"}
            )
        
        return success

    # Model Management
    def get_model_registry_stats(self, admin_id: str) -> Dict[str, Any]:
        """Get model registry statistics"""
        self.verify_admin_access(admin_id)
        
        stats = model_registry.get_model_stats()
        
        self.log_admin_action(
            admin_id=admin_id,
            action=AdminAction.MODEL_MANAGEMENT,
            details={"action": "get_model_stats"}
        )
        
        return stats

    def update_model_config(self, admin_id: str, model_id: str, config_updates: Dict[str, Any]) -> bool:
        """Update model configuration"""
        self.verify_admin_access(admin_id)
        
        if model_id in model_registry.models:
            model = model_registry.models[model_id]
            
            # Update configuration
            for key, value in config_updates.items():
                if hasattr(model.config, key):
                    setattr(model.config, key, value)
            
            self.log_admin_action(
                admin_id=admin_id,
                action=AdminAction.MODEL_MANAGEMENT,
                target_id=model_id,
                target_type="model",
                details={
                    "action": "update_model_config",
                    "updates": config_updates
                }
            )
            
            return True
        
        return False

    def toggle_model_active(self, admin_id: str, model_id: str) -> bool:
        """Toggle model active status"""
        self.verify_admin_access(admin_id)
        
        if model_id in model_registry.models:
            model = model_registry.models[model_id]
            model.config.is_active = not model.config.is_active
            
            self.log_admin_action(
                admin_id=admin_id,
                action=AdminAction.MODEL_MANAGEMENT,
                target_id=model_id,
                target_type="model",
                details={
                    "action": "toggle_model_active",
                    "is_active": model.config.is_active
                }
            )
            
            return True
        
        return False

    # Pricing Management
    def get_pricing_rules(self, admin_id: str) -> List[PricingRule]:
        """Get all pricing rules"""
        self.verify_admin_access(admin_id)
        
        self.log_admin_action(
            admin_id=admin_id,
            action=AdminAction.PRICING_MANAGEMENT,
            details={"action": "list_pricing_rules"}
        )
        
        return list(self.pricing_rules_db.values())

    def update_pricing_rule(self, admin_id: str, rule_id: str, updates: Dict[str, Any]) -> bool:
        """Update pricing rule"""
        self.verify_admin_access(admin_id)
        
        if rule_id in self.pricing_rules_db:
            rule = self.pricing_rules_db[rule_id]
            
            for key, value in updates.items():
                if hasattr(rule, key):
                    setattr(rule, key, value)
            
            rule.updated_at = datetime.utcnow()
            
            self.log_admin_action(
                admin_id=admin_id,
                action=AdminAction.PRICING_MANAGEMENT,
                target_id=rule_id,
                target_type="pricing_rule",
                details={
                    "action": "update_pricing_rule",
                    "updates": updates
                }
            )
            
            return True
        
        return False

    def add_pricing_rule(self, admin_id: str, rule_data: Dict[str, Any]) -> str:
        """Add new pricing rule"""
        self.verify_admin_access(admin_id)
        
        rule = PricingRule(
            id=str(uuid.uuid4()),
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
            **rule_data
        )
        
        self.pricing_rules_db[rule.id] = rule
        
        self.log_admin_action(
            admin_id=admin_id,
            action=AdminAction.PRICING_MANAGEMENT,
            target_id=rule.id,
            target_type="pricing_rule",
            details={
                "action": "add_pricing_rule",
                "rule_data": rule_data
            }
        )
        
        return rule.id

    # Feature Management
    def get_system_features(self, admin_id: str) -> List[SystemFeature]:
        """Get all system features"""
        self.verify_admin_access(admin_id)
        
        self.log_admin_action(
            admin_id=admin_id,
            action=AdminAction.FEATURE_MANAGEMENT,
            details={"action": "list_features"}
        )
        
        return list(self.features_db.values())

    def toggle_feature(self, admin_id: str, feature_id: str) -> bool:
        """Toggle feature enabled status"""
        self.verify_admin_access(admin_id)
        
        if feature_id in self.features_db:
            feature = self.features_db[feature_id]
            feature.is_enabled = not feature.is_enabled
            feature.updated_at = datetime.utcnow()
            
            self.log_admin_action(
                admin_id=admin_id,
                action=AdminAction.FEATURE_MANAGEMENT,
                target_id=feature_id,
                target_type="feature",
                details={
                    "action": "toggle_feature",
                    "is_enabled": feature.is_enabled
                }
            )
            
            return True
        
        return False

    def update_feature_config(self, admin_id: str, feature_id: str, config_updates: Dict[str, Any]) -> bool:
        """Update feature configuration"""
        self.verify_admin_access(admin_id)
        
        if feature_id in self.features_db:
            feature = self.features_db[feature_id]
            feature.configuration.update(config_updates)
            feature.updated_at = datetime.utcnow()
            
            self.log_admin_action(
                admin_id=admin_id,
                action=AdminAction.FEATURE_MANAGEMENT,
                target_id=feature_id,
                target_type="feature",
                details={
                    "action": "update_feature_config",
                    "updates": config_updates
                }
            )
            
            return True
        
        return False

    # System Monitoring
    def get_system_stats(self, admin_id: str) -> Dict[str, Any]:
        """Get comprehensive system statistics"""
        self.verify_admin_access(admin_id)
        
        # User stats
        user_stats = auth_manager.get_user_stats()
        
        # Credit stats
        credit_stats = credit_manager.get_system_stats()
        
        # Payment stats
        payment_stats = payment_processor.get_payment_stats()
        
        # Model stats
        model_stats = model_registry.get_model_stats()
        
        # Supreme modules stats
        coding_stats = {
            "active_projects": len(multi_agent_system.active_projects),
            "total_projects": len(multi_agent_system.active_projects)
        }
        
        search_stats = {
            "search_history_size": len(search_supreme.search_history),
            "cache_size": len(search_supreme.external_engine.flash_ir.cache)
        }
        
        # System settings
        system_info = {
            "maintenance_mode": self.system_settings["maintenance_mode"],
            "total_features": len(self.features_db),
            "active_features": len([f for f in self.features_db.values() if f.is_enabled]),
            "pricing_rules": len(self.pricing_rules_db),
            "admin_logs": len(self.admin_logs)
        }
        
        comprehensive_stats = {
            "users": user_stats,
            "credits": credit_stats,
            "payments": payment_stats,
            "models": model_stats,
            "coding_supreme": coding_stats,
            "search_supreme": search_stats,
            "system": system_info,
            "settings": self.system_settings
        }
        
        self.log_admin_action(
            admin_id=admin_id,
            action=AdminAction.SYSTEM_MONITORING,
            details={"action": "get_system_stats"}
        )
        
        return comprehensive_stats

    def get_admin_logs(self, admin_id: str, limit: int = 100, action_filter: AdminAction = None) -> List[AdminLog]:
        """Get admin action logs"""
        self.verify_admin_access(admin_id)
        
        logs = self.admin_logs
        
        if action_filter:
            logs = [log for log in logs if log.action == action_filter]
        
        # Sort by timestamp (newest first)
        logs.sort(key=lambda log: log.timestamp, reverse=True)
        
        # Apply pagination
        return logs[:limit]

    def update_system_settings(self, admin_id: str, settings_updates: Dict[str, Any]) -> bool:
        """Update system settings"""
        self.verify_admin_access(admin_id)
        
        # Validate settings
        valid_settings = [
            "maintenance_mode",
            "new_user_credits", 
            "max_concurrent_requests",
            "rate_limit_per_user",
            "auto_refill_enabled",
            "debug_mode"
        ]
        
        for key, value in settings_updates.items():
            if key in valid_settings:
                self.system_settings[key] = value
        
        self.log_admin_action(
            admin_id=admin_id,
            action=AdminAction.SYSTEM_MONITORING,
            details={
                "action": "update_system_settings",
                "updates": settings_updates
            }
        )
        
        return True

    def get_user_detailed_info(self, admin_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        """Get detailed information about a specific user"""
        self.verify_admin_access(admin_id)
        
        user = auth_manager.get_user_by_id(user_id)
        if not user:
            return None
        
        # Get user's credit stats
        credit_stats = credit_manager.get_transaction_stats(user_id)
        
        # Get user's payment history
        payments = payment_processor.get_user_payments(user_id, limit=10)
        
        # Get user's subscriptions
        subscriptions = payment_processor.get_user_subscriptions(user_id)
        
        # Get user's projects (if any)
        projects = multi_agent_system.get_user_projects(user_id)
        
        # Get user's search history
        search_history = search_supreme.get_search_history(user_id, limit=20)
        
        detailed_info = {
            "user": user.dict(),
            "credit_stats": credit_stats,
            "recent_payments": [p.dict() for p in payments],
            "subscriptions": [s.dict() for s in subscriptions],
            "projects": [p.dict() for p in projects],
            "search_stats": search_supreme.get_search_stats(user_id),
            "search_history_count": len(search_history)
        }
        
        self.log_admin_action(
            admin_id=admin_id,
            action=AdminAction.USER_MANAGEMENT,
            target_id=user_id,
            target_type="user",
            details={"action": "get_user_detailed_info"}
        )
        
        return detailed_info

# Global admin dashboard instance
admin_dashboard = AdminDashboard()
