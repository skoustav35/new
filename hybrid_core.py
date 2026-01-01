"""
Hybrid Multi-Model Orchestration Core
Manages field detection, model pools, and conflict resolution
Now supports dynamic API key retrieval from database
"""
import asyncio
import os
from typing import Dict, List, Optional, Any
from enum import Enum
import httpx

class Field(Enum):
    """Detected field categories for intelligent model routing"""
    CODING = "coding"
    EDUCATION = "education"
    TRADING = "trading"
    CREATIVE = "creative"
    GENERAL = "general"
    SEARCH = "search"

class ModelPool:
    """Manages pools of models for different fields"""
    
    POOLS = {
        Field.CODING: [
            {"name": "gpt-4o", "provider": "openai", "weight": 0.4},
            {"name": "claude-opus", "provider": "anthropic", "weight": 0.3},
            {"name": "gemini-pro", "provider": "google", "weight": 0.3}
        ],
        Field.EDUCATION: [
            {"name": "gpt-4o-mini", "provider": "openai", "weight": 0.4},
            {"name": "gemini-nano-banana", "provider": "google", "weight": 0.3},
            {"name": "claude-sonnet", "provider": "anthropic", "weight": 0.3}
        ],
        Field.TRADING: [
            {"name": "gpt-4o", "provider": "openai", "weight": 0.5},
            {"name": "claude-opus", "provider": "anthropic", "weight": 0.5}
        ],
        Field.CREATIVE: [
            {"name": "gpt-4o", "provider": "openai", "weight": 0.4},
            {"name": "claude-opus", "provider": "anthropic", "weight": 0.3},
            {"name": "gemini-pro", "provider": "google", "weight": 0.3}
        ],
        Field.GENERAL: [
            {"name": "gpt-4o-mini", "provider": "openai", "weight": 0.6},
            {"name": "gemini-nano-banana", "provider": "google", "weight": 0.4}
        ]
    }
    
    @classmethod
    def get_pool(cls, field: Field) -> List[Dict]:
        """Get model pool for a specific field"""
        return cls.POOLS.get(field, cls.POOLS[Field.GENERAL])

class FieldDetector:
    """Detects the field/domain of a user query"""
    
    KEYWORDS = {
        Field.CODING: ["code", "function", "class", "debug", "api", "algorithm", "programming", "python", "javascript", "react", "build", "app", "generate project", "create application"],
        Field.EDUCATION: ["learn", "teach", "explain", "quiz", "notes", "study", "course", "homework", "tutorial"],
        Field.TRADING: ["stock", "trade", "market", "crypto", "invest", "portfolio", "chart", "indicator", "price"],
        Field.CREATIVE: ["image", "generate", "picture", "art", "design", "visual", "create image", "draw"],
        Field.SEARCH: ["search", "find", "lookup", "what is", "who is", "when did", "where is"]
    }
    
    @classmethod
    async def detect(cls, query: str) -> Field:
        """Detect field from query using keyword matching"""
        query_lower = query.lower()
        
        # Count keyword matches for each field
        scores = {}
        for field, keywords in cls.KEYWORDS.items():
            score = sum(1 for keyword in keywords if keyword in query_lower)
            scores[field] = score
        
        # Return field with highest score, default to GENERAL
        max_field = max(scores, key=scores.get)
        return max_field if scores[max_field] > 0 else Field.GENERAL

class HybridCore:
    """Core orchestration engine for multi-model AI operations"""
    
    def __init__(self, key_manager=None):
        self.field_detector = FieldDetector()
        self.model_pool = ModelPool()
        self.key_manager = key_manager  # Optional KeyManager instance
        self._api_keys_cache = {}  # Cache for API keys
    
    async def _get_api_key(self, key_name: str) -> Optional[str]:
        """Get API key from KeyManager or environment"""
        # Check cache first
        if key_name in self._api_keys_cache:
            return self._api_keys_cache[key_name]
        
        # Try KeyManager if available
        if self.key_manager:
            key = await self.key_manager.get_key(key_name)
            if key:
                self._api_keys_cache[key_name] = key
                return key
        
        # Fallback to environment variable
        key = os.getenv(key_name)
        if key:
            self._api_keys_cache[key_name] = key
        return key
    
    async def call_llm(self, provider: str, model: str, prompt: str, max_tokens: int = 2000) -> str:
        """Call LLM with timeout and error handling, using dynamic API keys"""
        try:
            # Get API key dynamically
            api_key = await self._get_api_key("EMERGENT_LLM_KEY")
            if not api_key:
                return "[ERROR] EMERGENT_LLM_KEY not configured. Please add it in Admin Panel -> API Keys."
            
            # Use emergentintegrations for all LLM calls
            url = "https://api.emergentagi.com/v1/chat/completions"
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            }
            
            payload = {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": max_tokens
            }
            
            async with httpx.AsyncClient(timeout=90.0) as client:
                response = await client.post(url, json=payload, headers=headers)
                response.raise_for_status()
                data = response.json()
                return data["choices"][0]["message"]["content"]
        
        except asyncio.TimeoutError:
            return f"[TIMEOUT] Model {model} timed out"
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 401:
                return "[ERROR] Invalid API key. Please check your EMERGENT_LLM_KEY in Admin Panel."
            return f"[ERROR] HTTP {e.response.status_code}: {e.response.text}"
        except Exception as e:
            return f"[ERROR] {str(e)}"
    
    async def orchestrate(self, query: str, field: Optional[Field] = None, use_verification: bool = True) -> Dict[str, Any]:
        """
        Main orchestration method
        1. Detect field if not provided
        2. Get primary model response
        3. Optionally verify with model pool
        4. Resolve conflicts and return final answer
        """
        # Step 1: Detect field
        if field is None:
            field = await self.field_detector.detect(query)
        
        # Step 2: Get model pool for this field
        pool = self.model_pool.get_pool(field)
        primary_model = pool[0]  # Highest weighted model
        
        # Step 3: Get primary response
        primary_response = await self.call_llm(
            primary_model["provider"],
            primary_model["name"],
            query
        )
        
        result = {
            "field": field.value,
            "primary_model": primary_model["name"],
            "primary_response": primary_response,
            "verified": False,
            "verification_results": []
        }
        
        # Step 4: Optional verification with other models
        if use_verification and len(pool) > 1 and not primary_response.startswith("[ERROR]"):
            verification_tasks = []
            for model in pool[1:3]:  # Use up to 2 additional models
                verification_tasks.append(
                    self.call_llm(model["provider"], model["name"], query)
                )
            
            verification_responses = await asyncio.gather(*verification_tasks)
            result["verification_results"] = [
                {"model": pool[i+1]["name"], "response": resp}
                for i, resp in enumerate(verification_responses)
            ]
            result["verified"] = True
        
        # Step 5: Conflict resolution (simple majority or primary wins)
        result["final_answer"] = primary_response
        
        return result
    
    async def generate_with_context(self, query: str, context: str, field: Field) -> str:
        """Generate response with additional context"""
        pool = self.model_pool.get_pool(field)
        primary_model = pool[0]
        
        enhanced_prompt = f"""Context: {context}

Query: {query}

Provide a detailed and accurate response."""
        
        response = await self.call_llm(
            primary_model["provider"],
            primary_model["name"],
            enhanced_prompt,
            max_tokens=3000
        )
        
        return response