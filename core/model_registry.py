"""
Model Registry - Centralized model and provider abstraction
Manages internal engines and external models with hot-swapping capabilities
"""
from enum import Enum
from typing import Dict, List, Optional, Any, Union
from pydantic import BaseModel, Field
from abc import ABC, abstractmethod
import asyncio
import json
from datetime import datetime

class ModelProvider(str, Enum):
    INTERNAL = "internal"
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GOOGLE = "google"
    GROK = "grok"
    BLACKBOX = "blackbox"
    QWEN = "qwen"
    CLAUDE = "claude"

class TaskType(str, Enum):
    SEARCH = "search"
    CODING = "coding"
    VERIFICATION = "verification"
    REASONING = "reasoning"
    PLANNING = "planning"
    TESTING = "testing"
    DEPLOYMENT = "deployment"
    EDUCATION = "education"
    TRADING = "trading"
    CREATIVE = "creative"

class ModelTier(str, Enum):
    FREE = "free"
    PRO = "pro"
    ENTERPRISE = "enterprise"

class ModelCapability(BaseModel):
    task_type: TaskType
    strength: float = Field(ge=0.0, le=1.0)
    speed: float = Field(ge=0.0, le=1.0)  # 1 = fastest, 0 = slowest
    cost_efficiency: float = Field(ge=0.0, le=1.0)  # 1 = most cost efficient
    reliability: float = Field(ge=0.0, le=1.0)

class ModelConfig(BaseModel):
    name: str
    provider: ModelProvider
    tier: ModelTier
    capabilities: List[ModelCapability]
    max_tokens: int
    context_window: int
    cost_per_1k_tokens: float
    api_endpoint: Optional[str] = None
    requires_auth: bool = True
    is_active: bool = True
    priority: int = 0  # Higher = preferred
    metadata: Dict[str, Any] = {}

class BaseModelInterface(ABC):
    """Abstract base class for all model interfaces"""
    
    def __init__(self, config: ModelConfig):
        self.config = config
        self.last_used = None
        self.usage_count = 0
        self.error_count = 0
        
    @abstractmethod
    async def generate(self, prompt: str, task_type: TaskType, **kwargs) -> Dict[str, Any]:
        """Generate response based on prompt and task type"""
        pass
    
    @abstractmethod
    async def verify_capability(self, task_type: TaskType) -> bool:
        """Verify if model can handle the task type"""
        pass
    
    def get_capability_score(self, task_type: TaskType) -> float:
        """Get capability score for task type"""
        for cap in self.config.capabilities:
            if cap.task_type == task_type:
                return cap.strength
        return 0.0

class InternalEngine(BaseModelInterface):
    """Internal reasoning engine - first-class citizen"""
    
    async def generate(self, prompt: str, task_type: TaskType, **kwargs) -> Dict[str, Any]:
        """Internal reasoning with primary output generation"""
        start_time = datetime.now()
        
        # Simulate internal reasoning process
        await asyncio.sleep(0.1)  # Simulate processing time
        
        response = {
            "content": f"Internal engine response for {task_type.value}: {prompt[:100]}...",
            "confidence": 0.95,
            "reasoning": "Internal logical analysis completed",
            "processing_time": (datetime.now() - start_time).total_seconds(),
            "source": "internal_engine",
            "model_name": self.config.name
        }
        
        self.last_used = datetime.now()
        self.usage_count += 1
        
        return response
    
    async def verify_capability(self, task_type: TaskType) -> bool:
        """Internal engine can handle all task types"""
        return True

class BlackboxModel(BaseModelInterface):
    """Blackbox AI - primary coding brain"""
    
    async def generate(self, prompt: str, task_type: TaskType, **kwargs) -> Dict[str, Any]:
        """Blackbox AI generation with coding specialization"""
        start_time = datetime.now()
        
        # Simulate API call to Blackbox
        await asyncio.sleep(0.3)  # Simulate network latency
        
        if task_type == TaskType.CODING:
            content = f"Blackbox coding solution: {prompt[:100]}..."
            confidence = 0.92
        else:
            content = f"Blackbox general response: {prompt[:100]}..."
            confidence = 0.85
        
        response = {
            "content": content,
            "confidence": confidence,
            "processing_time": (datetime.now() - start_time).total_seconds(),
            "source": "blackbox_ai",
            "model_name": self.config.name
        }
        
        self.last_used = datetime.now()
        self.usage_count += 1
        
        return response
    
    async def verify_capability(self, task_type: TaskType) -> bool:
        """Blackbox excels at coding, good at others"""
        return task_type in [TaskType.CODING, TaskType.VERIFICATION, TaskType.REASONING]

