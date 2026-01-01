"""
Chat Memory System - Persistent chat sessions and history
Manages chat sessions, message history, and context window management
"""
import os
import json
import logging
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from pydantic import BaseModel, Field
from enum import Enum
import uuid
from pymongo import MongoClient
from bson import ObjectId

logger = logging.getLogger(__name__)

class MessageRole(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"

class ChatMessage(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    role: MessageRole
    content: str
    timestamp: datetime = Field(default_factory=datetime.now)
    mode: Optional[str] = None
    models_used: List[str] = []
    confidence_score: Optional[float] = None
    credit_cost: Optional[int] = None
    processing_time: Optional[float] = None
    metadata: Dict[str, Any] = {}

class ChatSession(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    title: str
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
    messages: List[ChatMessage] = []
    mode: Optional[str] = None
    metadata: Dict[str, Any] = {}

class ChatMemoryManager:
    """Manages chat sessions and message persistence"""
    
    def __init__(self):
        self.mongodb_url = os.getenv("MONGODB_URL", "mongodb://localhost:27017")
        self.db_name = "sarkargpt_chat"
        self.collection_name = "chat_sessions"
        
        # Initialize MongoDB connection
        self.client = None
        self.db = None
        self.collection = None
        
        # In-memory cache for active sessions
        self.session_cache = {}
        self.cache_ttl = 3600  # 1 hour
        
        self._connect_to_mongodb()
    
    def _connect_to_mongodb(self):
        """Connect to MongoDB"""
        try:
            self.client = MongoClient(self.mongodb_url)
            self.db = self.client[self.db_name]
            self.collection = self.db[self.collection_name]
            
            # Test connection
            self.client.admin.command('ping')
            logger.info("✅ Connected to MongoDB for chat memory")
            
        except Exception as e:
            logger.warning(f"⚠️ MongoDB connection failed: {e}")
            logger.info("📝 Using in-memory chat storage (sessions will be lost on restart)")
            self.client = None
    
    async def create_session(self, user_id: str, title: str, mode: Optional[str] = None) -> ChatSession:
        """Create a new chat session"""
        session = ChatSession(
            user_id=user_id,
            title=title,
            mode=mode
        )
        
        # Save to MongoDB if available
        if self.collection:
            try:
                session_dict = session.dict()
                session_dict["created_at"] = session.created_at
                session_dict["updated_at"] = session.updated_at
                
                result = self.collection.insert_one(session_dict)
                session.id = str(result.inserted_id)
                
            except Exception as e:
                logger.error(f"Failed to save session to MongoDB: {e}")
        
        # Cache in memory
        self.session_cache[session.id] = session
        
        logger.info(f"Created chat session {session.id} for user {user_id}")
        return session
    
    async def get_session(self, session_id: str) -> Optional[ChatSession]:
        """Get chat session by ID"""
        # Check cache first
        if session_id in self.session_cache:
            return self.session_cache[session_id]
        
        # Load from MongoDB
        if self.collection:
            try:
                session_doc = self.collection.find_one({"_id": ObjectId(session_id)})
                if session_doc:
                    # Convert ObjectId to string
                    session_doc["id"] = str(session_doc.pop("_id"))
                    
                    # Convert datetime objects
                    if "created_at" in session_doc:
                        session_doc["created_at"] = session_doc["created_at"]
                    if "updated_at" in session_doc:
                        session_doc["updated_at"] = session_doc["updated_at"]
                    
                    # Convert messages
                    messages = []
                    for msg_data in session_doc.get("messages", []):
                        msg_data["timestamp"] = msg_data["timestamp"]
                        messages.append(ChatMessage(**msg_data))
                    session_doc["messages"] = messages
                    
                    session = ChatSession(**session_doc)
                    self.session_cache[session_id] = session
                    return session
                    
            except Exception as e:
                logger.error(f"Failed to load session from MongoDB: {e}")
        
        return None
    
    async def add_message(self, session_id: str, message: ChatMessage) -> bool:
        """Add a message to a chat session"""
        session = await self.get_session(session_id)
        if not session:
            return False
        
        # Add message to session
        session.messages.append(message)
        session.updated_at = datetime.now()
        
        # Update title if this is the first user message
        if len(session.messages) == 1 and message.role == MessageRole.USER:
            # Generate title from first message (first 50 chars)
            session.title = message.content[:50] + "..." if len(message.content) > 50 else message.content
        
        # Save to MongoDB
        if self.collection:
            try:
                update_data = {
                    "messages": [msg.dict() for msg in session.messages],
                    "updated_at": session.updated_at,
                    "title": session.title
                }
                
                self.collection.update_one(
                    {"_id": ObjectId(session_id)},
                    {"$set": update_data}
                )
                
            except Exception as e:
                logger.error(f"Failed to save message to MongoDB: {e}")
        
        # Update cache
        self.session_cache[session_id] = session
        
        logger.info(f"Added message to session {session_id}")
        return True
    
    async def get_user_sessions(self, user_id: str, limit: int = 50) -> List[ChatSession]:
        """Get all chat sessions for a user"""
        sessions = []
        
        if self.collection:
            try:
                cursor = self.collection.find(
                    {"user_id": user_id}
                ).sort("updated_at", -1).limit(limit)
                
                for doc in cursor:
                    # Convert ObjectId to string
                    doc["id"] = str(doc.pop("_id"))
                    
                    # Convert datetime objects
                    if "created_at" in doc:
                        doc["created_at"] = doc["created_at"]
                    if "updated_at" in doc:
                        doc["updated_at"] = doc["updated_at"]
                    
                    # Convert messages (limit for performance)
                    messages = []
                    for msg_data in doc.get("messages", []):
                        msg_data["timestamp"] = msg_data["timestamp"]
                        messages.append(ChatMessage(**msg_data))
                    doc["messages"] = messages[-10:]  # Last 10 messages
                    
                    sessions.append(ChatSession(**doc))
                    
            except Exception as e:
                logger.error(f"Failed to load user sessions from MongoDB: {e}")
        
        return sessions
    
    async def delete_session(self, session_id: str, user_id: str) -> bool:
        """Delete a chat session"""
        # Remove from cache
        if session_id in self.session_cache:
            del self.session_cache[session_id]
        
        # Remove from MongoDB
        if self.collection:
            try:
                result = self.collection.delete_one({
                    "_id": ObjectId(session_id),
                    "user_id": user_id
                })
                
                success = result.deleted_count > 0
                if success:
                    logger.info(f"Deleted session {session_id}")
                return success
                
            except Exception as e:
                logger.error(f"Failed to delete session from MongoDB: {e}")
        
        return False
    
    async def get_context_messages(self, session_id: str, max_tokens: int = 8000) -> List[ChatMessage]:
        """Get recent messages within token limit for context"""
        session = await self.get_session(session_id)
        if not session:
            return []
        
        # Get recent messages (simple token estimation: 4 chars per token)
        context_messages = []
        total_chars = 0
        
        # Iterate from newest to oldest
        for message in reversed(session.messages):
            message_chars = len(message.content)
            
            if total_chars + message_chars > max_tokens * 4:
                break
            
            context_messages.insert(0, message)  # Insert at beginning to maintain order
            total_chars += message_chars
        
        return context_messages
    
    async def update_session_mode(self, session_id: str, mode: str) -> bool:
        """Update the mode for a session"""
        session = await self.get_session(session_id)
        if not session:
            return False
        
        session.mode = mode
        session.updated_at = datetime.now()
        
        # Save to MongoDB
        if self.collection:
            try:
                self.collection.update_one(
                    {"_id": ObjectId(session_id)},
                    {"$set": {"mode": mode, "updated_at": session.updated_at}}
                )
                
            except Exception as e:
                logger.error(f"Failed to update session mode: {e}")
        
        # Update cache
        self.session_cache[session_id] = session
        
        return True
    
    def get_session_stats(self, user_id: str) -> Dict[str, Any]:
        """Get statistics for user's sessions"""
        stats = {
            "total_sessions": 0,
            "total_messages": 0,
            "total_credits_used": 0,
            "modes_used": set(),
            "last_activity": None
        }
        
        if self.collection:
            try:
                # Get all sessions for user
                cursor = self.collection.find({"user_id": user_id})
                
                for doc in cursor:
                    stats["total_sessions"] += 1
                    
                    messages = doc.get("messages", [])
                    stats["total_messages"] += len(messages)
                    
                    # Calculate credits used
                    for msg in messages:
                        if msg.get("credit_cost"):
                            stats["total_credits_used"] += msg["credit_cost"]
                    
                    # Track modes used
                    if doc.get("mode"):
                        stats["modes_used"].add(doc["mode"])
                    
                    # Track last activity
                    updated_at = doc.get("updated_at")
                    if updated_at and (stats["last_activity"] is None or updated_at > stats["last_activity"]):
                        stats["last_activity"] = updated_at
                
                stats["modes_used"] = list(stats["modes_used"])
                
            except Exception as e:
                logger.error(f"Failed to get session stats: {e}")
        
        return stats
    
    def clear_cache(self):
        """Clear in-memory cache"""
        self.session_cache.clear()
        logger.info("Chat session cache cleared")

# Global chat memory manager instance
chat_memory_manager = ChatMemoryManager()
