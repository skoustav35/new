"""
OAuth Authentication System
Secure authentication with Google, GitHub, and Email OTP
"""
import os
import json
import logging
import secrets
import hashlib
from typing import Dict, Optional, Any
from datetime import datetime, timedelta
from pydantic import BaseModel, Field, EmailStr
import httpx
from jose import JWTError, jwt
from passlib.context import CryptContext
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

logger = logging.getLogger(__name__)

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# JWT Configuration
SECRET_KEY = os.getenv("JWT_SECRET_KEY", "your-super-secret-jwt-key-change-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30
REFRESH_TOKEN_EXPIRE_MINUTES = 10080  # 7 days

# OAuth Providers
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
GOOGLE_REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:3001/auth/google/callback")

GITHUB_CLIENT_ID = os.getenv("GITHUB_CLIENT_ID")
GITHUB_CLIENT_SECRET = os.getenv("GITHUB_CLIENT_SECRET")
GITHUB_REDIRECT_URI = os.getenv("GITHUB_REDIRECT_URI", "http://localhost:3001/auth/github/callback")

# Email Configuration
SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USERNAME = os.getenv("SMTP_USERNAME")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")
FROM_EMAIL = os.getenv("FROM_EMAIL", "noreply@sarkargpt.com")

# OTP Configuration
OTP_LENGTH = 6
OTP_EXPIRE_MINUTES = 10

class OAuthProvider(str, Enum):
    GOOGLE = "google"
    GITHUB = "github"
    EMAIL = "email"

class User(BaseModel):
    id: str
    email: str
    name: str
    avatar: Optional[str] = None
    provider: OAuthProvider
    provider_id: str
    is_verified: bool = False
    created_at: datetime = Field(default_factory=datetime.now)
    last_login: Optional[datetime] = None
    tier: str = "free"

class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int

class OTPRequest(BaseModel):
    email: EmailStr

class OTPVerify(BaseModel):
    email: EmailStr
    otp: str
    name: Optional[str] = None

class OAuthCallback(BaseModel):
    code: str
    state: Optional[str] = None

class OAuthAuthService:
    """Secure OAuth authentication service"""
    
    def __init__(self):
        self.otp_store = {}  # In-memory OTP store (use Redis in production)
        self.user_store = {}  # In-memory user store (use database in production)
        
    def hash_password(self, password: str) -> str:
        """Hash password using bcrypt"""
        return pwd_context.hash(password)
    
    def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """Verify password against hash"""
        return pwd_context.verify(plain_password, hashed_password)
    
    def create_access_token(self, data: dict, expires_delta: Optional[timedelta] = None) -> str:
        """Create JWT access token"""
        to_encode = data.copy()
        if expires_delta:
            expire = datetime.utcnow() + expires_delta
        else:
            expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        
        to_encode.update({"exp": expire, "type": "access"})
        encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
        return encoded_jwt
    
    def create_refresh_token(self, data: dict) -> str:
        """Create JWT refresh token"""
        to_encode = data.copy()
        expire = datetime.utcnow() + timedelta(minutes=REFRESH_TOKEN_EXPIRE_MINUTES)
        to_encode.update({"exp": expire, "type": "refresh"})
        encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
        return encoded_jwt
    
    def verify_token(self, token: str, token_type: str = "access") -> Optional[dict]:
        """Verify JWT token"""
        try:
            payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
            if payload.get("type") != token_type:
                return None
            return payload
        except JWTError:
            return None
    
    def generate_otp(self) -> str:
        """Generate secure OTP"""
        return "".join([str(secrets.randbelow(10)) for _ in range(OTP_LENGTH)])
    
    async def send_otp_email(self, email: str, otp: str) -> bool:
        """Send OTP via email"""
        try:
            # Create email message
            msg = MIMEMultipart()
            msg['From'] = FROM_EMAIL
            msg['To'] = email
            msg['Subject'] = "SarkarGPT - Your OTP Code"
            
            # HTML email body
            html_body = f"""
            <html>
                <body style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
                    <div style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); padding: 30px; border-radius: 10px; text-align: center;">
                        <h1 style="color: white; margin: 0; font-size: 32px;">SarkarGPT</h1>
                        <p style="color: rgba(255,255,255,0.9); margin: 10px 0 0 0;">Your OTP Code</p>
                    </div>
                    <div style="background: #f8f9fa; padding: 30px; border-radius: 10px; margin: 20px 0;">
                        <h2 style="color: #333; text-align: center; margin: 0 0 20px 0;">Verification Code</h2>
                        <div style="background: white; border: 2px dashed #667eea; padding: 20px; border-radius: 8px; text-align: center;">
                            <span style="font-size: 36px; font-weight: bold; color: #667eea; letter-spacing: 8px;">{otp}</span>
                        </div>
                        <p style="color: #666; text-align: center; margin: 20px 0 0 0;">
                            This code will expire in {OTP_EXPIRE_MINUTES} minutes.
                        </p>
                    </div>
                    <div style="text-align: center; color: #999; font-size: 12px;">
                        <p>If you didn't request this code, please ignore this email.</p>
                        <p>© 2026 SarkarGPT. All rights reserved.</p>
                    </div>
                </body>
            </html>
            """
            
            msg.attach(MIMEText(html_body, 'html'))
            
            # Send email
            with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
                server.starttls()
                server.login(SMTP_USERNAME, SMTP_PASSWORD)
                server.send_message(msg)
            
            logger.info(f"OTP sent to {email}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to send OTP email: {e}")
            return False
    
    async def request_otp(self, email: str) -> Dict[str, Any]:
        """Request OTP for email authentication"""
        try:
            # Generate OTP
            otp = self.generate_otp()
            expires_at = datetime.utcnow() + timedelta(minutes=OTP_EXPIRE_MINUTES)
            
            # Store OTP
            self.otp_store[email] = {
                "otp": otp,
                "expires_at": expires_at,
                "attempts": 0
            }
            
            # Send OTP email
            email_sent = await self.send_otp_email(email, otp)
            
            if not email_sent:
                return {"success": False, "message": "Failed to send OTP email"}
            
            return {
                "success": True,
                "message": f"OTP sent to {email}",
                "expires_in": OTP_EXPIRE_MINUTES * 60
            }
            
        except Exception as e:
            logger.error(f"OTP request error: {e}")
            return {"success": False, "message": "Failed to generate OTP"}
    
    async def verify_otp(self, email: str, otp: str, name: Optional[str] = None) -> Dict[str, Any]:
        """Verify OTP and authenticate user"""
        try:
            # Check if OTP exists
            if email not in self.otp_store:
                return {"success": False, "message": "OTP not requested or expired"}
            
            otp_data = self.otp_store[email]
            
            # Check if OTP expired
            if datetime.utcnow() > otp_data["expires_at"]:
                del self.otp_store[email]
                return {"success": False, "message": "OTP expired"}
            
            # Check attempts
            if otp_data["attempts"] >= 3:
                del self.otp_store[email]
                return {"success": False, "message": "Too many attempts. Please request new OTP"}
            
            # Verify OTP
            if otp_data["otp"] != otp:
                otp_data["attempts"] += 1
                return {"success": False, "message": f"Invalid OTP. {3 - otp_data['attempts']} attempts remaining"}
            
            # OTP verified - create or get user
            user = self.get_or_create_user(
                email=email,
                name=name or email.split("@")[0],
                provider=OAuthProvider.EMAIL,
                provider_id=email
            )
            
            # Generate tokens
            access_token = self.create_access_token({"sub": user.id, "email": user.email})
            refresh_token = self.create_refresh_token({"sub": user.id})
            
            # Clean up OTP
            del self.otp_store[email]
            
            return {
                "success": True,
                "user": user.dict(),
                "tokens": {
                    "access_token": access_token,
                    "refresh_token": refresh_token,
                    "token_type": "bearer",
                    "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60
                }
            }
            
        except Exception as e:
            logger.error(f"OTP verification error: {e}")
            return {"success": False, "message": "Verification failed"}
    
    def get_or_create_user(self, email: str, name: str, provider: OAuthProvider, provider_id: str, avatar: Optional[str] = None) -> User:
        """Get existing user or create new one"""
        # Check if user exists
        for user_id, user in self.user_store.items():
            if user.email == email:
                # Update last login
                user.last_login = datetime.utcnow()
                return user
        
        # Create new user
        user = User(
            id=secrets.token_urlsafe(32),
            email=email,
            name=name,
            avatar=avatar,
            provider=provider,
            provider_id=provider_id,
            is_verified=True if provider != OAuthProvider.EMAIL else False
        )
        
        self.user_store[user.id] = user
        logger.info(f"Created new user: {email} via {provider}")
        
        return user
    
    async def get_google_user(self, code: str) -> Optional[Dict[str, Any]]:
        """Exchange Google code for user info"""
        try:
            # Exchange code for access token
            token_url = "https://oauth2.googleapis.com/token"
            token_data = {
                "code": code,
                "client_id": GOOGLE_CLIENT_ID,
                "client_secret": GOOGLE_CLIENT_SECRET,
                "redirect_uri": GOOGLE_REDIRECT_URI,
                "grant_type": "authorization_code"
            }
            
            async with httpx.AsyncClient() as client:
                token_response = await client.post(token_url, data=token_data)
                token_response.raise_for_status()
                token_data = token_response.json()
                
                # Get user info
                user_info_url = "https://www.googleapis.com/oauth2/v2/userinfo"
                headers = {"Authorization": f"Bearer {token_data['access_token']}"}
                
                user_response = await client.get(user_info_url, headers=headers)
                user_response.raise_for_status()
                user_info = user_response.json()
                
                return {
                    "id": user_info["id"],
                    "email": user_info["email"],
                    "name": user_info["name"],
                    "avatar": user_info.get("picture"),
                    "verified": user_info.get("verified_email", False)
                }
                
        except Exception as e:
            logger.error(f"Google OAuth error: {e}")
            return None
    
    async def get_github_user(self, code: str) -> Optional[Dict[str, Any]]:
        """Exchange GitHub code for user info"""
        try:
            # Exchange code for access token
            token_url = "https://github.com/login/oauth/access_token"
            token_data = {
                "code": code,
                "client_id": GITHUB_CLIENT_ID,
                "client_secret": GITHUB_CLIENT_SECRET,
                "redirect_uri": GITHUB_REDIRECT_URI
            }
            
            async with httpx.AsyncClient() as client:
                token_response = await client.post(token_url, data=token_data, headers={"Accept": "application/json"})
                token_response.raise_for_status()
                token_data = token_response.json()
                
                # Get user info
                user_info_url = "https://api.github.com/user"
                headers = {"Authorization": f"Bearer {token_data['access_token']}"}
                
                user_response = await client.get(user_info_url, headers=headers)
                user_response.raise_for_status()
                user_info = user_response.json()
                
                # Get user email (GitHub requires separate API call for email)
                email_response = await client.get("https://api.github.com/user/emails", headers=headers)
                email_response.raise_for_status()
                emails = email_response.json()
                
                # Find primary email
                primary_email = None
                for email_data in emails:
                    if email_data.get("primary", False):
                        primary_email = email_data["email"]
                        break
                
                if not primary_email:
                    raise ValueError("No primary email found")
                
                return {
                    "id": str(user_info["id"]),
                    "email": primary_email,
                    "name": user_info["name"] or user_info["login"],
                    "avatar": user_info.get("avatar_url"),
                    "verified": True
                }
                
        except Exception as e:
            logger.error(f"GitHub OAuth error: {e}")
            return None
    
    async def handle_oauth_callback(self, provider: OAuthProvider, code: str) -> Dict[str, Any]:
        """Handle OAuth callback from Google or GitHub"""
        try:
            if provider == OAuthProvider.GOOGLE:
                user_info = await self.get_google_user(code)
            elif provider == OAuthProvider.GITHUB:
                user_info = await self.get_github_user(code)
            else:
                return {"success": False, "message": "Unsupported provider"}
            
            if not user_info:
                return {"success": False, "message": "Failed to get user information"}
            
            # Create or get user
            user = self.get_or_create_user(
                email=user_info["email"],
                name=user_info["name"],
                provider=provider,
                provider_id=user_info["id"],
                avatar=user_info.get("avatar")
            )
            
            # Generate tokens
            access_token = self.create_access_token({"sub": user.id, "email": user.email})
            refresh_token = self.create_refresh_token({"sub": user.id})
            
            return {
                "success": True,
                "user": user.dict(),
                "tokens": {
                    "access_token": access_token,
                    "refresh_token": refresh_token,
                    "token_type": "bearer",
                    "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60
                }
            }
            
        except Exception as e:
            logger.error(f"OAuth callback error: {e}")
            return {"success": False, "message": "Authentication failed"}
    
    def refresh_access_token(self, refresh_token: str) -> Optional[Dict[str, Any]]:
        """Refresh access token using refresh token"""
        try:
            payload = self.verify_token(refresh_token, "refresh")
            if not payload:
                return None
            
            user_id = payload.get("sub")
            if user_id not in self.user_store:
                return None
            
            user = self.user_store[user_id]
            
            # Generate new access token
            new_access_token = self.create_access_token({"sub": user.id, "email": user.email})
            
            return {
                "access_token": new_access_token,
                "token_type": "bearer",
                "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60
            }
            
        except Exception as e:
            logger.error(f"Token refresh error: {e}")
            return None
    
    def get_user_by_token(self, token: str) -> Optional[User]:
        """Get user by access token"""
        try:
            payload = self.verify_token(token, "access")
            if not payload:
                return None
            
            user_id = payload.get("sub")
            return self.user_store.get(user_id)
            
        except Exception as e:
            logger.error(f"Get user by token error: {e}")
            return None

# Global OAuth service instance
oauth_service = OAuthAuthService()