class GrokModel(BaseModelInterface):
    """Grok AI model integration"""
    
    async def generate(self, prompt: str, task_type: TaskType, **kwargs) -> Dict[str, Any]:
        """Grok AI generation with real-time knowledge"""
        start_time = datetime.now()
        
        await asyncio.sleep(0.4)  # Simulate API latency
        
        response = {
            "content": f"Grok real-time analysis: {prompt[:100]}...",
            "confidence": 0.88,
            "processing_time": (datetime.now() - start_time).total_seconds(),
            "source": "grok_ai",
            "model_name": self.config.name,
            "real_time_data": True
        }
        
        self.last_used = datetime.now()
        self.usage_count += 1
        
        return response
    
    async def verify_capability(self, task_type: TaskType) -> bool:
        """Grok excels at real-time tasks"""
        return task_type in [TaskType.SEARCH, TaskType.TRADING, TaskType.REASONING]

class ClaudeModel(BaseModelInterface):
    """Claude AI model integration"""
    
    async def generate(self, prompt: str, task_type: TaskType, **kwargs) -> Dict[str, Any]:
        """Claude AI generation with safety focus"""
        start_time = datetime.now()
        
        await asyncio.sleep(0.35)  # Simulate API latency
        
        response = {
            "content": f"Claude safe response: {prompt[:100]}...",
            "confidence": 0.91,
            "processing_time": (datetime.now() - start_time).total_seconds(),
            "source": "claude_ai",
            "model_name": self.config.name,
            "safety_score": 0.98
        }
        
        self.last_used = datetime.now()
        self.usage_count += 1
        
        return response
    
    async def verify_capability(self, task_type: TaskType) -> bool:
        """Claude excels at reasoning and education"""
        return task_type in [TaskType.REASONING, TaskType.EDUCATION, TaskType.VERIFICATION]

