"""
Memory Engine - User Context and Continuity System
Maintains short-term, session, and long-term memory across interactions
"""
import json
import logging
from typing import Dict, List, Optional, Any, Union
from datetime import datetime, timedelta
from pydantic import BaseModel, Field
from enum import Enum
import hashlib

logger = logging.getLogger(__name__)

class MemoryType(str, Enum):
    SHORT_TERM = "short_term"
    SESSION = "session"
    LONG_TERM = "long_term"
    PREFERENCE = "preference"

class MemoryItem(BaseModel):
    id: str
    user_id: str
    memory_type: MemoryType
    content: Dict[str, Any]
    timestamp: datetime
    expires_at: Optional[datetime] = None
    importance_score: float = 1.0
    tags: List[str] = []
    access_count: int = 0
    last_accessed: Optional[datetime] = None

class MemoryQuery(BaseModel):
    user_id: str
    query: str
    context_type: Optional[str] = None
    limit: int = 10
    include_expired: bool = False

class MemoryResponse(BaseModel):
    items: List[MemoryItem]
    total_count: int
    context_summary: str
    relevance_score: float

class MemoryEngine:
    """Memory Engine - Context and continuity management"""
    
    def __init__(self):
        # In-memory storage (in production, use Redis or database)
        self.memory_store: Dict[str, Dict[str, MemoryItem]] = {
            memory_type.value: {} for memory_type in MemoryType
        }
        
        # Configuration
        self.retention_periods = {
            MemoryType.SHORT_TERM: timedelta(hours=1),
            MemoryType.SESSION: timedelta(days=1),
            MemoryType.LONG_TERM: timedelta(days=90),
            MemoryType.PREFERENCE: timedelta(days=365)
        }
        
        self.max_items_per_type = {
            MemoryType.SHORT_TERM: 50,
            MemoryType.SESSION: 100,
            MemoryType.LONG_TERM: 500,
            MemoryType.PREFERENCE: 50
        }
        
        # Statistics
        self.stats = {
            "total_memories": 0,
            "memories_by_type": {memory_type.value: 0 for memory_type in MemoryType},
            "cache_hits": 0,
            "cache_misses": 0
        }

    async def store_memory(
        self,
        user_id: str,
        memory_type: MemoryType,
        content: Dict[str, Any],
        importance_score: float = 1.0,
        tags: List[str] = None,
        expires_in: Optional[timedelta] = None
    ) -> str:
        """Store a memory item"""
        memory_id = self._generate_memory_id(user_id, content)
        
        # Calculate expiration
        expires_at = None
        if expires_in:
            expires_at = datetime.now() + expires_in
        else:
            retention_period = self.retention_periods.get(memory_type)
            if retention_period:
                expires_at = datetime.now() + retention_period
        
        # Create memory item
        memory_item = MemoryItem(
            id=memory_id,
            user_id=user_id,
            memory_type=memory_type,
            content=content,
            timestamp=datetime.now(),
            expires_at=expires_at,
            importance_score=importance_score,
            tags=tags or [],
            access_count=0,
            last_accessed=datetime.now()
        )
        
        # Store in appropriate memory type
        memory_store = self.memory_store[memory_type.value]
        
        # Check capacity and cleanup if needed
        if len(memory_store) >= self.max_items_per_type[memory_type]:
            await self._cleanup_memory_type(memory_type)
        
        # Store the memory
        memory_store[memory_id] = memory_item
        
        # Update stats
        self.stats["total_memories"] += 1
        self.stats["memories_by_type"][memory_type.value] += 1
        
        logger.info(f"Stored {memory_type.value} memory for user {user_id}: {memory_id}")
        
        return memory_id

    async def retrieve_memories(
        self,
        user_id: str,
        memory_type: Optional[MemoryType] = None,
        limit: int = 10,
        include_expired: bool = False,
        tags: List[str] = None
    ) -> List[MemoryItem]:
        """Retrieve memories for a user"""
        memories = []
        
        # Search in specified memory type or all types
        search_types = [memory_type] if memory_type else list(MemoryType)
        
        for mem_type in search_types:
            memory_store = self.memory_store[mem_type.value]
            
            for memory_item in memory_store.values():
                # Filter by user
                if memory_item.user_id != user_id:
                    continue
                
                # Filter by expiration
                if not include_expired and memory_item.expires_at:
                    if datetime.now() > memory_item.expires_at:
                        continue
                
                # Filter by tags
                if tags and not any(tag in memory_item.tags for tag in tags):
                    continue
                
                memories.append(memory_item)
        
        # Sort by importance and timestamp
        memories.sort(key=lambda m: (m.importance_score, m.timestamp), reverse=True)
        
        # Update access stats
        for memory in memories[:limit]:
            memory.access_count += 1
            memory.last_accessed = datetime.now()
        
        return memories[:limit]

    async def search_memories(self, query: MemoryQuery) -> MemoryResponse:
        """Search memories with semantic matching"""
        relevant_memories = []
        
        # Search across all memory types
        for memory_type in MemoryType:
            memory_store = self.memory_store[memory_type.value]
            
            for memory_item in memory_store.values():
                # Filter by user
                if memory_item.user_id != query.user_id:
                    continue
                
                # Filter by expiration
                if not query.include_expired and memory_item.expires_at:
                    if datetime.now() > memory_item.expires_at:
                        continue
                
                # Semantic relevance check
                relevance = self._calculate_relevance(query.query, memory_item.content)
                if relevance > 0.3:  # Threshold
                    memory_item.relevance_score = relevance
                    relevant_memories.append(memory_item)
        
        # Sort by relevance
        relevant_memories.sort(key=lambda m: m.relevance_score, reverse=True)
        
        # Limit results
        limited_memories = relevant_memories[:query.limit]
        
        # Generate context summary
        context_summary = self._generate_context_summary(limited_memories)
        
        # Calculate overall relevance
        overall_relevance = sum(m.relevance_score for m in limited_memories) / len(limited_memories) if limited_memories else 0.0
        
        return MemoryResponse(
            items=limited_memories,
            total_count=len(relevant_memories),
            context_summary=context_summary,
            relevance_score=overall_relevance
        )

    async def store_conversation_context(
        self,
        user_id: str,
        query: str,
        response: str,
        mode: str,
        metadata: Dict[str, Any] = None
    ) -> str:
        """Store conversation context"""
        content = {
            "query": query,
            "response": response,
            "mode": mode,
            "metadata": metadata or {}
        }
        
        return await self.store_memory(
            user_id=user_id,
            memory_type=MemoryType.SHORT_TERM,
            content=content,
            importance_score=1.0,
            tags=["conversation", mode]
        )

    async def store_user_preference(
        self,
        user_id: str,
        preference_key: str,
        preference_value: Any
    ) -> str:
        """Store user preference"""
        content = {
            "key": preference_key,
            "value": preference_value
        }
        
        return await self.store_memory(
            user_id=user_id,
            memory_type=MemoryType.PREFERENCE,
            content=content,
            importance_score=2.0,
            tags=["preference", preference_key]
        )

    async def get_user_preferences(self, user_id: str) -> Dict[str, Any]:
        """Get all user preferences"""
        preferences = {}
        
        preference_memories = await self.retrieve_memories(
            user_id=user_id,
            memory_type=MemoryType.PREFERENCE,
            include_expired=False
        )
        
        for memory in preference_memories:
            key = memory.content.get("key")
            value = memory.content.get("value")
            if key and value is not None:
                preferences[key] = value
        
        return preferences

    async def get_conversation_context(
        self,
        user_id: str,
        limit: int = 5
    ) -> List[Dict[str, Any]]:
        """Get recent conversation context"""
        conversation_memories = await self.retrieve_memories(
            user_id=user_id,
            memory_type=MemoryType.SHORT_TERM,
            limit=limit,
            tags=["conversation"]
        )
        
        return [
            {
                "query": memory.content.get("query"),
                "response": memory.content.get("response"),
                "mode": memory.content.get("mode"),
                "timestamp": memory.timestamp.isoformat(),
                "metadata": memory.content.get("metadata", {})
            }
            for memory in conversation_memories
        ]

    async def inject_context_into_request(
        self,
        user_id: str,
        current_query: str
    ) -> Dict[str, Any]:
        """Inject relevant context into request"""
        # Get conversation context
        conversation_context = await self.get_conversation_context(user_id, limit=3)
        
        # Get user preferences
        user_preferences = await self.get_user_preferences(user_id)
        
        # Search for relevant memories
        memory_search = MemoryQuery(
            user_id=user_id,
            query=current_query,
            limit=5
        )
        relevant_memories = await self.search_memories(memory_search)
        
        # Build context injection
        context_injection = {
            "conversation_history": conversation_context,
            "user_preferences": user_preferences,
            "relevant_memories": [
                {
                    "content": memory.content,
                    "relevance": memory.relevance_score,
                    "timestamp": memory.timestamp.isoformat()
                }
                for memory in relevant_memories.items
            ],
            "context_summary": relevant_memories.context_summary
        }
        
        return context_injection

    async def cleanup_expired_memories(self):
        """Clean up expired memories"""
        cleaned_count = 0
        
        for memory_type in MemoryType:
            memory_store = self.memory_store[memory_type.value]
            expired_keys = []
            
            for memory_id, memory_item in memory_store.items():
                if memory_item.expires_at and datetime.now() > memory_item.expires_at:
                    expired_keys.append(memory_id)
            
            # Remove expired memories
            for key in expired_keys:
                del memory_store[key]
                cleaned_count += 1
                self.stats["memories_by_type"][memory_type.value] -= 1
        
        self.stats["total_memories"] -= cleaned_count
        logger.info(f"Cleaned up {cleaned_count} expired memories")

    async def _cleanup_memory_type(self, memory_type: MemoryType):
        """Cleanup old memories when capacity is reached"""
        memory_store = self.memory_store[memory_type.value]
        
        # Sort by importance and last accessed time
        sorted_memories = sorted(
            memory_store.items(),
            key=lambda x: (x[1].importance_score, x[1].last_accessed or x[1].timestamp)
        )
        
        # Remove oldest/least important memories
        items_to_remove = len(sorted_memories) - self.max_items_per_type[memory_type] + 1
        
        for i in range(items_to_remove):
            memory_id = sorted_memories[i][0]
            del memory_store[memory_id]
            self.stats["memories_by_type"][memory_type.value] -= 1
            self.stats["total_memories"] -= 1

    def _generate_memory_id(self, user_id: str, content: Dict[str, Any]) -> str:
        """Generate unique memory ID"""
        content_str = json.dumps(content, sort_keys=True)
        hash_input = f"{user_id}_{datetime.now().isoformat()}_{content_str}"
        return hashlib.md5(hash_input.encode()).hexdigest()

    def _calculate_relevance(self, query: str, content: Dict[str, Any]) -> float:
        """Calculate semantic relevance between query and memory content"""
        # Simple keyword-based relevance (in production, use embeddings)
        query_words = set(query.lower().split())
        
        # Convert content to string and extract words
        content_str = json.dumps(content, default=str).lower()
        content_words = set(content_str.split())
        
        # Calculate Jaccard similarity
        intersection = query_words.intersection(content_words)
        union = query_words.union(content_words)
        
        if not union:
            return 0.0
        
        return len(intersection) / len(union)

    def _generate_context_summary(self, memories: List[MemoryItem]) -> str:
        """Generate summary of context memories"""
        if not memories:
            return "No relevant context found."
        
        summary_parts = []
        
        # Group by memory type
        by_type = {}
        for memory in memories:
            mem_type = memory.memory_type.value
            if mem_type not in by_type:
                by_type[mem_type] = []
            by_type[mem_type].append(memory)
        
        for mem_type, type_memories in by_type.items():
            if mem_type == "short_term":
                summary_parts.append(f"Recent conversations: {len(type_memories)}")
            elif mem_type == "preference":
                summary_parts.append(f"User preferences: {len(type_memories)}")
            elif mem_type == "long_term":
                summary_parts.append(f"Long-term memories: {len(type_memories)}")
        
        return " | ".join(summary_parts)

    def get_memory_stats(self) -> Dict[str, Any]:
        """Get memory engine statistics"""
        return {
            "total_memories": self.stats["total_memories"],
            "memories_by_type": self.stats["memories_by_type"],
            "cache_hit_rate": self.stats["cache_hits"] / (self.stats["cache_hits"] + self.stats["cache_misses"]) if (self.stats["cache_hits"] + self.stats["cache_misses"]) > 0 else 0.0,
            "capacity_usage": {
                mem_type.value: len(self.memory_store[mem_type.value]) / self.max_items_per_type[mem_type]
                for mem_type in MemoryType
            }
        }

    async def clear_user_memories(self, user_id: str, memory_type: Optional[MemoryType] = None):
        """Clear all memories for a user"""
        cleared_count = 0
        
        types_to_clear = [memory_type] if memory_type else list(MemoryType)
        
        for mem_type in types_to_clear:
            memory_store = self.memory_store[mem_type.value]
            keys_to_remove = [key for key, memory in memory_store.items() if memory.user_id == user_id]
            
            for key in keys_to_remove:
                del memory_store[key]
                cleared_count += 1
                self.stats["memories_by_type"][mem_type.value] -= 1
        
        self.stats["total_memories"] -= cleared_count
        logger.info(f"Cleared {cleared_count} memories for user {user_id}")

# Global memory engine instance
memory_engine = MemoryEngine()
