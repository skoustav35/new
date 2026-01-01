"""
SarkarGPT Phase-2 Main Server
Enterprise-Scale Autonomous AI Platform with OpenRouter Integration
Complete implementation according to System Canvas specifications
"""
import os
import json
import asyncio
import logging
from datetime import datetime
from typing import Dict, List, Optional, Any
from fastapi import FastAPI, HTTPException, status, Depends, Request, BackgroundTasks
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
import uvicorn
from contextlib import asynccontextmanager

# Import Phase-2 Core Components
from core import (
    ir_engine, memory_engine, canvas_renderer,
    openrouter_client, native_model,
    IRMode, IRRequest, IRResponse,
    smart_model_registry
)

# Import supporting modules
from auth import auth_manager, User, UserRole
from credits import credit_manager, Tier, TransactionType
from payments import payment_processor, PaymentProvider
from admin import admin_dashboard, AdminAction
from admin.model_admin import model_admin_panel

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Security
security = HTTPBearer()

# Request/Response Models
class ChatRequest(BaseModel):
    message: str
    mode: str = "auto"  # auto, flash, deep, hyper_auto, hyper_pro, free
    context: Optional[Dict[str, Any]] = None
    max_tokens: Optional[int] = None
    temperature: Optional[float] = None

class ChatResponse(BaseModel):
    content: str
    mode: str
    confidence_score: float
    processing_time: float
    models_used: List[str]
    sources_used: List[str]
    credit_cost: int
    metadata: Dict[str, Any]
    canvas_data: Optional[Dict[str, Any]] = None

class CanvasRequest(BaseModel):
    content: str
    confidence_score: Optional[float] = None

class MemoryRequest(BaseModel):
    action: str  # store, retrieve, search, clear
    memory_type: Optional[str] = None
    content: Optional[Dict[str, Any]] = None
    query: Optional[str] = None
    tags: Optional[List[str]] = None

# Dependency functions
async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> User:
    """Get current authenticated user"""
    try:
        payload = auth_manager.verify_token(credentials.credentials)
        user_id = payload.get("sub")
        user = auth_manager.get_user_by_id(user_id)
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found"
            )
        
        return user
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication"
        )

async def get_admin_user(current_user: User = Depends(get_current_user)) -> User:
    """Get current admin user"""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    return current_user