class ModelRegistry:
    """Centralized model registry with hot-swapping and routing"""
    
    def __init__(self):
        self.models: Dict[str, BaseModelInterface] = {}
        self.task_routing: Dict[TaskType, List[str]] = {}
        self.api_keys: Dict[ModelProvider, str] = {}
        self._initialize_default_models()
        self._setup_task_routing()
    
    def _initialize_default_models(self):
        """Initialize default model configurations"""
        
        # Internal Engine - Always active, highest priority
        internal_config = ModelConfig(
            name="MGX_Internal_Engine",
            provider=ModelProvider.INTERNAL,
            tier=ModelTier.FREE,
            capabilities=[
                ModelCapability(task_type=tt, strength=0.95, speed=0.9, cost_efficiency=1.0, reliability=0.98)
                for tt in TaskType
            ],
            max_tokens=4096,
            context_window=8192,
            cost_per_1k_tokens=0.0,
            priority=100,
            metadata={"internal": True, "primary": True}
        )
        self.models["internal"] = InternalEngine(internal_config)
        
        # Blackbox AI - Primary coding brain
        blackbox_config = ModelConfig(
            name="Blackbox_Coding_Pro",
            provider=ModelProvider.BLACKBOX,
            tier=ModelTier.PRO,
            capabilities=[
                ModelCapability(task_type=TaskType.CODING, strength=0.95, speed=0.8, cost_efficiency=0.9, reliability=0.92),
                ModelCapability(task_type=TaskType.VERIFICATION, strength=0.88, speed=0.7, cost_efficiency=0.8, reliability=0.90),
                ModelCapability(task_type=TaskType.REASONING, strength=0.82, speed=0.7, cost_efficiency=0.7, reliability=0.85),
            ],
            max_tokens=8192,
            context_window=16384,
            cost_per_1k_tokens=0.002,
            api_endpoint="https://api.blackbox.ai/v1/completions",
            priority=90,
            metadata={"specialization": "coding"}
        )
        self.models["blackbox"] = BlackboxModel(blackbox_config)
        
        # Grok AI
        grok_config = ModelConfig(
            name="Grok_Realtime",
            provider=ModelProvider.GROK,
            tier=ModelTier.PRO,
            capabilities=[
                ModelCapability(task_type=TaskType.SEARCH, strength=0.92, speed=0.8, cost_efficiency=0.7, reliability=0.88),
                ModelCapability(task_type=TaskType.TRADING, strength=0.90, speed=0.7, cost_efficiency=0.6, reliability=0.85),
                ModelCapability(task_type=TaskType.REASONING, strength=0.86, speed=0.8, cost_efficiency=0.7, reliability=0.87),
            ],
            max_tokens=4096,
            context_window=8192,
            cost_per_1k_tokens=0.003,
            api_endpoint="https://api.x.ai/v1/chat/completions",
            priority=80,
            metadata={"real_time": True}
        )
        self.models["grok"] = GrokModel(grok_config)
        
        # Claude AI
        claude_config = ModelConfig(
            name="Claude_3_Opus",
            provider=ModelProvider.CLAUDE,
            tier=ModelTier.PRO,
            capabilities=[
                ModelCapability(task_type=TaskType.REASONING, strength=0.94, speed=0.7, cost_efficiency=0.6, reliability=0.95),
                ModelCapability(task_type=TaskType.EDUCATION, strength=0.93, speed=0.8, cost_efficiency=0.6, reliability=0.94),
                ModelCapability(task_type=TaskType.VERIFICATION, strength=0.89, speed=0.7, cost_efficiency=0.5, reliability=0.92),
            ],
            max_tokens=4096,
            context_window=200000,
            cost_per_1k_tokens=0.015,
            api_endpoint="https://api.anthropic.com/v1/messages",
            priority=85,
            metadata={"safety_focused": True}
        )
        self.models["claude"] = ClaudeModel(claude_config)
    
    def _setup_task_routing(self):
        """Setup task-based model routing"""
        self.task_routing = {
            TaskType.SEARCH: ["internal", "grok", "claude"],
            TaskType.CODING: ["internal", "blackbox", "claude"],
            TaskType.VERIFICATION: ["internal", "claude", "blackbox"],
            TaskType.REASONING: ["internal", "claude", "grok"],
            TaskType.PLANNING: ["internal", "claude", "grok"],
            TaskType.TESTING: ["internal", "blackbox", "claude"],
            TaskType.DEPLOYMENT: ["internal", "blackbox", "claude"],
            TaskType.EDUCATION: ["internal", "claude", "grok"],
            TaskType.TRADING: ["internal", "grok", "claude"],
            TaskType.CREATIVE: ["internal", "claude", "grok"]
        }
    
    def register_model(self, model_id: str, model: BaseModelInterface):
        """Register a new model"""
        self.models[model_id] = model
    
    def unregister_model(self, model_id: str):
        """Unregister a model"""
        if model_id in self.models:
            del self.models[model_id]
    
    def get_models_for_task(self, task_type: TaskType, tier: ModelTier = ModelTier.FREE) -> List[BaseModelInterface]:
        """Get available models for a specific task type"""
        model_ids = self.task_routing.get(task_type, ["internal"])
        available_models = []
        
        for model_id in model_ids:
            if model_id in self.models:
                model = self.models[model_id]
                if model.config.is_active and model.config.tier.value <= tier.value:
                    available_models.append(model)
        
        # Sort by priority and capability score
        available_models.sort(
            key=lambda m: (m.config.priority, m.get_capability_score(task_type)),
            reverse=True
        )
        
        return available_models
    
    def get_best_model(self, task_type: TaskType, tier: ModelTier = ModelTier.FREE) -> Optional[BaseModelInterface]:
        """Get the best model for a task type"""
        models = self.get_models_for_task(task_type, tier)
        return models[0] if models else None
    
    async def generate_with_model(self, model_id: str, prompt: str, task_type: TaskType, **kwargs) -> Dict[str, Any]:
        """Generate response with specific model"""
        if model_id not in self.models:
            raise ValueError(f"Model {model_id} not found")
        
        model = self.models[model_id]
        
        if not await model.verify_capability(task_type):
            raise ValueError(f"Model {model_id} cannot handle task type {task_type}")
        
        return await model.generate(prompt, task_type, **kwargs)
    
    async def parallel_generate(self, prompt: str, task_type: TaskType, tier: ModelTier = ModelTier.FREE, max_models: int = 3) -> List[Dict[str, Any]]:
        """Generate responses with multiple models in parallel"""
        models = self.get_models_for_task(task_type, tier)[:max_models]
        
        if not models:
            raise ValueError(f"No available models for task type {task_type}")
        
        tasks = []
        for model in models:
            task = model.generate(prompt, task_type, **kwargs)
            tasks.append(task)
        
        responses = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Filter out exceptions
        valid_responses = []
        for i, response in enumerate(responses):
            if isinstance(response, Exception):
                models[i].error_count += 1
                continue
            valid_responses.append(response)
        
        return valid_responses
    
    def set_api_key(self, provider: ModelProvider, api_key: str):
        """Set API key for provider"""
        self.api_keys[provider] = api_key
    
    def get_api_key(self, provider: ModelProvider) -> Optional[str]:
        """Get API key for provider"""
        return self.api_keys.get(provider)
    
    def get_model_stats(self) -> Dict[str, Any]:
        """Get model usage statistics"""
        stats = {}
        for model_id, model in self.models.items():
            stats[model_id] = {
                "name": model.config.name,
                "provider": model.config.provider.value,
                "usage_count": model.usage_count,
                "error_count": model.error_count,
                "last_used": model.last_used.isoformat() if model.last_used else None,
                "is_active": model.config.is_active,
                "capabilities": [
                    {
                        "task_type": cap.task_type.value,
                        "strength": cap.strength
                    }
                    for cap in model.config.capabilities
                ]
            }
        return stats
    
    def hot_swap_model(self, old_model_id: str, new_model: BaseModelInterface):
        """Hot-swap a model"""
        if old_model_id in self.models:
            # Preserve usage stats
            old_model = self.models[old_model_id]
            new_model.usage_count = old_model.usage_count
            new_model.error_count = old_model.error_count
            new_model.last_used = old_model.last_used
            
            self.models[old_model_id] = new_model
            return True
        return False

# Global model registry instance
model_registry = ModelRegistry()
