"""
Hybrid Multi-Model Orchestrator - Core intelligence layer
Implements field detection, parallel verification, conflict resolution, and confidence scoring
"""
import asyncio
import json
from datetime import datetime
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass
from enum import Enum
import logging

from .model_registry import ModelRegistry, TaskType, ModelTier, model_registry

logger = logging.getLogger(__name__)

class FieldType(str, Enum):
    CODING = "coding"
    SEARCH = "search"
    EDUCATION = "education"
    TRADING = "trading"
    CREATIVE = "creative"
    GENERAL = "general"

@dataclass
class ModelResponse:
    content: str
    confidence: float
    model_name: str
    processing_time: float
    metadata: Dict[str, Any]
    source: str

@dataclass
class VerificationResult:
    consensus_score: float
    confidence_score: float
    conflict_detected: bool
    recommended_response: Optional[ModelResponse]
    all_responses: List[ModelResponse]
    verification_metadata: Dict[str, Any]

class FieldDetector:
    """Detects the field/type of user requests using keyword analysis and semantic understanding"""
    
    def __init__(self):
        self.field_keywords = {
            FieldType.CODING: [
                "code", "programming", "python", "javascript", "react", "function",
                "algorithm", "debug", "api", "database", "frontend", "backend",
                "typescript", "nodejs", "docker", "git", "github", "deployment",
                "build", "test", "refactor", "architecture", "system", "design"
            ],
            FieldType.EDUCATION: [
                "learn", "study", "education", "tutorial", "explain", "teach",
                "homework", "assignment", "exam", "quiz", "notes", "course",
                "lesson", "practice", "understand", "concept", "theory", "academic"
            ],
            FieldType.TRADING: [
                "stock", "trade", "market", "investment", "portfolio", "analysis",
                "chart", "indicator", "strategy", "profit", "loss", "buy", "sell",
                "crypto", "forex", "technical", "fundamental", "risk", "return"
            ],
            FieldType.CREATIVE: [
                "design", "art", "image", "creative", "write", "story", "poem",
                "generate", "create", "visual", "graphic", "illustration", "content",
                "imagination", "artistic", "aesthetic", "style", "inspiration"
            ],
            FieldType.SEARCH: [
                "search", "find", "lookup", "information", "news", "data",
                "research", "browse", "explore", "discover", "locate", "query"
            ]
        }
        
        # Semantic patterns for better detection
        self.semantic_patterns = {
            FieldType.CODING: [
                r"build\s+.*\s+(app|system|platform)",
                r"implement\s+.*\s+(feature|function)",
                r"create\s+.*\s+(api|database|service)"
            ],
            FieldType.EDUCATION: [
                r"explain\s+.*",
                r"how\s+to\s+.*",
                r"what\s+is\s+.*"
            ],
            FieldType.TRADING: [
                r"analyze\s+.*\s+(stock|market)",
                r"predict\s+.*\s+(price|movement)",
                r"evaluate\s+.*\s+(investment|portfolio)"
            ]
        }
    
    async def detect_field(self, query: str) -> FieldType:
        """Detect the primary field of a user query"""
        query_lower = query.lower()
        field_scores = {}
        
        # Keyword-based scoring
        for field_type, keywords in self.field_keywords.items():
            score = sum(1 for keyword in keywords if keyword in query_lower)
            field_scores[field_type] = score
        
        # Length and complexity bonus for certain fields
        if len(query) > 200:
            field_scores[FieldType.CODING] += 1
            field_scores[FieldType.EDUCATION] += 1
        
        # Find the field with the highest score
        max_score = max(field_scores.values())
        if max_score == 0:
            return FieldType.GENERAL
        
        # Get all fields with max score (for tie-breaking)
        best_fields = [field for field, score in field_scores.items() if score == max_score]
        
        if len(best_fields) == 1:
            return best_fields[0]
        
        # Tie-breaking based on query characteristics
        if any(word in query_lower for word in ["code", "build", "implement"]):
            return FieldType.CODING
        elif any(word in query_lower for word in ["learn", "explain", "understand"]):
            return FieldType.EDUCATION
        elif any(word in query_lower for word in ["trade", "market", "investment"]):
            return FieldType.TRADING
        elif any(word in query_lower for word in ["create", "design", "art"]):
            return FieldType.CREATIVE
        else:
            return FieldType.SEARCH