# Application lifecycle
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown"""
    logger.info("🚀 SarkarGPT Phase-2 Server Starting Up...")
    
    # Initialize Phase-2 systems
    try:
        # Test OpenRouter connection
        if openrouter_client.is_configured():
            models = await openrouter_client.get_available_models()
            logger.info(f"✅ OpenRouter connected with {len(models)} models")
        else:
            logger.warning("⚠️ OpenRouter not configured - using fallback mode")
        
        # Test Native model
        await native_model.force_health_check()
        if native_model.is_healthy():
            logger.info("✅ Native model operational")
        else:
            logger.warning("⚠️ Native model unavailable - using fallback")
        
        # Test IR Engine
        mode_info = ir_engine.get_mode_info()
        logger.info(f"✅ IR Engine initialized with {len(mode_info)} modes")
        
        # Test Memory Engine
        memory_stats = memory_engine.get_memory_stats()
        logger.info(f"✅ Memory Engine initialized - {memory_stats['total_memories']} memories")
        
        # Test Canvas Renderer
        css = canvas_renderer.get_animation_css()
        logger.info("✅ Canvas Renderer initialized")
        
        logger.info("🎯 SarkarGPT Phase-2 Server Ready!")
        
    except Exception as e:
        logger.error(f"❌ Failed to initialize systems: {e}")
        raise
    
    yield
    
    logger.info("🛑 SarkarGPT Phase-2 Server Shutting Down...")

# Create FastAPI app
app = FastAPI(
    title="SarkarGPT Phase-2 API",
    description="Enterprise-Scale Autonomous AI Platform with OpenRouter Integration",
    version="2.0.0",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Health check
@app.get("/health")
async def health_check():
    """System health check"""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "version": "2.0.0",
        "services": {
            "ir_engine": "operational",
            "memory_engine": "operational",
            "canvas_renderer": "operational",
            "openrouter": "configured" if openrouter_client.is_configured() else "not_configured",
            "native_model": "healthy" if native_model.is_healthy() else "unhealthy",
            "auth": "operational",
            "credits": "operational",
            "payments": "operational",
            "admin": "operational"
        }
    }

# Authentication endpoints
@app.post("/auth/login")
async def login(request: Request):
    """User login"""
    data = await request.json()
    email = data.get("email")
    password = data.get("password")
    
    if not email or not password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email and password required"
        )
    
    try:
        user = auth_manager.authenticate_email(email, password)
        session = auth_manager.create_session(
            user,
            ip_address=request.client.host,
            user_agent=request.headers.get("user-agent")
        )
        
        return {
            "user": user.dict(),
            "session": {
                "session_id": session.session_id,
                "access_token": session.access_token,
                "refresh_token": session.refresh_token,
                "expires_in": 1800
            }
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e)
        )

@app.post("/auth/register")
async def register(request: Request):
    """User registration"""
    data = await request.json()
    email = data.get("email")
    password = data.get("password")
    name = data.get("name")
    
    if not all([email, password, name]):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email, password, and name required"
        )
    
    try:
        user = auth_manager.register_email(email, password, name)
        
        # Initialize user credits
        credit_manager.initialize_user_balance(user.id, Tier.FREE)
        
        return {
            "user": user.dict(),
            "message": "Registration successful"
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )

# Main Chat/IR Endpoint
@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, current_user: User = Depends(get_current_user)):
    """Main chat endpoint with IR Engine processing"""
    try:
        # Auto-detect mode if requested
        if request.mode == "auto":
            mode = await _auto_detect_mode(request.message, current_user.tier)
        else:
            mode = IRMode(request.mode)
        
        # Inject memory context
        context_injection = await memory_engine.inject_context_into_request(
            user_id=current_user.id,
            current_query=request.message
        )
        
        # Create IR request
        ir_request = IRRequest(
            query=request.message,
            mode=mode,
            user_id=current_user.id,
            context={**context_injection, **(request.context or {})},
            max_tokens=request.max_tokens,
            temperature=request.temperature
        )
        
        # Process through IR Engine
        ir_response = await ir_engine.process_request(ir_request)
        
        # Store conversation in memory
        await memory_engine.store_conversation_context(
            user_id=current_user.id,
            query=request.message,
            response=ir_response.content,
            mode=mode.value,
            metadata={
                "confidence": ir_response.confidence_score,
                "models_used": ir_response.models_used,
                "credit_cost": ir_response.credit_cost
            }
        )
        
        # Render to canvas
        canvas_page = canvas_renderer.render_content(
            content=ir_response.content,
            confidence_score=ir_response.confidence_score
        )
        
        return ChatResponse(
            content=ir_response.content,
            mode=ir_response.mode.value,
            confidence_score=ir_response.confidence_score,
            processing_time=ir_response.processing_time,
            models_used=ir_response.models_used,
            sources_used=ir_response.sources_used,
            credit_cost=ir_response.credit_cost,
            metadata=ir_response.metadata,
            canvas_data=canvas_renderer.render_to_json(canvas_page)
        )
        
    except Exception as e:
        logger.error(f"Chat processing error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

# Canvas Renderer Endpoint
@app.post("/api/canvas/render")
async def render_canvas(request: CanvasRequest, current_user: User = Depends(get_current_user)):
    """Render content to canvas blocks"""
    try:
        canvas_page = canvas_renderer.render_content(
            content=request.content,
            confidence_score=request.confidence_score
        )
        
        return {
            "canvas_page": canvas_page.dict(),
            "html": canvas_renderer.render_to_html(canvas_page),
            "css": canvas_renderer.get_animation_css()
        }
        
    except Exception as e:
        logger.error(f"Canvas rendering error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

# Memory Management Endpoints
@app.post("/api/memory")
async def manage_memory(request: MemoryRequest, current_user: User = Depends(get_current_user)):
    """Memory management endpoint"""
    try:
        if request.action == "store":
            if not request.content or not request.memory_type:
                raise ValueError("Content and memory_type required for store action")
            
            memory_id = await memory_engine.store_memory(
                user_id=current_user.id,
                memory_type=request.memory_type,
                content=request.content,
                tags=request.tags
            )
            
            return {"memory_id": memory_id, "status": "stored"}
        
        elif request.action == "retrieve":
            memories = await memory_engine.retrieve_memories(
                user_id=current_user.id,
                memory_type=request.memory_type,
                limit=10
            )
            
            return {
                "memories": [memory.dict() for memory in memories],
                "total_count": len(memories)
            }
        
        elif request.action == "search":
            if not request.query:
                raise ValueError("Query required for search action")
            
            from core.memory_engine import MemoryQuery
            memory_query = MemoryQuery(
                user_id=current_user.id,
                query=request.query,
                limit=10
            )
            
            search_result = await memory_engine.search_memories(memory_query)
            
            return {
                "items": [item.dict() for item in search_result.items],
                "total_count": search_result.total_count,
                "context_summary": search_result.context_summary,
                "relevance_score": search_result.relevance_score
            }
        
        elif request.action == "clear":
            await memory_engine.clear_user_memories(
                user_id=current_user.id,
                memory_type=request.memory_type
            )
            
            return {"status": "cleared"}
        
        else:
            raise ValueError(f"Unsupported action: {request.action}")
        
    except Exception as e:
        logger.error(f"Memory management error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

# IR Mode Information
@app.get("/api/ir/modes")
async def get_ir_modes(current_user: User = Depends(get_current_user)):
    """Get available IR modes and configurations"""
    try:
        mode_info = ir_engine.get_mode_info()
        
        # Filter modes based on user tier
        user_tier = current_user.tier
        available_modes = []
        
        for mode, config in mode_info.items():
            if mode == "hyper_pro" and user_tier not in [Tier.PRO, Tier.ENTERPRISE]:
                continue
            available_modes.append({
                "mode": mode,
                "credit_cost": config["credit_cost"],
                "timeout": config["timeout"],
                "max_tokens": config["max_tokens"],
                "use_native": config["use_native"],
                "use_search": config["use_search"],
                "parallel_models": config["parallel_models"]
            })
        
        return {"modes": available_modes}
        
    except Exception as e:
        logger.error(f"Get IR modes error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

# OpenRouter Model Management (Admin Only)
@app.get("/admin/models")
async def get_openrouter_models(admin_user: User = Depends(get_admin_user)):
    """Get available OpenRouter models"""
    try:
        models = await openrouter_client.get_available_models()
        usage_stats = openrouter_client.get_usage_stats()
        
        return {
            "models": [model.dict() for model in models],
            "usage_stats": usage_stats,
            "configured": openrouter_client.is_configured()
        }
        
    except Exception as e:
        logger.error(f"Get models error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.post("/admin/models/update-key")
async def update_openrouter_key(request: Dict[str, str], admin_user: User = Depends(get_admin_user)):
    """Update OpenRouter API key"""
    try:
        api_key = request.get("api_key")
        if not api_key:
            raise ValueError("API key required")
        
        openrouter_client.update_api_key(api_key)
        
        return {"status": "updated", "configured": openrouter_client.is_configured()}
        
    except Exception as e:
        logger.error(f"Update API key error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

# Native Model Management (Admin Only)
@app.get("/admin/native-model")
async def get_native_model_status(admin_user: User = Depends(get_admin_user)):
    """Get native model status and statistics"""
    try:
        await native_model.force_health_check()
        
        return {
            "healthy": native_model.is_healthy(),
            "last_health_check": native_model.last_health_check.isoformat() if native_model.last_health_check else None,
            "usage_stats": native_model.get_usage_stats(),
            "config": {
                "model_name": native_model.config.model_name,
                "context_length": native_model.config.context_length,
                "max_tokens": native_model.config.max_tokens,
                "endpoint_url": native_model.config.endpoint_url
            }
        }
        
    except Exception as e:
        logger.error(f"Get native model status error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

# System Statistics (Admin Only)
@app.get("/admin/stats")
async def get_system_stats(admin_user: User = Depends(get_admin_user)):
    """Get comprehensive system statistics"""
    try:
        # Core system stats
        ir_stats = ir_engine.get_mode_info()
        memory_stats = memory_engine.get_memory_stats()
        openrouter_stats = openrouter_client.get_usage_stats()
        native_stats = native_model.get_usage_stats()
        
        # User and credit stats
        user_stats = auth_manager.get_user_stats()
        credit_stats = credit_manager.get_system_stats()
        
        return {
            "ir_engine": ir_stats,
            "memory_engine": memory_stats,
            "openrouter": openrouter_stats,
            "native_model": native_stats,
            "users": user_stats,
            "credits": credit_stats,
            "timestamp": datetime.utcnow().isoformat()
        }
        
    except Exception as e:
        logger.error(f"Get system stats error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

# Credits endpoints
@app.get("/api/credits/balance")
async def get_credit_balance(current_user: User = Depends(get_current_user)):
    """Get user's credit balance"""
    try:
        balance = credit_manager.get_user_balance(current_user.id)
        return {
            "balance": balance,
            "tier": current_user.tier.value,
            "user_id": current_user.id
        }
    except Exception as e:
        logger.error(f"Get credit balance error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

# Model Registry Admin Endpoints
@app.get("/admin/model-registry")
async def get_model_registry_overview(admin_user: User = Depends(get_admin_user)):
    """Get complete model registry overview"""
    try:
        return await model_admin_panel.get_model_registry_overview(admin_user.id)
    except Exception as e:
        logger.error(f"Get model registry overview error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.post("/admin/model-registry/models")
async def register_new_model(request: dict, admin_user: User = Depends(get_admin_user)):
    """Register a new model in the registry"""
    try:
        from admin.model_admin import ModelRegistrationRequest
        model_request = ModelRegistrationRequest(**request)
        model = await model_admin_panel.register_new_model(model_request, admin_user.id)
        return {"message": "Model registered successfully", "model": model.dict()}
    except Exception as e:
        logger.error(f"Register model error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.put("/admin/model-registry/models/{model_id}")
async def update_model_config(model_id: str, request: dict, admin_user: User = Depends(get_admin_user)):
    """Update existing model configuration"""
    try:
        model = await model_admin_panel.update_model_config(model_id, request, admin_user.id)
        return {"message": "Model updated successfully", "model": model.dict()}
    except Exception as e:
        logger.error(f"Update model error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.delete("/admin/model-registry/models/{model_id}")
async def delete_model(model_id: str, admin_user: User = Depends(get_admin_user)):
    """Delete model from registry"""
    try:
        success = await model_admin_panel.delete_model(model_id, admin_user.id)
        return {"message": "Model deleted successfully"}
    except Exception as e:
        logger.error(f"Delete model error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.post("/admin/model-registry/aliases")
async def create_logical_alias(request: dict, admin_user: User = Depends(get_admin_user)):
    """Create new logical alias"""
    try:
        from admin.model_admin import AliasCreationRequest
        alias_request = AliasCreationRequest(**request)
        alias = await model_admin_panel.create_logical_alias(alias_request, admin_user.id)
        return {"message": "Alias created successfully", "alias": alias.dict()}
    except Exception as e:
        logger.error(f"Create alias error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.put("/admin/model-registry/aliases/{alias_name}")
async def update_logical_alias(alias_name: str, request: dict, admin_user: User = Depends(get_admin_user)):
    """Update logical alias configuration"""
    try:
        alias = await model_admin_panel.update_logical_alias(alias_name, request, admin_user.id)
        return {"message": "Alias updated successfully", "alias": alias.dict()}
    except Exception as e:
        logger.error(f"Update alias error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.delete("/admin/model-registry/aliases/{alias_name}")
async def delete_logical_alias(alias_name: str, admin_user: User = Depends(get_admin_user)):
    """Delete logical alias"""
    try:
        success = await model_admin_panel.delete_logical_alias(alias_name, admin_user.id)
        return {"message": "Alias deleted successfully"}
    except Exception as e:
        logger.error(f"Delete alias error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.post("/admin/model-registry/api-keys")
async def add_api_key(request: dict, admin_user: User = Depends(get_admin_user)):
    """Add new API key"""
    try:
        from admin.model_admin import APIKeyRequest
        key_request = APIKeyRequest(**request)
        api_key = await model_admin_panel.add_api_key(key_request, admin_user.id)
        return {"message": "API key added successfully", "key": api_key.dict()}
    except Exception as e:
        logger.error(f"Add API key error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.post("/admin/model-registry/health-check")
async def run_full_health_check(admin_user: User = Depends(get_admin_user)):
    """Run health check on all models"""
    try:
        results = await model_admin_panel.run_full_health_check(admin_user.id)
        return results
    except Exception as e:
        logger.error(f"Health check error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.get("/admin/model-registry/ir-modes/{ir_mode}")
async def get_ir_mode_models(ir_mode: str, admin_user: User = Depends(get_admin_user)):
    """Get models configured for specific IR mode"""
    try:
        models = await model_admin_panel.get_ir_mode_models(ir_mode, admin_user.id)
        return {"ir_mode": ir_mode, "models": models}
    except Exception as e:
        logger.error(f"Get IR mode models error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.put("/admin/model-registry/aliases/{alias_name}/switch")
async def switch_alias_model(alias_name: str, request: dict, admin_user: User = Depends(get_admin_user)):
    """Switch primary model for alias (hot-swap)"""
    try:
        new_primary_model_id = request.get("new_primary_model_id")
        if not new_primary_model_id:
            raise HTTPException(status_code=400, detail="new_primary_model_id required")
        
        alias = await model_admin_panel.switch_alias_model(alias_name, new_primary_model_id, admin_user.id)
        return {"message": "Alias model switched successfully", "alias": alias.dict()}
    except Exception as e:
        logger.error(f"Switch alias model error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.get("/admin/model-registry/export")
async def export_registry_config(admin_user: User = Depends(get_admin_user)):
    """Export complete registry configuration"""
    try:
        config = await model_admin_panel.export_registry_config(admin_user.id)
        return config
    except Exception as e:
        logger.error(f"Export config error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.post("/admin/model-registry/import")
async def import_registry_config(request: dict, admin_user: User = Depends(get_admin_user)):
    """Import registry configuration"""
    try:
        success = await model_admin_panel.import_registry_config(request, admin_user.id)
        return {"message": "Configuration imported successfully", "success": success}
    except Exception as e:
        logger.error(f"Import config error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

# Start server
if __name__ == "__main__":
    uvicorn.run(
        "sarkargpt_server:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )
            limit=limit,
            offset=offset
        )
        
        return {
            "transactions": [txn.dict() for txn in transactions],
            "total": len(transactions)
        }
        
    except Exception as e:
        logger.error(f"Get transactions error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

# Helper functions
async def _auto_detect_mode(query: str, user_tier: str) -> IRMode:
    """Auto-detect appropriate IR mode based on query and user tier"""
    query_lower = query.lower()
    
    # Simple heuristics for mode selection
    if any(word in query_lower for word in ["quick", "fast", "simple", "what is"]):
        return IRMode.FLASH
    elif any(word in query_lower for word in ["analyze", "explain", "detailed", "how does"]):
        return IRMode.DEEP
    elif any(word in query_lower for word in ["research", "comprehensive", "in-depth", "expert"]):
        if user_tier in [Tier.PRO, Tier.ENTERPRISE]:
            return IRMode.HYPER_PRO
        else:
            return IRMode.HYPER_AUTO
    elif any(word in query_lower for word in ["compare", "verify", "fact-check", "accuracy"]):
        return IRMode.HYPER_AUTO
    else:
        # Default based on user tier
        if user_tier == Tier.FREE:
            return IRMode.FLASH
        elif user_tier == Tier.PRO:
            return IRMode.DEEP
        else:
            return IRMode.HYPER_AUTO

# Root endpoint
@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "message": "SarkarGPT Phase-2 API - Enterprise-Scale Autonomous AI Platform",
        "version": "2.0.0",
        "status": "operational",
        "features": [
            "OpenRouter Integration",
            "Native Model Synthesis",
            "Tiered IR Modes",
            "Memory Engine",
            "Canvas Renderer",
            "Credit System",
            "Admin Governance"
        ],
        "endpoints": {
            "health": "/health",
            "auth": "/auth/*",
            "chat": "/api/chat",
            "canvas": "/api/canvas/*",
            "memory": "/api/memory",
            "ir_modes": "/api/ir/modes",
            "credits": "/api/credits/*",
            "admin": "/admin/*"
        }
    }

# Error handlers
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """HTTP exception handler"""
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": True,
            "message": exc.detail,
            "status_code": exc.status_code,
            "timestamp": datetime.utcnow().isoformat()
        }
    )

@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """General exception handler"""
    logger.error(f"Unhandled exception: {exc}")
    return JSONResponse(
        status_code=500,
        content={
            "error": True,
            "message": "Internal server error",
            "status_code": 500,
            "timestamp": datetime.utcnow().isoformat()
        }
    )

# Run server
if __name__ == "__main__":
    uvicorn.run(
        "sarkargpt_server:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )
