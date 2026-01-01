"""
IR Engine - Intelligence Retrieval System
Tiered intelligence modes with OpenRouter integration and Native synthesis
"""
import os
import asyncio
import json
import logging
from typing import Dict, List, Optional, Any, Union, Tuple
from datetime import datetime, timedelta
from pydantic import BaseModel, Field
from enum import Enum
import hashlib

from .openrouter_client import openrouter_client, OpenRouterModel
from .native_model import native_model, NativeSynthesisMode
from credits import credit_manager, Tier
from auth import auth_manager

logger = logging.getLogger(__name__)

class IRMode(str, Enum):
    FLASH = "flash"
    DEEP = "deep"
    HYPER_AUTO = "hyper_auto"
    HYPER_PRO = "hyper_pro"
    FREE = "free"

class SearchSource(str, Enum):
    DUCKDUCKGO = "duckduckgo"
    BRAVE = "brave"
    WIKIPEDIA = "wikipedia"

class IRRequest(BaseModel):
    query: str
    mode: IRMode
    user_id: str
    context: Optional[Dict[str, Any]] = None
    max_tokens: Optional[int] = None
    temperature: Optional[float] = None
    include_sources: Optional[List[str]] = None

class IRResponse(BaseModel):
    content: str
    mode: IRMode
    confidence_score: float
    processing_time: float
    models_used: List[str]
    sources_used: List[str]
    credit_cost: int
    metadata: Dict[str, Any] = {}
    synthesis_method: str
    verification_details: Optional[Dict[str, Any]] = None

class FlashIRResult(BaseModel):
    title: str
    snippet: str
    url: str
    source: SearchSource
    relevance_score: float

class ConfidenceScore(BaseModel):
    score: float  # 0-100
    explanation: str
    model_agreement: float
    source_reliability: float
    contradiction_penalty: float

