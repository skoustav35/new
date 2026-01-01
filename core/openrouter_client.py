"""
OpenRouter Client - Centralized Model Gateway
All external models accessed exclusively through OpenRouter API
"""
import os
import httpx
import asyncio
from typing import Dict, List, Optional, Any, Union
from datetime import datetime
from pydantic import BaseModel, Field
from enum import Enum
import logging
import json
import hashlib

logger = logging.getLogger(__name__)

class OpenRouterModel(str, Enum):
    # Flash IR Models (ONLY GLM-4.7 allowed for Flash IR)
    GLM47_FLASH = "glm/glm-4.7-flash"
    GLM47 = "glm/glm-4.7"
    
    # Deep IR Models
    QWEN_REASONING = "qwen/qwen-3-8b-reasoning"
    SEED_FLASH = "bytedance/seed-1.6-flash"
    
    # Hyper Auto Models
    DEEPSEEK_R1 = "deepseek/deepseek-r1"
    QWEN_REASONING_AUTO = "qwen/qwen-3-8b-reasoning"
    CLAUDE_SONNET = "anthropic/claude-3-sonnet"
    
    # Hyper Pro Models
    GPT_5 = "openai/gpt-5"
    GPT_5_2_PRO = "openai/gpt-5.2-pro"
    CLAUDE_OPUS = "anthropic/claude-3-opus"
    
    # Additional models for other modes
    MINIMAX_M1 = "minimax/minimax-m1-80b"
    GPT_OSS = "openai/gpt-4o-mini"
    GEMINI_PRO = "google/gemini-3.0-pro"
    
    # Free Mode Models (All available)
    ALL_MODELS = "all"

class ModelConfig(BaseModel):
    model_id: str
    name: str
    provider: str
    context_length: int
    pricing: Dict[str, float]  # per 1M tokens
    capabilities: List[str]
    reliability_score: float = 0.8

class OpenRouterMessage(BaseModel):
    role: str
    content: Union[str, List[Dict[str, Any]]]

class OpenRouterRequest(BaseModel):
    model: str
    messages: List[OpenRouterMessage]
    max_tokens: Optional[int] = 2048
    temperature: float = 0.7
    top_p: float = 0.9
    stream: bool = False
    response_format: Optional[Dict[str, Any]] = None

class OpenRouterResponse(BaseModel):
    id: str
    object: str
    created: int
    model: str
    choices: List[Dict[str, Any]]
    usage: Dict[str, int]
    system_fingerprint: Optional[str] = None

