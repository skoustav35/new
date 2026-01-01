"""
SarkarGPT Main Server - Enterprise-Scale Autonomous AI Platform
Complete FastAPI application with all modules integrated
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

# Import all modules
from core import hybrid_orchestrator, model_registry, ModelTier
from auth import auth_manager, User, UserRole
from credits import credit_manager, Tier, RequestComplexity
from payments import payment_processor, PaymentProvider
from supreme import multi_agent_system, search_supreme, ProjectType
from admin import admin_dashboard, AdminAction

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
    mode: str = "standard"
    context: Optional[Dict[str, Any]] = None

class ChatResponse(BaseModel):
    response: str
    confidence: float
    processing_time: float
    models_used: List[str]
    metadata: Dict[str, Any]

class SearchRequest(BaseModel):
    query: str
    mode: str = "standard"
    max_results: int = 10

class ProjectCreateRequest(BaseModel):
    name: str
    description: str
    project_type: ProjectType = ProjectType.WEB_APP
    requirements: str

class CreditPurchaseRequest(BaseModel):
    package_id: str
    payment_method: PaymentProvider

class SubscriptionRequest(BaseModel):
    plan_id: str
    payment_method: PaymentProvider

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
    logger.info("🚀 SarkarGPT Server Starting Up...")
    
    # Initialize system components
    try:
        # Test core systems
        await hybrid_orchestrator.process_request(
            "System initialization test",
            ModelTier.FREE,
            "minimal"
        )
        logger.info("✅ Hybrid Orchestrator initialized")
        
        # Test model registry
        model_stats = model_registry.get_model_stats()
        logger.info(f"✅ Model Registry initialized with {len(model_stats)} models")
        
        # Test credit system
        system_stats = credit_manager.get_system_stats()
        logger.info(f"✅ Credit System initialized - {system_stats['total_users']} users")
        
        logger.info("🎯 SarkarGPT Server Ready!")
        
    except Exception as e:
        logger.error(f"❌ Failed to initialize systems: {e}")
        raise
    
    yield
    
    logger.info("🛑 SarkarGPT Server Shutting Down...")

# Create FastAPI app
app = FastAPI(
    title="SarkarGPT API",
    description="Enterprise-Scale Autonomous AI Platform",
    version="1.0.0",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3001", "http://127.0.0.1:3001"],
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
        "version": "1.0.0",
        "services": {
            "core": "operational",
            "auth": "operational", 
            "credits": "operational",
            "payments": "operational",
            "supreme": "operational",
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
                "expires_in": 1800  # 30 minutes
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

@app.post("/auth/oauth/google")
async def google_oauth(request: Request):
    """Google OAuth callback"""
    data = await request.json()
    code = data.get("code")
    
    if not code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Authorization code required"
        )
    
    try:
        user = await auth_manager.authenticate_google(code)
        
        # Initialize user credits if new
        if user.id not in credit_manager.user_balances:
            credit_manager.initialize_user_balance(user.id, Tier.FREE)
        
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
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )

@app.post("/auth/oauth/github")
async def github_oauth(request: Request):
    """GitHub OAuth callback"""
    data = await request.json()
    code = data.get("code")
    
    if not code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Authorization code required"
        )
    
    try:
        user = await auth_manager.authenticate_github(code)
        
        # Initialize user credits if new
        if user.id not in credit_manager.user_balances:
            credit_manager.initialize_user_balance(user.id, Tier.FREE)
        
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
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )

# Chat/Generation endpoints
@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, current_user: User = Depends(get_current_user)):
    """Main chat endpoint with hybrid orchestration"""
    try:
        # Determine user tier
        user_tier = ModelTier.FREE
        if current_user.tier == "pro":
            user_tier = ModelTier.PRO
        elif current_user.tier == "enterprise":
            user_tier = ModelTier.ENTERPRISE
        
        # Process request through hybrid orchestrator
        response = await hybrid_orchestrator.process_request(
            query=request.message,
            user_tier=user_tier,
            verification_mode=request.mode,
            context=request.context
        )
        
        return ChatResponse(
            response=response.get("content", ""),
            confidence=response.get("confidence", 0.0),
            processing_time=response.get("processing_time", 0.0),
            models_used=response.get("models_used", []),
            metadata=response
        )
        
    except Exception as e:
        logger.error(f"Chat error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

# Search endpoints
@app.post("/api/search")
async def search(request: SearchRequest, current_user: User = Depends(get_current_user)):
    """Search Supreme endpoint"""
    try:
        from supreme.search_supreme import SearchQuery, SearchMode
        
        # Determine user tier
        user_tier = Tier.FREE
        if current_user.tier == "pro":
            user_tier = Tier.PRO
        elif current_user.tier == "enterprise":
            user_tier = Tier.ENTERPRISE
        
        # Create search query
        search_query = SearchQuery(
            query=request.query,
            mode=SearchMode(request.mode),
            user_id=current_user.id,
            user_tier=user_tier,
            max_results=request.max_results
        )
        
        # Execute search
        response = await search_supreme.search(search_query)
        
        return response.dict()
        
    except Exception as e:
        logger.error(f"Search error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

# Coding Supreme endpoints
@app.post("/api/coding/create-project")
async def create_project(request: ProjectCreateRequest, current_user: User = Depends(get_current_user)):
    """Create new coding project"""
    try:
        project = await multi_agent_system.create_project(
            user_id=current_user.id,
            requirements=request.requirements,
            project_type=request.project_type
        )
        
        return project.dict()
        
    except Exception as e:
        logger.error(f"Project creation error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.post("/api/coding/execute-project/{project_id}")
async def execute_project(project_id: str, current_user: User = Depends(get_current_user)):
    """Execute coding project"""
    try:
        # Determine user tier
        user_tier = Tier.FREE
        if current_user.tier == "pro":
            user_tier = Tier.PRO
        elif current_user.tier == "enterprise":
            user_tier = Tier.ENTERPRISE
        
        result = await multi_agent_system.execute_project(
            project_id=project_id,
            user_id=current_user.id,
            user_tier=user_tier
        )
        
        return result
        
    except Exception as e:
        logger.error(f"Project execution error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.get("/api/coding/projects")
async def get_user_projects(current_user: User = Depends(get_current_user)):
    """Get user's coding projects"""
    try:
        projects = multi_agent_system.get_user_projects(current_user.id)
        return [project.dict() for project in projects]
        
    except Exception as e:
        logger.error(f"Get projects error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.get("/api/coding/project/{project_id}/files")
async def get_project_files(project_id: str, current_user: User = Depends(get_current_user)):
    """Get project files"""
    try:
        files = multi_agent_system.get_project_files(project_id, current_user.id)
        return [file.dict() for file in files]
        
    except Exception as e:
        logger.error(f"Get project files error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.get("/api/coding/project/{project_id}/download")
async def download_project(project_id: str, current_user: User = Depends(get_current_user)):
    """Download project as ZIP"""
    try:
        zip_data = multi_agent_system.download_project(project_id, current_user.id)
        
        if not zip_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Project not found"
            )
        
        return StreamingResponse(
            iter([zip_data]),
            media_type="application/zip",
            headers={"Content-Disposition": f"attachment; filename=project_{project_id}.zip"}
        )
        
    except Exception as e:
        logger.error(f"Download project error: {e}")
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
            "user_id": current_user.id,
            "balance": balance,
            "tier": current_user.tier
        }
        
    except Exception as e:
        logger.error(f"Get balance error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.get("/api/credits/transactions")
async def get_credit_transactions(current_user: User = Depends(get_current_user), limit: int = 50, offset: int = 0):
    """Get user's transaction history"""
    try:
        transactions = credit_manager.get_user_transactions(
            current_user.id,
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

@app.get("/api/credits/packages")
async def get_credit_packages(current_user: User = Depends(get_current_user)):
    """Get available credit packages"""
    try:
        user_tier = Tier.FREE
        if current_user.tier == "pro":
            user_tier = Tier.PRO
        elif current_user.tier == "enterprise":
            user_tier = Tier.ENTERPRISE
        
        packages = credit_manager.get_packages(tier=user_tier)
        
        return {
            "packages": [package.dict() for package in packages]
        }
        
    except Exception as e:
        logger.error(f"Get packages error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.post("/api/credits/purchase")
async def purchase_credits(request: CreditPurchaseRequest, current_user: User = Depends(get_current_user)):
    """Purchase credits"""
    try:
        payment_intent = await payment_processor.create_payment_intent(
            user_id=current_user.id,
            package_id=request.package_id,
            provider=request.payment_method
        )
        
        return payment_intent
        
    except Exception as e:
        logger.error(f"Purchase credits error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

# Payment webhooks
@app.post("/webhooks/stripe")
async def stripe_webhook(request: Request):
    """Stripe payment webhook"""
    try:
        payload = await request.body()
        signature = request.headers.get("stripe-signature")
        
        result = await payment_processor.process_stripe_webhook(payload, signature)
        
        return {"status": "processed", "result": result}
        
    except Exception as e:
        logger.error(f"Stripe webhook error: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )

@app.post("/webhooks/razorpay")
async def razorpay_webhook(request: Request):
    """Razorpay payment webhook"""
    try:
        payload = await request.body()
        signature = request.headers.get("x-razorpay-signature")
        
        result = await payment_processor.process_razorpay_webhook(payload, signature)
        
        return {"status": "processed", "result": result}
        
    except Exception as e:
        logger.error(f"Razorpay webhook error: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )

# Admin endpoints
@app.get("/admin/stats")
async def get_admin_stats(admin_user: User = Depends(get_admin_user)):
    """Get comprehensive system statistics"""
    try:
        stats = admin_dashboard.get_system_stats(admin_user.id)
        return stats
        
    except Exception as e:
        logger.error(f"Admin stats error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.get("/admin/users")
async def get_all_users(admin_user: User = Depends(get_admin_user), limit: int = 100, offset: int = 0):
    """Get all users"""
    try:
        users = admin_dashboard.get_all_users(admin_user.id, limit, offset)
        return {"users": [user.dict() for user in users]}
        
    except Exception as e:
        logger.error(f"Admin users error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.post("/admin/users/{user_id}/grant-credits")
async def grant_user_credits(user_id: str, request: Dict[str, Any], admin_user: User = Depends(get_admin_user)):
    """Grant credits to user"""
    try:
        amount = request.get("amount")
        reason = request.get("reason", "Admin grant")
        
        success = admin_dashboard.grant_credits_to_user(admin_user.id, user_id, amount, reason)
        
        return {"success": success}
        
    except Exception as e:
        logger.error(f"Grant credits error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.get("/admin/models")
async def get_model_stats(admin_user: User = Depends(get_admin_user)):
    """Get model registry statistics"""
    try:
        stats = admin_dashboard.get_model_registry_stats(admin_user.id)
        return stats
        
    except Exception as e:
        logger.error(f"Model stats error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.get("/admin/features")
async def get_system_features(admin_user: User = Depends(get_admin_user)):
    """Get system features"""
    try:
        features = admin_dashboard.get_system_features(admin_user.id)
        return {"features": [feature.dict() for feature in features]}
        
    except Exception as e:
        logger.error(f"Features error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

# User profile endpoints
@app.get("/api/user/profile")
async def get_user_profile(current_user: User = Depends(get_current_user)):
    """Get user profile"""
    try:
        # Get additional stats
        credit_stats = credit_manager.get_transaction_stats(current_user.id)
        search_stats = search_supreme.get_search_stats(current_user.id)
        
        return {
            "user": current_user.dict(),
            "credit_stats": credit_stats,
            "search_stats": search_stats,
            "projects_count": len(multi_agent_system.get_user_projects(current_user.id))
        }
        
    except Exception as e:
        logger.error(f"Profile error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@app.put("/api/user/profile")
async def update_user_profile(request: Dict[str, Any], current_user: User = Depends(get_current_user)):
    """Update user profile"""
    try:
        # Allow only certain fields to be updated
        allowed_fields = ["name", "preferences"]
        updates = {k: v for k, v in request.items() if k in allowed_fields}
        
        user = auth_manager.update_user(current_user.id, updates)
        
        return {"user": user.dict()}
        
    except Exception as e:
        logger.error(f"Update profile error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

# Root endpoint
@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "message": "SarkarGPT API - Enterprise-Scale Autonomous AI Platform",
        "version": "1.0.0",
        "status": "operational",
        "endpoints": {
            "health": "/health",
            "auth": "/auth/*",
            "chat": "/api/chat",
            "search": "/api/search",
            "coding": "/api/coding/*",
            "credits": "/api/credits/*",
            "admin": "/admin/*",
            "profile": "/api/user/profile"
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
        "main_server:app",
        host="0.0.0.0",
        port=8001,
        reload=True,
        log_level="info"
    )
