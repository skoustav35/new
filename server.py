"""
SarkarGPT - Main FastAPI Server
Production-grade multi-tab AI platform with secure API key management
"""
from fastapi import FastAPI, HTTPException, Depends, Header, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr
from typing import Optional, List, Dict, Any
import os
import jwt
import httpx
import asyncio
from datetime import datetime, timedelta
from passlib.context import CryptContext
from motor.motor_asyncio import AsyncIOMotorClient

# Import our engines and key manager
from hybrid_core import HybridCore, Field
from codesmith_engine import CodeSmithEngine
from trading_engine import TradingEngine
from key_manager import get_key_manager

# Initialize FastAPI
app = FastAPI(title="SarkarGPT API", version="1.0.0")

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Database Setup
MONGODB_URL = os.getenv("MONGODB_URL", "mongodb://localhost:27017")
client = AsyncIOMotorClient(MONGODB_URL)
db = client.sarkargpt

# Security
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
SECRET_KEY = os.getenv("JWT_SECRET_KEY", "your-secret-key-change-in-production")
ALGORITHM = "HS256"

# Initialize KeyManager
key_manager = get_key_manager(MONGODB_URL)

# Initialize Engines with KeyManager
hybrid_core = HybridCore(key_manager=key_manager)
codesmith_engine = CodeSmithEngine()
trading_engine = TradingEngine()

# Pydantic Models
class UserRegister(BaseModel):
    email: EmailStr
    password: str
    name: Optional[str] = None

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: Dict[str, Any]

class SearchRequest(BaseModel):
    query: str
    use_verification: bool = True

class CodingRequest(BaseModel):
    prompt: str
    action: str = "generate"  # generate, explain, optimize, debug
    code: Optional[str] = None
    error: Optional[str] = None

class EDURequest(BaseModel):
    prompt: str
    action: str = "generate"  # generate, quiz, notes

class TradingRequest(BaseModel):
    prompt: str
    action: str = "analyze"  # analyze, indicators, strategy, portfolio
    symbol: Optional[str] = None
    timeframe: Optional[str] = "1D"
    indicators: Optional[List[str]] = None
    holdings: Optional[List[Dict]] = None

class CreativeRequest(BaseModel):
    prompt: str
    style: Optional[str] = "realistic"

class APIKeyRequest(BaseModel):
    key_name: str
    api_key: str
    description: Optional[str] = ""

# Helper Functions
def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    """Create JWT access token"""
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(hours=24))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def verify_token(token: str) -> Dict:
    """Verify JWT token"""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

async def get_current_user(authorization: Optional[str] = Header(None)):
    """Dependency to get current user from token"""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    token = authorization.split(" ")[1]
    payload = verify_token(token)
    
    user = await db.users.find_one({"_id": payload["user_id"]})
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    
    return user

async def check_credits(user: Dict, required: int = 1):
    """Check if user has enough credits"""
    if user["credits"] < required:
        raise HTTPException(status_code=402, detail="Insufficient credits")
    return True

async def deduct_credits(user_id: str, amount: int):
    """Deduct credits from user account"""
    await db.users.update_one(
        {"_id": user_id},
        {"$inc": {"credits": -amount}}
    )

async def call_llm_with_timeout(provider: str, model: str, prompt: str, max_tokens: int = 2000, timeout: int = 60):
    """Call LLM with timeout wrapper"""
    try:
        return await asyncio.wait_for(
            hybrid_core.call_llm(provider, model, prompt, max_tokens),
            timeout=timeout
        )
    except asyncio.TimeoutError:
        return "[TIMEOUT] The request took too long. Please try a simpler query."
    except Exception as e:
        return f"[ERROR] {str(e)}"

# Authentication Routes
@app.post("/api/auth/register", response_model=TokenResponse)
async def register(user_data: UserRegister):
    """Register a new user"""
    # Check if user exists
    existing = await db.users.find_one({"email": user_data.email})
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    # Create user
    hashed_password = pwd_context.hash(user_data.password)
    user = {
        "email": user_data.email,
        "hashed_password": hashed_password,
        "name": user_data.name or user_data.email.split("@")[0],
        "role": "user",
        "credits": 10,  # Welcome credits
        "subscriptions": [],
        "created_at": datetime.utcnow()
    }
    
    result = await db.users.insert_one(user)
    user["_id"] = str(result.inserted_id)
    
    # Create token
    token = create_access_token({"user_id": user["_id"], "email": user["email"]})
    
    return {
        "access_token": token,
        "user": {
            "id": user["_id"],
            "email": user["email"],
            "name": user["name"],
            "role": user["role"],
            "credits": user["credits"]
        }
    }