class ConflictResolver:
    """Resolves conflicts between multiple model responses using consensus scoring"""
    
    def __init__(self):
        self.similarity_threshold = 0.3
        self.confidence_threshold = 0.7
    
    async def resolve_responses(self, responses: List[ModelResponse]) -> VerificationResult:
        """Resolve conflicts and select the best response"""
        if not responses:
            return VerificationResult(
                consensus_score=0.0,
                confidence_score=0.0,
                conflict_detected=False,
                recommended_response=None,
                all_responses=[],
                verification_metadata={"error": "No responses available"}
            )
        
        if len(responses) == 1:
            return VerificationResult(
                consensus_score=1.0,
                confidence_score=responses[0].confidence,
                conflict_detected=False,
                recommended_response=responses[0],
                all_responses=responses,
                verification_metadata={"single_response": True}
            )
        
        # Calculate pairwise similarities
        similarity_matrix = self._calculate_similarity_matrix(responses)
        
        # Calculate consensus scores
        consensus_scores = []
        for i, response in enumerate(responses):
            # Average similarity with other responses
            other_similarities = [similarity_matrix[i][j] for j in range(len(responses)) if i != j]
            avg_similarity = sum(other_similarities) / len(other_similarities) if other_similarities else 0
            
            # Weight by confidence
            weighted_score = (avg_similarity * 0.6) + (response.confidence * 0.4)
            consensus_scores.append(weighted_score)
        
        # Find best response
        best_idx = max(range(len(responses)), key=lambda i: consensus_scores[i])
        best_response = responses[best_idx]
        
        # Detect conflicts
        max_consensus = max(consensus_scores)
        min_consensus = min(consensus_scores)
        conflict_detected = (max_consensus - min_consensus) > 0.3
        
        # Overall confidence score
        overall_confidence = sum(consensus_scores) / len(consensus_scores)
        
        return VerificationResult(
            consensus_score=consensus_scores[best_idx],
            confidence_score=overall_confidence,
            conflict_detected=conflict_detected,
            recommended_response=best_response,
            all_responses=responses,
            verification_metadata={
                "consensus_scores": consensus_scores,
                "similarity_matrix": similarity_matrix,
                "conflict_level": "high" if conflict_detected else "low"
            }
        )
    
    def _calculate_similarity_matrix(self, responses: List[ModelResponse]) -> List[List[float]]:
        """Calculate similarity matrix between all responses"""
        n = len(responses)
        matrix = [[0.0 for _ in range(n)] for _ in range(n)]
        
        for i in range(n):
            for j in range(n):
                if i == j:
                    matrix[i][j] = 1.0
                else:
                    matrix[i][j] = self._calculate_similarity(responses[i], responses[j])
        
        return matrix
    
    def _calculate_similarity(self, response1: ModelResponse, response2: ModelResponse) -> float:
        """Calculate similarity between two responses"""
        content1 = response1.content.lower()
        content2 = response2.content.lower()
        
        # Word overlap similarity
        words1 = set(content1.split())
        words2 = set(content2.split())
        
        if not words1 or not words2:
            return 0.0
        
        intersection = words1.intersection(words2)
        union = words1.union(words2)
        
        jaccard_similarity = len(intersection) / len(union)
        
        # Length similarity (penalize very different lengths)
        len_diff = abs(len(content1) - len(content2))
        max_len = max(len(content1), len(content2))
        length_similarity = 1.0 - (len_diff / max_len) if max_len > 0 else 1.0
        
        # Combine similarities
        overall_similarity = (jaccard_similarity * 0.7) + (length_similarity * 0.3)
        
        return overall_similarity

