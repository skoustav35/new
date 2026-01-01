"""
OAuth Authentication API Endpoints
Secure REST API endpoints for Google, GitHub, and Email OTP authentication
"""
from fastapi import APIRouter, HTTPException, status, Request, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from typing import Dict, Any, Optional
import logging

from .oauth_auth import oauth_service, OAuthProvider, OTPRequest, OTPVerify, OAuthCallback, Token

logger = logging.getLogger(__name__)

# Create router
router = APIRouter(prefix="/auth", tags=["authentication"])

# Security
security = HTTPBearer()

# Request/Response Models
class LoginResponse(BaseModel):
    success: bool
    user: Optional[Dict[str, Any]] = None
    tokens: Optional[Dict[str, Any]] = None
    message: str

class RefreshTokenRequest(BaseModel):
    refresh_token: str

class GoogleAuthURL(BaseModel):
    auth_url: str
    state: str

class GitHubAuthURL(BaseModel):
    auth_url: str
    state: str

# Dependency to get current user
async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Get current authenticated user"""
    try:
        user = oauth_service.get_user_by_token(credentials.credentials)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials"
            )
        return user
    except Exception as e:
        logger.error(f"Authentication error: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication failed"
        )

# Email OTP Endpoints
@router.post("/email/request-otp", response_model=LoginResponse)
async def request_otp(request: OTPRequest):
    """Request OTP for email authentication"""
    try:
        result = await oauth_service.request_otp(request.email)
        
        if result["success"]:
            return LoginResponse(
                success=True,
                message=result["message"]
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result["message"]
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Request OTP error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to send OTP"
        )

@router.post("/email/verify-otp", response_model=LoginResponse)
async def verify_otp(request: OTPVerify):
    """Verify OTP and authenticate user"""
    try:
        result = await oauth_service.verify_otp(request.email, request.otp, request.name)
        
        if result["success"]:
            return LoginResponse(
                success=True,
                user=result["user"],
                tokens=result["tokens"],
                message="Authentication successful"
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result["message"]
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Verify OTP error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Verification failed"
        )

# Google OAuth Endpoints
@router.get("/google/url", response_model=GoogleAuthURL)
async def get_google_auth_url():
    """Get Google OAuth authorization URL"""
    try:
        import secrets
        import urllib.parse
        
        # Generate state parameter for security
        state = secrets.token_urlsafe(32)
        
        # Build authorization URL
        params = {
            "client_id": oauth_service.GOOGLE_CLIENT_ID,
            "redirect_uri": oauth_service.GOOGLE_REDIRECT_URI,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "access_type": "offline",
            "prompt": "consent"
        }
        
        auth_url = f"https://accounts.google.com/o/oauth2/v2/auth?{urllib.parse.urlencode(params)}"
        
        return GoogleAuthURL(auth_url=auth_url, state=state)
        
    except Exception as e:
        logger.error(f"Google auth URL error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate Google auth URL"
        )

@router.post("/google/callback", response_model=LoginResponse)
async def google_callback(request: OAuthCallback):
    """Handle Google OAuth callback"""
    try:
        result = await oauth_service.handle_oauth_callback(OAuthProvider.GOOGLE, request.code)
        
        if result["success"]:
            return LoginResponse(
                success=True,
                user=result["user"],
                tokens=result["tokens"],
                message="Google authentication successful"
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result["message"]
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Google callback error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Google authentication failed"
        )

# GitHub OAuth Endpoints
@router.get("/github/url", response_model=GitHubAuthURL)
async def get_github_auth_url():
    """Get GitHub OAuth authorization URL"""
    try:
        import secrets
        import urllib.parse
        
        # Generate state parameter for security
        state = secrets.token_urlsafe(32)
        
        # Build authorization URL
        params = {
            "client_id": oauth_service.GITHUB_CLIENT_ID,
            "redirect_uri": oauth_service.GITHUB_REDIRECT_URI,
            "response_type": "code",
            "scope": "user:email",
            "state": state
        }
        
        auth_url = f"https://github.com/login/oauth/authorize?{urllib.parse.urlencode(params)}"
        
        return GitHubAuthURL(auth_url=auth_url, state=state)
        
    except Exception as e:
        logger.error(f"GitHub auth URL error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate GitHub auth URL"
        )

@router.post("/github/callback", response_model=LoginResponse)
async def github_callback(request: OAuthCallback):
    """Handle GitHub OAuth callback"""
    try:
        result = await oauth_service.handle_oauth_callback(OAuthProvider.GITHUB, request.code)
        
        if result["success"]:
            return LoginResponse(
                success=True,
                user=result["user"],
                tokens=result["tokens"],
                message="GitHub authentication successful"
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result["message"]
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"GitHub callback error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="GitHub authentication failed"
        )

# Token Management Endpoints
@router.post("/refresh", response_model=Token)
async def refresh_token(request: RefreshTokenRequest):
    """Refresh access token"""
    try:
        result = oauth_service.refresh_access_token(request.refresh_token)
        
        if result:
            return Token(**result)
        else:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token"
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Refresh token error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Token refresh failed"
        )

@router.post("/logout")
async def logout(current_user: dict = Depends(get_current_user)):
    """Logout user (token invalidation would be handled client-side)"""
    try:
        # In a production system, you would invalidate the token here
        # For now, we'll just return success
        return {"message": "Logout successful"}
        
    except Exception as e:
        logger.error(f"Logout error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Logout failed"
        )

# User Profile Endpoints
@router.get("/me")
async def get_current_user_profile(current_user: dict = Depends(get_current_user)):
    """Get current user profile"""
    try:
        return {
            "user": current_user.dict(),
            "message": "Profile retrieved successfully"
        }
        
    except Exception as e:
        logger.error(f"Get profile error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve profile"
        )

@router.get("/verify-token")
async def verify_token(current_user: dict = Depends(get_current_user)):
    """Verify if token is valid"""
    try:
        return {
            "valid": True,
            "user": {
                "id": current_user.id,
                "email": current_user.email,
                "name": current_user.name,
                "provider": current_user.provider
            }
        }
        
    except Exception as e:
        logger.error(f"Verify token error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Token verification failed"
        )

# Provider Status Endpoints
@router.get("/providers/status")
async def get_providers_status():
    """Get status of all authentication providers"""
    try:
        providers = {
            "google": {
                "configured": bool(oauth_service.GOOGLE_CLIENT_ID and oauth_service.GOOGLE_CLIENT_SECRET),
                "name": "Google",
                "description": "Sign in with Google account"
            },
            "github": {
                "configured": bool(oauth_service.GITHUB_CLIENT_ID and oauth_service.GITHUB_CLIENT_SECRET),
                "name": "GitHub",
                "description": "Sign in with GitHub account"
            },
            "email": {
                "configured": bool(oauth_service.SMTP_USERNAME and oauth_service.SMTP_PASSWORD),
                "name": "Email",
                "description": "Sign in with email OTP"
            }
        }
        
        return {
            "providers": providers,
            "any_configured": any(p["configured"] for p in providers.values())
        }
        
    except Exception as e:
        logger.error(f"Providers status error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get providers status"
        )