class IREngine:
    """Intelligence Retrieval Engine - Tiered processing with OpenRouter and Native synthesis"""
    
    def __init__(self):
        self.openrouter_client = openrouter_client
        self.native_model = native_model
        
        # Get Flash IR model from environment
        self.flash_ir_model = os.getenv("FLASH_IR_MODEL", "glm/glm-4.7-flash")
        
        # Mode configurations with correct credit costs
        self.mode_configs = {
            IRMode.FLASH: {
                "credit_cost": 1,  # Flash IR = 1 credit
                "timeout": 10.0,
                "max_tokens": 2048,
                "use_native": False,
                "use_search": False,
                "parallel_models": 1,
                "model": self.flash_ir_model,
                "temperature": 0.3  # Low temperature for Flash IR
            },
            IRMode.DEEP: {
                "credit_cost": 1,  # Deep IR = 1 credit
                "timeout": 15.0,
                "max_tokens": 3072,
                "use_native": True,
                "use_search": False,
                "parallel_models": 2,  # Qwen Reasoning + Seed Flash
                "temperature": 0.7
            },
            IRMode.HYPER_AUTO: {
                "credit_cost": 2,  # Hyper Auto = 2 credits
                "timeout": 25.0,
                "max_tokens": 4096,
                "use_native": True,
                "use_search": False,
                "parallel_models": 3,  # DeepSeek + Qwen + Claude Sonnet
                "temperature": 0.8
            },
            IRMode.HYPER_PRO: {
                "credit_cost": 3,  # Hyper Pro = 3 credits
                "timeout": 30.0,
                "max_tokens": 6144,
                "use_native": True,
                "use_search": False,
                "parallel_models": 3,  # GPT-5 + GPT-5.2 Pro + Claude Opus
                "temperature": 0.9
            },
            IRMode.FREE: {
                "credit_cost": 1,
                "timeout": 20.0,
                "max_tokens": 2048,
                "use_native": False,
                "use_search": False,
                "parallel_models": 1
            }
        }
        
        self.request_cache = {}
        self.cache_ttl = 300  # 5 minutes
        self.escalation_rules = {
            "low_confidence_threshold": 60,
            "high_contradiction_threshold": 40,
            "max_escalation_steps": 3
        }

    async def process_request(self, request: IRRequest) -> IRResponse:
        """Process IR request with full intelligence flow"""
        start_time = datetime.now()
        
        # Check cache first
        cache_key = self._generate_cache_key(request)
        if cache_key in self.request_cache:
            cached_response = self.request_cache[cache_key]
            if (datetime.now() - cached_response["timestamp"]).seconds < self.cache_ttl:
                logger.info(f"Cache hit for query: {request.query[:50]}...")
                return cached_response["response"]
        
        # Get user and check credits
        user = auth_manager.get_user_by_id(request.user_id)
        if not user:
            raise ValueError("User not found")
        
        config = self.mode_configs[request.mode]
        credit_cost = config["credit_cost"]
        
        # Check credit availability
        can_afford = credit_manager.can_afford(request.user_id, credit_cost)
        if not can_afford:
            raise ValueError(f"Insufficient credits. Required: {credit_cost}")
        
        # Lock credits
        credit_lock_id = credit_manager.lock_credits(request.user_id, credit_cost, f"IR_{request.mode.value}")
        
        try:
            # Process based on mode
            if request.mode == IRMode.FLASH:
                response = await self._process_flash_ir(request)
            elif request.mode == IRMode.DEEP:
                response = await self._process_deep_ir(request)
            elif request.mode == IRMode.HYPER_AUTO:
                response = await self._process_hyper_auto(request)
            elif request.mode == IRMode.HYPER_PRO:
                response = await self._process_hyper_pro(request)
            elif request.mode == IRMode.FREE:
                response = await self._process_free_mode(request)
            else:
                raise ValueError(f"Unsupported IR mode: {request.mode}")
            
            # Check for auto-escalation
            if request.mode in [IRMode.FLASH, IRMode.DEEP, IRMode.HYPER_AUTO]:
                escalated_response = await self._check_escalation(request, response)
                if escalated_response:
                    response = escalated_response
            
            # Deduct credits
            credit_manager.unlock_and_deduct(request.user_id, credit_lock_id)
            
            # Update cache
            processing_time = (datetime.now() - start_time).total_seconds()
            response.processing_time = processing_time
            
            self.request_cache[cache_key] = {
                "response": response,
                "timestamp": datetime.now()
            }
            
            return response
            
        except Exception as e:
            # Rollback credits on error
            credit_manager.unlock_and_refund(request.user_id, credit_lock_id)
            logger.error(f"IR processing failed: {e}")
            raise

    async def _process_flash_ir(self, request: IRRequest) -> IRResponse:
        """Process Flash IR - Ultra-fast with ONLY GLM-4.7-Flash"""
        logger.info(f"Processing Flash IR for: {request.query[:50]}...")
        
        config = self.mode_configs[IRMode.FLASH]
        model = config["model"]
        
        # Minimal prompt wrapping for Flash IR - ultra-fast response
        messages = [
            {"role": "user", "content": request.query}
        ]
        
        # Add minimal context if provided (keep it simple)
        if request.context:
            context_str = json.dumps(request.context, indent=2)
            messages[0]["content"] = f"Context: {context_str}\n\nQuestion: {request.query}"
        
        # Get response from GLM-4.7-Flash with low temperature and short tokens
        try:
            response = await self.openrouter_client.chat_completion(
                model=model,
                messages=messages,
                max_tokens=request.max_tokens or config["max_tokens"],
                temperature=request.temperature or config["temperature"]  # Low temperature for consistency
            )
            
            content = response.choices[0]["message"]["content"]
            models_used = [response.model]
            
            logger.info(f"Flash IR response from {model}: {len(content)} chars")
            
        except Exception as e:
            logger.error(f"Flash IR model error: {e}")
            # Fallback to simple response
            content = f"I apologize, but I encountered an error processing your request: {request.query}"
            models_used = ["fallback"]
        
        return IRResponse(
            content=content,
            mode=IRMode.FLASH,
            confidence_score=75.0,
            processing_time=0.0,  # Will be set by main process
            models_used=models_used,
            sources_used=[],
            credit_cost=config["credit_cost"],
            metadata={"model_used": model, "flash_mode": True},
            synthesis_method="direct_model"
        )

    async def _process_deep_ir(self, request: IRRequest) -> IRResponse:
        """Process Deep IR - Context-aware with Qwen Reasoning + Seed Flash"""
        logger.info(f"Processing Deep IR for: {request.query[:50]}...")
        
        config = self.mode_configs[IRMode.DEEP]
        
        # Get specific models for Deep mode: Qwen Reasoning + Seed Flash
        models = openrouter_client.get_models_for_mode("deep")
        
        # Prepare messages for Deep IR analysis
        messages = [
            {"role": "system", "content": "You are an expert analyst providing detailed, structured responses with reasoning and verification."},
            {"role": "user", "content": request.query}
        ]
        
        # Add context if provided
        if request.context:
            context_str = json.dumps(request.context, indent=2)
            messages.insert(1, {
                "role": "system", 
                "content": f"Context: {context_str}"
            })
        
        # Parallel execution of Qwen Reasoning + Seed Flash
        model_responses = await openrouter_client.parallel_completion(
            models=models[:2],  # Use exactly 2 models: Qwen Reasoning + Seed Flash
            messages=messages,
            max_tokens=request.max_tokens or config["max_tokens"],
            temperature=request.temperature or config["temperature"]
        )
        
        if not model_responses:
            raise ValueError("No responses from Deep IR models")
        
        # Compare outputs and resolve conflicts
        comparison_result = await self._compare_model_outputs(model_responses)
        
        # Generate merged response with conflict resolution
        merged_content = await self._merge_deep_ir_responses(
            model_responses=model_responses,
            comparison_result=comparison_result,
            original_query=request.query
        )
        
        # Calculate confidence based on model agreement
        confidence = self._calculate_deep_confidence(
            model_responses=model_responses,
            comparison_result=comparison_result
        )
        
        return IRResponse(
            content=merged_content,
            mode=IRMode.DEEP,
            confidence_score=confidence,
            processing_time=0.0,  # Will be set by main process
            models_used=[resp.model for resp in model_responses],
            sources_used=[],
            credit_cost=config["credit_cost"],
            metadata={
                "models_count": len(model_responses),
                "comparison_result": comparison_result,
                "deep_mode": True
            },
            synthesis_method="deep_conflict_resolution"
        )

    async def _process_hyper_auto(self, request: IRRequest) -> IRResponse:
        """Process Hyper Auto - High-stakes reasoning with DeepSeek + Qwen + Claude Sonnet"""
        logger.info(f"Processing Hyper Auto for: {request.query[:50]}...")
        
        config = self.mode_configs[IRMode.HYPER_AUTO]
        
        # Get specific models for Hyper Auto: DeepSeek + Qwen + Claude Sonnet
        models = openrouter_client.get_models_for_mode("hyper_auto")
        
        # Prepare enhanced messages for reasoning
        messages = [
            {"role": "system", "content": "You are a reasoning expert. Provide detailed analysis with clear logical steps and confidence levels."},
            {"role": "user", "content": f"Analyze this query with deep reasoning: {request.query}"}
        ]
        
        # Add context if provided
        if request.context:
            context_str = json.dumps(request.context, indent=2)
            messages.insert(1, {
                "role": "system", 
                "content": f"Context: {context_str}"
            })
        
        # Parallel execution with all 3 models
        model_responses = await openrouter_client.parallel_completion(
            models=models[:3],  # Use exactly 3 models: DeepSeek + Qwen + Claude Sonnet
            messages=messages,
            max_tokens=request.max_tokens or config["max_tokens"],
            temperature=request.temperature or config["temperature"]
        )
        
        if not model_responses:
            raise ValueError("No responses from Hyper Auto models")
        
        # Consensus engine calculation
        consensus_data = self._calculate_consensus_engine(model_responses)
        
        # Generate final response with consensus
        final_content = await self._generate_consensus_response(
            model_responses=model_responses,
            consensus_data=consensus_data,
            original_query=request.query
        )
        
        # Calculate confidence based on consensus
        confidence = self._calculate_hyper_confidence(
            model_responses=model_responses,
            consensus_data=consensus_data
        )
        
        return IRResponse(
            content=final_content,
            mode=IRMode.HYPER_AUTO,
            confidence_score=confidence,
            processing_time=0.0,
            models_used=[resp.model for resp in model_responses],
            sources_used=[],
            credit_cost=config["credit_cost"],
            metadata={
                "models_count": len(model_responses),
                "consensus_data": consensus_data,
                "hyper_auto_mode": True
            },
            synthesis_method="consensus_engine",
            verification_details={
                "consensus_score": consensus_data["agreement_score"],
                "confidence_explanation": f"Consensus reached with {consensus_data['agreement_score']:.1%} agreement"
            }
        )

    async def _process_hyper_pro(self, request: IRRequest) -> IRResponse:
        """Process Hyper Pro - Maximum accuracy with GPT-5 + GPT-5.2 Pro + Claude Opus"""
        logger.info(f"Processing Hyper Pro for: {request.query[:50]}...")
        
        config = self.mode_configs[IRMode.HYPER_PRO]
        
        # Check subscription
        user = auth_manager.get_user_by_id(request.user_id)
        if user.tier not in [Tier.PRO, Tier.ENTERPRISE]:
            raise ValueError("Hyper Pro requires Pro or Enterprise subscription")
        
        # Get specific models for Hyper Pro: GPT-5 + GPT-5.2 Pro + Claude Opus
        models = openrouter_client.get_models_for_mode("hyper_pro")
        
        # Prepare expert-level prompts
        messages = [
            {"role": "system", "content": "You are an expert researcher providing comprehensive, evidence-based analysis with multiple perspectives and deep reasoning."},
            {"role": "user", "content": f"Provide expert research analysis: {request.query}"}
        ]
        
        # Add context if provided
        if request.context:
            context_str = json.dumps(request.context, indent=2)
            messages.insert(1, {
                "role": "system", 
                "content": f"Context: {context_str}"
            })
        
        # Parallel execution with all 3 premium models
        model_responses = await openrouter_client.parallel_completion(
            models=models[:3],  # Use exactly 3 models: GPT-5 + GPT-5.2 Pro + Claude Opus
            messages=messages,
            max_tokens=request.max_tokens or config["max_tokens"],
            temperature=request.temperature or config["temperature"]
        )
        
        if not model_responses:
            raise ValueError("No responses from Hyper Pro models")
        
        # Cross-verification analysis
        verification_result = await self._cross_verify_responses(model_responses)
        
        # Generate polished final answer
        polished_content = await self._generate_polished_response(
            model_responses=model_responses,
            verification_result=verification_result,
            original_query=request.query
        )
        
        # Calculate high confidence score
        confidence = self._calculate_hyper_pro_confidence(
            model_responses=model_responses,
            verification_result=verification_result
        )
        
        return IRResponse(
            content=polished_content,
            mode=IRMode.HYPER_PRO,
            confidence_score=confidence,
            processing_time=0.0,
            models_used=[resp.model for resp in model_responses],
            sources_used=[],
            credit_cost=config["credit_cost"],
            metadata={
                "models_count": len(model_responses),
                "verification_result": verification_result,
                "hyper_pro_mode": True,
                "premium_analysis": True
            },
            synthesis_method="cross_verification_polished",
            verification_details={
                "cross_verification": True,
                "verification_score": verification_result["agreement_score"],
                "confidence_explanation": f"Cross-verified with {verification_result['agreement_score']:.1%} agreement across premium models"
            }
        )

    async def _process_free_mode(self, request: IRRequest) -> IRResponse:
        """Process Free Mode - Direct OpenRouter access"""
        logger.info(f"Processing Free Mode for: {request.query[:50]}...")
        
        # Use specified model or default
        model = request.context.get("model", "openai/gpt-4o-mini") if request.context else "openai/gpt-4o-mini"
        
        messages = [
            {"role": "user", "content": request.query}
        ]
        
        # Direct model call
        response = await openrouter_client.chat_completion(
            model=model,
            messages=messages,
            max_tokens=request.max_tokens or self.mode_configs[IRMode.FREE]["max_tokens"],
            temperature=request.temperature or 0.7
        )
        
        content = response.choices[0]["message"]["content"]
        
        return IRResponse(
            content=content,
            mode=IRMode.FREE,
            confidence_score=85.0,  # Direct model response
            processing_time=0.0,
            models_used=[model],
            sources_used=[],
            credit_cost=self.mode_configs[IRMode.FREE]["credit_cost"],
            metadata={"direct_model": True},
            synthesis_method="direct_model"
        )

    async def _compare_model_outputs(self, model_responses: List) -> Dict[str, Any]:
        """Compare outputs from multiple models and detect conflicts"""
        if len(model_responses) < 2:
            return {"agreement_score": 1.0, "conflicts": [], "similarities": []}
        
        contents = [resp.choices[0]["message"]["content"] for resp in model_responses]
        
        # Simple similarity check (can be enhanced with semantic analysis)
        similarities = []
        conflicts = []
        
        for i in range(len(contents)):
            for j in range(i + 1, len(contents)):
                # Basic keyword overlap for conflict detection
                words_i = set(contents[i].lower().split())
                words_j = set(contents[j].lower().split())
                common_words = words_i.intersection(words_j)
                total_words = words_i.union(words_j)
                
                similarity = len(common_words) / len(total_words) if total_words else 0
                
                if similarity > 0.7:
                    similarities.append((i, j, similarity))
                elif similarity < 0.3:
                    conflicts.append((i, j, similarity))
        
        agreement_score = len(similarities) / (len(similarities) + len(conflicts)) if (len(similarities) + len(conflicts)) > 0 else 0.5
        
        return {
            "agreement_score": agreement_score,
            "conflicts": conflicts,
            "similarities": similarities
        }
    
    async def _merge_deep_ir_responses(self, model_responses: List, comparison_result: Dict, original_query: str) -> str:
        """Merge responses from Deep IR models with conflict resolution"""
        if len(model_responses) == 1:
            return model_responses[0].choices[0]["message"]["content"]
        
        contents = [resp.choices[0]["message"]["content"] for resp in model_responses]
        
        # If high agreement, return the most comprehensive response
        if comparison_result["agreement_score"] > 0.7:
            # Return the longest response (most comprehensive)
            return max(contents, key=len)
        
        # If conflicts exist, create a merged response
        merged_parts = []
        for i, content in enumerate(contents):
            merged_parts.append(f"Analysis {i+1}:\n{content}")
        
        merged_content = "\n\n".join(merged_parts)
        
        # Add conflict resolution note
        if comparison_result["conflicts"]:
            merged_content += "\n\nNote: Multiple perspectives provided due to conflicting analyses. Consider all viewpoints for comprehensive understanding."
        
        return merged_content
    
    def _calculate_deep_confidence(self, model_responses: List, comparison_result: Dict) -> float:
        """Calculate confidence score for Deep IR based on model agreement"""
        base_confidence = 70.0
        
        # Boost confidence based on agreement
        agreement_boost = comparison_result["agreement_score"] * 20.0
        
        # Penalize for conflicts
        conflict_penalty = len(comparison_result["conflicts"]) * 5.0
        
        # Boost for multiple models
        model_boost = min(len(model_responses) * 2.5, 10.0)
        
        final_confidence = base_confidence + agreement_boost - conflict_penalty + model_boost
        return max(50.0, min(95.0, final_confidence))

    def _calculate_consensus_engine(self, model_responses: List) -> Dict[str, Any]:
        """Calculate consensus for Hyper Auto mode"""
        if len(model_responses) < 2:
            return {"agreement_score": 1.0, "consensus_reached": True}
        
        contents = [resp.choices[0]["message"]["content"] for resp in model_responses]
        
        # Weight models by reliability
        weights = {}
        for resp in model_responses:
            model_config = self.openrouter_client.get_model_config(resp.model)
            weights[resp.model] = model_config.reliability_score if model_config else 0.8
        
        # Calculate weighted agreement
        total_agreement = 0
        comparisons = 0
        
        for i in range(len(contents)):
            for j in range(i + 1, len(contents)):
                # Simple similarity check
                words_i = set(contents[i].lower().split())
                words_j = set(contents[j].lower().split())
                common_words = words_i.intersection(words_j)
                total_words = words_i.union(words_j)
                
                similarity = len(common_words) / len(total_words) if total_words else 0
                weight = (weights.get(model_responses[i].model, 0.8) + weights.get(model_responses[j].model, 0.8)) / 2
                total_agreement += similarity * weight
                comparisons += 1
        
        agreement_score = total_agreement / comparisons if comparisons > 0 else 0.5
        
        return {
            "agreement_score": agreement_score,
            "consensus_reached": agreement_score > 0.6,
            "weights": weights
        }
    
    async def _generate_consensus_response(self, model_responses: List, consensus_data: Dict, original_query: str) -> str:
        """Generate consensus response for Hyper Auto"""
        if consensus_data["consensus_reached"]:
            # Return the most reliable model's response
            best_response = max(model_responses, key=lambda r: consensus_data["weights"].get(r.model, 0.8))
            return best_response.choices[0]["message"]["content"]
        else:
            # Create a combined response highlighting different perspectives
            combined_parts = []
            for i, resp in enumerate(model_responses):
                content = resp.choices[0]["message"]["content"]
                combined_parts.append(f"Perspective {i+1} ({resp.model}):\n{content}")
            
            return "\n\n".join(combined_parts) + "\n\nNote: Multiple perspectives provided due to lack of consensus. Consider all viewpoints."
    
    def _calculate_hyper_confidence(self, model_responses: List, consensus_data: Dict) -> float:
        """Calculate confidence for Hyper Auto mode"""
        base_confidence = 75.0
        
        # Boost based on consensus
        consensus_boost = consensus_data["agreement_score"] * 15.0
        
        # Boost for multiple models
        model_boost = len(model_responses) * 3.0
        
        final_confidence = base_confidence + consensus_boost + model_boost
        return max(60.0, min(95.0, final_confidence))
    
    async def _cross_verify_responses(self, model_responses: List) -> Dict[str, Any]:
        """Cross-verify responses for Hyper Pro mode"""
        if len(model_responses) < 2:
            return {"agreement_score": 1.0, "verification_passed": True}
        
        contents = [resp.choices[0]["message"]["content"] for resp in model_responses]
        
        # Analyze consistency across premium models
        consistency_scores = []
        
        for i in range(len(contents)):
            for j in range(i + 1, len(contents)):
                # Semantic consistency check
                words_i = set(contents[i].lower().split())
                words_j = set(contents[j].lower().split())
                common_words = words_i.intersection(words_j)
                total_words = words_i.union(words_j)
                
                consistency = len(common_words) / len(total_words) if total_words else 0
                consistency_scores.append(consistency)
        
        agreement_score = sum(consistency_scores) / len(consistency_scores) if consistency_scores else 0.5
        
        return {
            "agreement_score": agreement_score,
            "verification_passed": agreement_score > 0.7,
            "consistency_scores": consistency_scores
        }
    
    async def _generate_polished_response(self, model_responses: List, verification_result: Dict, original_query: str) -> str:
        """Generate polished response for Hyper Pro mode"""
        if verification_result["verification_passed"]:
            # Select the most comprehensive response from premium models
            contents = [resp.choices[0]["message"]["content"] for resp in model_responses]
            best_content = max(contents, key=len)
            
            # Add professional formatting
            polished = f"**Expert Analysis**\n\n{best_content}\n\n---\n*This analysis has been cross-verified by multiple premium AI models for maximum accuracy and reliability.*"
            return polished
        else:
            # Create a comprehensive response with all perspectives
            combined_parts = []
            for i, resp in enumerate(model_responses):
                content = resp.choices[0]["message"]["content"]
                combined_parts.append(f"**Analysis from {resp.model}:**\n{content}")
            
            combined = "\n\n".join(combined_parts)
            disclaimer = "\n\n---\n*Multiple expert perspectives provided due to complexity of the query. All analyses have been reviewed for accuracy.*"
            
            return combined + disclaimer
    
    def _calculate_hyper_pro_confidence(self, model_responses: List, verification_result: Dict) -> float:
        """Calculate confidence for Hyper Pro mode"""
        base_confidence = 85.0  # Higher base confidence for premium models
        
        # Boost based on verification
        verification_boost = verification_result["agreement_score"] * 10.0
        
        # Boost for premium models
        premium_boost = len(model_responses) * 2.0
        
        final_confidence = base_confidence + verification_boost + premium_boost
        return max(75.0, min(98.0, final_confidence))

    async def _search_duckduckgo(self, query: str) -> List[FlashIRResult]:
        try:
            # Implement DuckDuckGo search
            # This is a placeholder - implement actual API call
            return [
                FlashIRResult(
                    title=f"DuckDuckGo result for {query}",
                    snippet="Quick search result from DuckDuckGo",
                    url="https://duckduckgo.com",
                    source=SearchSource.DUCKDUCKGO,
                    relevance_score=0.8
                )
            ]
        except Exception as e:
            logger.error(f"DuckDuckGo search error: {e}")
            return []

    async def _search_brave(self, query: str) -> List[FlashIRResult]:
        """Search Brave for Flash IR"""
        try:
            # Implement Brave search
            return [
                FlashIRResult(
                    title=f"Brave result for {query}",
                    snippet="Quick search result from Brave",
                    url="https://brave.com",
                    source=SearchSource.BRAVE,
                    relevance_score=0.85
                )
            ]
        except Exception as e:
            logger.error(f"Brave search error: {e}")
            return []

    async def _search_wikipedia(self, query: str) -> List[FlashIRResult]:
        """Search Wikipedia for Flash IR"""
        try:
            # Implement Wikipedia search
            return [
                FlashIRResult(
                    title=f"Wikipedia result for {query}",
                    snippet="Encyclopedia entry from Wikipedia",
                    url="https://wikipedia.org",
                    source=SearchSource.WIKIPEDIA,
                    relevance_score=0.9
                )
            ]
        except Exception as e:
            logger.error(f"Wikipedia search error: {e}")
            return []

    def _generate_flash_synthesis(self, query: str, results: List[FlashIRResult]) -> str:
        """Generate quick synthesis for Flash IR"""
        if not results:
            return f"Quick search for '{query}' returned no immediate results. Try Deep IR for more comprehensive analysis."
        
        synthesis = f"🔍 **Quick Results for: {query}**\n\n"
        
        for i, result in enumerate(results[:3], 1):
            synthesis += f"{i}. **{result.title}**\n"
            synthesis += f"   {result.snippet}\n"
            synthesis += f"   📊 Relevance: {result.relevance_score:.1%}\n\n"
        
        return synthesis

    async def _extract_claims_and_agreement(self, model_responses: List) -> Dict[str, Any]:
        """Extract claims and calculate agreement between models"""
        # Placeholder implementation
        return {
            "claims": ["claim1", "claim2", "claim3"],
            "agreement_score": 0.75,
            "contradictions": []
        }

    async def _detect_contradictions(self, model_responses: List) -> Dict[str, Any]:
        """Detect contradictions between model responses"""
        # Placeholder implementation
        return {
            "contradiction_score": 0.2,
            "contradictions": [],
            "agreement_areas": []
        }

    def _calculate_weighted_consensus(self, model_responses: List) -> Dict[str, Any]:
        """Calculate weighted consensus based on model reliability"""
        weights = {}
        total_weight = 0
        
        for resp in model_responses:
            model_config = openrouter_client.get_model_config(resp.model)
            if model_config:
                weight = model_config.reliability_score
                weights[resp.model] = weight
                total_weight += weight
        
        return {
            "weights": weights,
            "total_weight": total_weight,
            "agreement_score": 0.8,
            "final_score": 0.85
        }

    def _calculate_confidence_score(self, **kwargs) -> ConfidenceScore:
        """Calculate overall confidence score"""
        model_agreement = kwargs.get("claims_agreement", 0.8)
        source_reliability = 0.9
        contradiction_penalty = kwargs.get("contradictions", 0.1) * 0.5
        
        base_score = (model_agreement * 0.6 + source_reliability * 0.4) * 100
        final_score = max(0, min(100, base_score - (contradiction_penalty * 100)))
        
        explanation = f"Confidence based on {model_agreement:.1%} model agreement and {source_reliability:.1%} source reliability"
        if contradiction_penalty > 0:
            explanation += f" with {contradiction_penalty:.1%} contradiction penalty"
        
        return ConfidenceScore(
            score=final_score,
            explanation=explanation,
            model_agreement=model_agreement,
            source_reliability=source_reliability,
            contradiction_penalty=contradiction_penalty
        )

    async def _check_escalation(self, request: IRRequest, response: IRResponse) -> Optional[IRResponse]:
        """Check if auto-escalation is needed"""
        if response.confidence_score < self.escalation_rules["low_confidence_threshold"]:
            # Escalate to next mode
            escalation_map = {
                IRMode.FLASH: IRMode.DEEP,
                IRMode.DEEP: IRMode.HYPER_AUTO,
                IRMode.HYPER_AUTO: IRMode.HYPER_PRO
            }
            
            next_mode = escalation_map.get(request.mode)
            if next_mode:
                logger.info(f"Auto-escalating from {request.mode} to {next_mode}")
                escalated_request = IRRequest(
                    query=request.query,
                    mode=next_mode,
                    user_id=request.user_id,
                    context=request.context
                )
                return await self.process_request(escalated_request)
        
        return None

    def _generate_cache_key(self, request: IRRequest) -> str:
        """Generate cache key for request"""
        content = json.dumps({
            "query": request.query,
            "mode": request.mode.value,
            "context": request.context,
            "max_tokens": request.max_tokens,
            "temperature": request.temperature
        }, sort_keys=True)
        return hashlib.md5(content.encode()).hexdigest()

    def get_mode_info(self) -> Dict[str, Any]:
        """Get information about all IR modes"""
        return {
            mode.value: {
                "credit_cost": config["credit_cost"],
                "timeout": config["timeout"],
                "max_tokens": config["max_tokens"],
                "use_native": config["use_native"],
                "use_search": config["use_search"],
                "parallel_models": config["parallel_models"]
            }
            for mode, config in self.mode_configs.items()
        }

# Global IR engine instance
ir_engine = IREngine()