class HybridOrchestrator:
    """Main orchestration system for hybrid multi-model processing"""
    
    def __init__(self, model_registry: ModelRegistry):
        self.model_registry = model_registry
        self.field_detector = FieldDetector()
        self.conflict_resolver = ConflictResolver()
        self.request_cache = {}
        self.performance_metrics = {
            "total_requests": 0,
            "successful_requests": 0,
            "average_response_time": 0.0,
            "cache_hits": 0
        }
    
    async def process_request(
        self, 
        query: str, 
        user_tier: ModelTier = ModelTier.FREE,
        verification_mode: str = "standard",  # "standard", "hyper", "minimal"
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Process a user request through the hybrid system"""
        start_time = datetime.now()
        
        try:
            # Check cache
            cache_key = f"{hash(query)}_{user_tier.value}_{verification_mode}"
            if cache_key in self.request_cache:
                self.performance_metrics["cache_hits"] += 1
                cached_result = self.request_cache[cache_key]
                cached_result["from_cache"] = True
                return cached_result
            
            # Detect field
            field_type = await self.field_detector.detect_field(query)
            task_type = self._map_field_to_task(field_type)
            
            logger.info(f"Detected field: {field_type.value}, Task type: {task_type.value}")
            
            # Determine verification level
            max_models = self._get_max_models(verification_mode)
            
            # Get models and generate responses
            responses = await self.model_registry.parallel_generate(
                query=query,
                task_type=task_type,
                tier=user_tier,
                max_models=max_models
            )
            
            # Convert to ModelResponse objects
            model_responses = []
            for resp in responses:
                model_responses.append(ModelResponse(
                    content=resp.get("content", ""),
                    confidence=resp.get("confidence", 0.0),
                    model_name=resp.get("model_name", "unknown"),
                    processing_time=resp.get("processing_time", 0.0),
                    metadata=resp.get("metadata", {}),
                    source=resp.get("source", "unknown")
                ))
            
            # Resolve conflicts and select best response
            verification_result = await self.conflict_resolver.resolve_responses(model_responses)
            
            # Build final response
            processing_time = (datetime.now() - start_time).total_seconds()
            
            final_response = {
                "content": verification_result.recommended_response.content if verification_result.recommended_response else "No response available",
                "confidence": verification_result.confidence_score,
                "consensus_score": verification_result.consensus_score,
                "conflict_detected": verification_result.conflict_detected,
                "field_type": field_type.value,
                "task_type": task_type.value,
                "verification_mode": verification_mode,
                "processing_time": processing_time,
                "models_used": [resp.model_name for resp in verification_result.all_responses],
                "primary_model": verification_result.recommended_response.model_name if verification_result.recommended_response else None,
                "all_responses": [
                    {
                        "content": resp.content,
                        "confidence": resp.confidence,
                        "model_name": resp.model_name,
                        "processing_time": resp.processing_time
                    }
                    for resp in verification_result.all_responses
                ],
                "verification_metadata": verification_result.verification_metadata,
                "timestamp": datetime.now().isoformat(),
                "from_cache": False
            }
            
            # Cache result
            self.request_cache[cache_key] = final_response
            
            # Update metrics
            self._update_metrics(processing_time, success=True)
            
            return final_response
            
        except Exception as e:
            logger.error(f"Error processing request: {e}")
            self._update_metrics(0, success=False)
            
            return {
                "content": f"Error processing request: {str(e)}",
                "confidence": 0.0,
                "consensus_score": 0.0,
                "conflict_detected": False,
                "field_type": "general",
                "task_type": "general",
                "verification_mode": verification_mode,
                "processing_time": (datetime.now() - start_time).total_seconds(),
                "models_used": [],
                "primary_model": None,
                "all_responses": [],
                "verification_metadata": {"error": str(e)},
                "timestamp": datetime.now().isoformat(),
                "from_cache": False
            }
    
    def _map_field_to_task(self, field_type: FieldType) -> TaskType:
        """Map field type to task type"""
        mapping = {
            FieldType.CODING: TaskType.CODING,
            FieldType.SEARCH: TaskType.SEARCH,
            FieldType.EDUCATION: TaskType.EDUCATION,
            FieldType.TRADING: TaskType.TRADING,
            FieldType.CREATIVE: TaskType.CREATIVE,
            FieldType.GENERAL: TaskType.REASONING
        }
        return mapping.get(field_type, TaskType.REASONING)
    
    def _get_max_models(self, verification_mode: str) -> int:
        """Get maximum number of models based on verification mode"""
        if verification_mode == "hyper":
            return 5
        elif verification_mode == "standard":
            return 3
        else:  # minimal
            return 1
    
    def _update_metrics(self, processing_time: float, success: bool):
        """Update performance metrics"""
        self.performance_metrics["total_requests"] += 1
        
        if success:
            self.performance_metrics["successful_requests"] += 1
            
            # Update average response time
            total_time = self.performance_metrics["average_response_time"] * (self.performance_metrics["successful_requests"] - 1)
            self.performance_metrics["average_response_time"] = (total_time + processing_time) / self.performance_metrics["successful_requests"]
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get performance metrics"""
        return self.performance_metrics.copy()
    
    def clear_cache(self):
        """Clear request cache"""
        self.request_cache.clear()

# Global orchestrator instance
hybrid_orchestrator = HybridOrchestrator(model_registry)