@app.post("/api/auth/login", response_model=TokenResponse)
async def login(credentials: UserLogin):
    """Login user"""
    user = await db.users.find_one({"email": credentials.email})
    if not user or not pwd_context.verify(credentials.password, user["hashed_password"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    token = create_access_token({"user_id": str(user["_id"]), "email": user["email"]})
    
    return {
        "access_token": token,
        "user": {
            "id": str(user["_id"]),
            "email": user["email"],
            "name": user.get("name", "User"),
            "role": user["role"],
            "credits": user["credits"]
        }
    }

@app.get("/api/auth/google")
async def google_auth():
    """Google OAuth - handled by Emergent"""
    # This endpoint is managed by emergentintegrations
    return {"message": "Use Emergent Google OAuth flow"}

@app.get("/api/users/me")
async def get_current_user_info(user: Dict = Depends(get_current_user)):
    """Get current user information"""
    return {
        "id": str(user["_id"]),
        "email": user["email"],
        "name": user.get("name", "User"),
        "role": user["role"],
        "credits": user["credits"],
        "subscriptions": user.get("subscriptions", [])
    }

# Search Route (V-I/X Tab)
@app.post("/api/search")
async def search(request: SearchRequest, user: Dict = Depends(get_current_user)):
    """Advanced hybrid search with multi-source verification"""
    await check_credits(user, 1)
    
    # Detect field
    field = await hybrid_core.field_detector.detect(request.query)
    
    # If it's a search query, use external search APIs
    if field == Field.SEARCH:
        search_results = []
        
        # Try Brave Search
        brave_key = await key_manager.get_key("BRAVE_API_KEY")
        if brave_key:
            try:
                async with httpx.AsyncClient() as client:
                    response = await client.get(
                        "https://api.search.brave.com/res/v1/web/search",
                        headers={"X-Subscription-Token": brave_key},
                        params={"q": request.query}
                    )
                    if response.status_code == 200:
                        data = response.json()
                        search_results.append({
                            "source": "Brave",
                            "results": data.get("web", {}).get("results", [])[:3]
                        })
            except:
                pass
        
        # Try Google (Serper)
        serper_key = await key_manager.get_key("SERPER_API_KEY")
        if serper_key:
            try:
                async with httpx.AsyncClient() as client:
                    response = await client.post(
                        "https://google.serper.dev/search",
                        headers={"X-API-KEY": serper_key},
                        json={"q": request.query}
                    )
                    if response.status_code == 200:
                        data = response.json()
                        search_results.append({
                            "source": "Google",
                            "results": data.get("organic", [])[:3]
                        })
            except:
                pass
        
        await deduct_credits(str(user["_id"]), 1)
        return {"results": search_results, "field": field.value}
    
    # Otherwise, use hybrid orchestration
    result = await hybrid_core.orchestrate(request.query, field, request.use_verification)
    await deduct_credits(str(user["_id"]), 1)
    
    return result

# Coding Supreme Tab Routes
@app.post("/api/coding/generate")
async def coding_generate(request: CodingRequest, user: Dict = Depends(get_current_user)):
    """Generate code using enhanced CodeSmith engine"""
    await check_credits(user, 2)
    
    if request.action == "generate":
        result = await codesmith_engine.generate_project(request.prompt)
        await deduct_credits(str(user["_id"]), 2)
        return result
    
    elif request.action == "explain":
        if not request.code:
            raise HTTPException(status_code=400, detail="Code required for explanation")
        explanation = await codesmith_engine.explain_code(request.code)
        await deduct_credits(str(user["_id"]), 1)
        return {"explanation": explanation}
    
    elif request.action == "optimize":
        if not request.code:
            raise HTTPException(status_code=400, detail="Code required for optimization")
        result = await codesmith_engine.optimize_code(request.code)
        await deduct_credits(str(user["_id"]), 1)
        return result
    
    elif request.action == "debug":
        if not request.code:
            raise HTTPException(status_code=400, detail="Code required for debugging")
        result = await codesmith_engine.debug_code(request.code, request.error or "")
        await deduct_credits(str(user["_id"]), 1)
        return result
    
    else:
        raise HTTPException(status_code=400, detail="Invalid action")

# EDU Supreme Tab Routes
@app.post("/api/edu/generate")
async def edu_generate(request: EDURequest, user: Dict = Depends(get_current_user)):
    """Generate educational content"""
    await check_credits(user, 1)
    
    if request.action == "generate":
        # General educational content
        response = await hybrid_core.generate_with_context(
            query=request.prompt,
            context="Educational content generation",
            field=Field.EDUCATION
        )
    elif request.action == "quiz":
        # Generate quiz
        quiz_prompt = f"Create a quiz with 5 multiple-choice questions about: {request.prompt}"
        response = await hybrid_core.generate_with_context(
            query=quiz_prompt,
            context="Quiz generation",
            field=Field.EDUCATION
        )
    elif request.action == "notes":
        # Generate study notes
        notes_prompt = f"Create comprehensive study notes about: {request.prompt}"
        response = await hybrid_core.generate_with_context(
            query=notes_prompt,
            context="Study notes generation",
            field=Field.EDUCATION
        )
    else:
        raise HTTPException(status_code=400, detail="Invalid action")
    
    await deduct_credits(str(user["_id"]), 1)
    return {"content": response}

# Trading Supreme Tab Routes
@app.post("/api/trading/analyze")
async def trading_analyze(request: TradingRequest, user: Dict = Depends(get_current_user)):
    """Trading analysis and insights"""
    await check_credits(user, 2)
    
    if request.action == "analyze":
        if not request.symbol:
            raise HTTPException(status_code=400, detail="Symbol required for analysis")
        result = await trading_engine.analyze_market(request.symbol, request.timeframe or "1D")
    
    elif request.action == "indicators":
        if not request.symbol or not request.indicators:
            raise HTTPException(status_code=400, detail="Symbol and indicators required")
        result = await trading_engine.calculate_indicators(request.symbol, request.indicators)
    
    elif request.action == "strategy":
        result = await trading_engine.generate_strategy(request.prompt)
    
    elif request.action == "portfolio":
        if not request.holdings:
            raise HTTPException(status_code=400, detail="Holdings required for portfolio analysis")
        result = await trading_engine.portfolio_analysis(request.holdings)
    
    else:
        raise HTTPException(status_code=400, detail="Invalid action")
    
    await deduct_credits(str(user["_id"]), 2)
    return result

# Creative Supreme Tab Routes
@app.post("/api/creative/generate")
async def creative_generate(request: CreativeRequest, user: Dict = Depends(get_current_user)):
    """Generate creative content (images, art)"""
    await check_credits(user, 3)
    
    # Use DALL-E or other image generation
    prompt = f"Generate a {request.style} image: {request.prompt}"
    
    # For now, return a placeholder response
    # In production, integrate with DALL-E or Stable Diffusion
    result = {
        "prompt": request.prompt,
        "style": request.style,
        "message": "Image generation coming soon",
        "placeholder_url": "https://via.placeholder.com/512x512?text=Generated+Image"
    }
    
    await deduct_credits(str(user["_id"]), 3)
    return result

# API Key Management Routes (Admin Only)
@app.post("/api/admin/api-keys")
async def save_api_key(request: APIKeyRequest, user: Dict = Depends(get_current_user)):
    """Save or update an API key (admin only)"""
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    
    result = await key_manager.save_key(
        request.key_name,
        request.api_key,
        request.description
    )
    
    if not result["success"]:
        raise HTTPException(status_code=500, detail=result["message"])
    
    # Clear cache to force reload
    hybrid_core._api_keys_cache.clear()
    
    return result

@app.get("/api/admin/api-keys")
async def list_api_keys(user: Dict = Depends(get_current_user)):
    """List all API keys (masked, admin only)"""
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    
    keys = await key_manager.list_keys()
    return {"keys": keys}

@app.delete("/api/admin/api-keys/{key_name}")
async def delete_api_key(key_name: str, user: Dict = Depends(get_current_user)):
    """Delete an API key (admin only)"""
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    
    result = await key_manager.delete_key(key_name)
    
    if not result["success"]:
        raise HTTPException(status_code=404, detail=result["message"])
    
    # Clear cache
    hybrid_core._api_keys_cache.clear()
    
    return result

# Admin Routes
@app.get("/api/admin/users")
async def admin_get_users(user: Dict = Depends(get_current_user)):
    """Get all users (admin only)"""
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    
    users = await db.users.find({}).to_list(100)
    return [
        {
            "id": str(u["_id"]),
            "email": u["email"],
            "name": u.get("name", "User"),
            "role": u["role"],
            "credits": u["credits"],
            "created_at": u["created_at"]
        }
        for u in users
    ]

@app.post("/api/admin/credits")
async def admin_add_credits(
    user_id: str,
    amount: int,
    user: Dict = Depends(get_current_user)
):
    """Add credits to a user (admin only)"""
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    
    await db.users.update_one(
        {"_id": user_id},
        {"$inc": {"credits": amount}}
    )
    
    return {"message": f"Added {amount} credits to user {user_id}"}

@app.post("/api/admin/role")
async def admin_change_role(
    user_id: str,
    new_role: str,
    user: Dict = Depends(get_current_user)
):
    """Change user role (admin only)"""
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    
    if new_role not in ["user", "admin"]:
        raise HTTPException(status_code=400, detail="Invalid role")
    
    await db.users.update_one(
        {"_id": user_id},
        {"$set": {"role": new_role}}
    )
    
    return {"message": f"Changed role to {new_role} for user {user_id}"}

# Stripe Routes (placeholder)
@app.post("/api/stripe/create-checkout-session")
async def create_checkout_session(user: Dict = Depends(get_current_user)):
    """Create Stripe checkout session"""
    # Implement Stripe integration
    return {"message": "Stripe integration coming soon"}

@app.post("/api/stripe/webhook")
async def stripe_webhook(request: Request):
    """Handle Stripe webhooks"""
    # Implement Stripe webhook handling
    return {"message": "Webhook received"}

# Health Check
@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "service": "SarkarGPT API"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)