class OpenRouterClient:
    """Centralized OpenRouter API client with model governance"""
    
    def __init__(self):
        self.api_key = os.getenv("OPENROUTER_API_KEY", "")
        self.base_url = "https://openrouter.ai/api/v1"
        self.app_name = "SarkarGPT"
        self.app_url = "https://sarkargpt.com"
        
        # Model configurations
        self.model_configs = {
            # Flash IR Models (GLM-4.7 only)
            OpenRouterModel.GLM47_FLASH: ModelConfig(
                model_id="glm/glm-4.7-flash",
                name="GLM-4.7 Flash",
                provider="GLM",
                context_length=32768,
                pricing={"prompt": 0.05, "completion": 0.15},
                capabilities=["text", "fast"],
                reliability_score=0.85
            ),
            OpenRouterModel.GLM47: ModelConfig(
                model_id="glm/glm-4.7",
                name="GLM-4.7",
                provider="GLM",
                context_length=65536,
                pricing={"prompt": 0.15, "completion": 0.45},
                capabilities=["text", "reasoning"],
                reliability_score=0.88
            ),
            
            # Deep IR Models
            OpenRouterModel.QWEN_REASONING: ModelConfig(
                model_id="qwen/qwen-3-8b-reasoning",
                name="Qwen 3 8B Reasoning",
                provider="Qwen",
                context_length=65536,
                pricing={"prompt": 0.30, "completion": 0.90},
                capabilities=["text", "reasoning"],
                reliability_score=0.87
            ),
            OpenRouterModel.SEED_FLASH: ModelConfig(
                model_id="bytedance/seed-1.6-flash",
                name="Seed 1.6 Flash",
                provider="ByteDance",
                context_length=32768,
                pricing={"prompt": 0.10, "completion": 0.30},
                capabilities=["text", "fast", "analysis"],
                reliability_score=0.85
            ),
            
            # Hyper Auto Models
            OpenRouterModel.DEEPSEEK_R1: ModelConfig(
                model_id="deepseek/deepseek-r1",
                name="DeepSeek R1",
                provider="DeepSeek",
                context_length=65536,
                pricing={"prompt": 0.55, "completion": 2.19},
                capabilities=["text", "reasoning", "analysis"],
                reliability_score=0.92
            ),
            OpenRouterModel.QWEN_REASONING_AUTO: ModelConfig(
                model_id="qwen/qwen-3-8b-reasoning",
                name="Qwen 3 8B Reasoning",
                provider="Qwen",
                context_length=65536,
                pricing={"prompt": 0.30, "completion": 0.90},
                capabilities=["text", "reasoning"],
                reliability_score=0.87
            ),
            OpenRouterModel.CLAUDE_SONNET: ModelConfig(
                model_id="anthropic/claude-3-sonnet",
                name="Claude 3 Sonnet",
                provider="Anthropic",
                context_length=200000,
                pricing={"prompt": 3.00, "completion": 15.00},
                capabilities=["text", "reasoning", "analysis"],
                reliability_score=0.95
            ),
            
            # Hyper Pro Models
            OpenRouterModel.GPT_5: ModelConfig(
                model_id="openai/gpt-5",
                name="GPT-5",
                provider="OpenAI",
                context_length=2000000,
                pricing={"prompt": 5.00, "completion": 10.00},
                capabilities=["text", "reasoning", "multimodal", "analysis"],
                reliability_score=0.96
            ),
            OpenRouterModel.GPT_5_2_PRO: ModelConfig(
                model_id="openai/gpt-5.2-pro",
                name="GPT-5.2 Pro",
                provider="OpenAI",
                context_length=2000000,
                pricing={"prompt": 7.50, "completion": 15.00},
                capabilities=["text", "reasoning", "multimodal", "analysis"],
                reliability_score=0.97
            ),
            OpenRouterModel.CLAUDE_OPUS: ModelConfig(
                model_id="anthropic/claude-3-opus",
                name="Claude 3 Opus",
                provider="Anthropic",
                context_length=200000,
                pricing={"prompt": 15.00, "completion": 75.00},
                capabilities=["text", "reasoning", "analysis"],
                reliability_score=0.98
            ),
            
            # Additional models
            OpenRouterModel.MINIMAX_M1: ModelConfig(
                model_id="minimax/minimax-m1-80b",
                name="MiniMax M1 80B",
                provider="MiniMax",
                context_length=80000,
                pricing={"prompt": 0.50, "completion": 1.50},
                capabilities=["text", "analysis", "long_context"],
                reliability_score=0.86
            ),
            OpenRouterModel.GPT_OSS: ModelConfig(
                model_id="openai/gpt-4o-mini",
                name="GPT-4o Mini",
                provider="OpenAI",
                context_length=128000,
                pricing={"prompt": 0.15, "completion": 0.60},
                capabilities=["text", "reasoning", "multimodal"],
                reliability_score=0.95
            ),
            OpenRouterModel.GEMINI_PRO: ModelConfig(
                model_id="google/gemini-3.0-pro",
                name="Gemini 3.0 Pro",
                provider="Google",
                context_length=2000000,
                pricing={"prompt": 1.25, "completion": 3.75},
                capabilities=["text", "reasoning", "multimodal", "analysis"],
                reliability_score=0.94
            )
        }
        
        # Mode to model mappings
        self.mode_models = {
            "flash": [OpenRouterModel.GLM47_FLASH],  # ONLY GLM-4.7-Flash for Flash IR
            "deep": [OpenRouterModel.QWEN_REASONING, OpenRouterModel.SEED_FLASH],  # Qwen Reasoning + Seed Flash
            "hyper_auto": [OpenRouterModel.DEEPSEEK_R1, OpenRouterModel.QWEN_REASONING_AUTO, OpenRouterModel.CLAUDE_SONNET],  # DeepSeek + Qwen + Claude Sonnet
            "hyper_pro": [OpenRouterModel.GPT_5, OpenRouterModel.GPT_5_2_PRO, OpenRouterModel.CLAUDE_OPUS],  # GPT-5 + GPT-5.2 Pro + Claude Opus
            "free": list(OpenRouterModel)
        }
        
        # Request tracking
        self.request_cache = {}
        self.usage_stats = {
            "total_requests": 0,
            "model_usage": {},
            "error_count": 0,
            "cache_hits": 0
        }

    async def get_available_models(self) -> List[ModelConfig]:
        """Get list of available models from OpenRouter"""
        if not self.api_key:
            return list(self.model_configs.values())
        
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(
                    f"{self.base_url}/models",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "HTTP-Referer": self.app_url,
                        "X-Title": self.app_name
                    }
                )
                
                if response.status_code == 200:
                    data = response.json()
                    # Update model configs with real data
                    return [ModelConfig(**model) for model in data.get("data", [])]
                else:
                    logger.warning(f"Failed to fetch models: {response.status_code}")
                    return list(self.model_configs.values())
                    
        except Exception as e:
            logger.error(f"Error fetching models: {e}")
            return list(self.model_configs.values())

    async def chat_completion(
        self,
        model: str,
        messages: List[Dict[str, Any]],
        max_tokens: Optional[int] = None,
        temperature: float = 0.7,
        stream: bool = False,
        **kwargs
    ) -> Union[OpenRouterResponse, Any]:
        """Execute chat completion via OpenRouter"""
        if not self.api_key:
            raise ValueError("OpenRouter API key not configured")
        
        # Check cache
        cache_key = self._generate_cache_key(model, messages, max_tokens, temperature)
        if cache_key in self.request_cache:
            self.usage_stats["cache_hits"] += 1
            return self.request_cache[cache_key]
        
        request = OpenRouterRequest(
            model=model,
            messages=[OpenRouterMessage(**msg) for msg in messages],
            max_tokens=max_tokens,
            temperature=temperature,
            stream=stream,
            **kwargs
        )
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "HTTP-Referer": self.app_url,
            "X-Title": self.app_name,
            "Content-Type": "application/json"
        }
        
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=request.dict(exclude_none=True)
                )
                
                self.usage_stats["total_requests"] += 1
                
                if response.status_code == 200:
                    data = response.json()
                    result = OpenRouterResponse(**data)
                    
                    # Update usage stats
                    model_name = data.get("model", model)
                    self.usage_stats["model_usage"][model_name] = self.usage_stats["model_usage"].get(model_name, 0) + 1
                    
                    # Cache result
                    self.request_cache[cache_key] = result
                    
                    return result
                else:
                    self.usage_stats["error_count"] += 1
                    error_data = response.json()
                    raise Exception(f"OpenRouter API error: {error_data}")
                    
        except httpx.TimeoutException:
            self.usage_stats["error_count"] += 1
            raise Exception("Request timeout")
        except Exception as e:
            self.usage_stats["error_count"] += 1
            logger.error(f"OpenRouter request failed: {e}")
            raise

    async def parallel_completion(
        self,
        models: List[str],
        messages: List[Dict[str, Any]],
        max_tokens: Optional[int] = None,
        temperature: float = 0.7
    ) -> List[OpenRouterResponse]:
        """Execute parallel completions across multiple models"""
        tasks = []
        for model in models:
            task = self.chat_completion(
                model=model,
                messages=messages,
                max_tokens=max_tokens,
                temperature=temperature
            )
            tasks.append(task)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Filter out exceptions
        valid_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"Model {models[i]} failed: {result}")
                self.usage_stats["error_count"] += 1
            else:
                valid_results.append(result)
        
        return valid_results

    def get_models_for_mode(self, mode: str) -> List[str]:
        """Get available models for a specific IR mode"""
        return [model.value for model in self.mode_models.get(mode, [])]

    def get_model_config(self, model_id: str) -> Optional[ModelConfig]:
        """Get configuration for a specific model"""
        for model_enum in OpenRouterModel:
            if model_enum.value == model_id:
                return self.model_configs.get(model_enum)
        return None

    def _generate_cache_key(self, model: str, messages: List[Dict], max_tokens: Optional[int], temperature: float) -> str:
        """Generate cache key for request"""
        content = json.dumps({
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature
        }, sort_keys=True)
        return hashlib.md5(content.encode()).hexdigest()

    def get_usage_stats(self) -> Dict[str, Any]:
        """Get usage statistics"""
        return self.usage_stats.copy()

    def clear_cache(self):
        """Clear request cache"""
        self.request_cache.clear()

    def update_api_key(self, api_key: str):
        """Update OpenRouter API key"""
        self.api_key = api_key

    def is_configured(self) -> bool:
        """Check if OpenRouter is properly configured"""
        return bool(self.api_key)

# Global OpenRouter client instance
openrouter_client = OpenRouterClient()
