"""
Enhanced Authentication System with Google OAuth, GitHub OAuth, Email/Password
JWT tokens, session management, and secure API key handling
"""
import os
import json
import jwt
import bcrypt
import hashlib
import secrets
import httpx
from datetime import datetime, timedelta
from typing import Dict, Optional, Any, List
from fastapi import HTTPException, status
from pydantic import BaseModel, EmailStr, validator
from cryptography.fernet import Fernet
from credits import Tier
from enum import Enum
import base64

class UserRole(str, Enum):
    USER = "user"
    ADMIN = "admin"

class AuthProvider(str, Enum):
    GOOGLE = "google"
    GITHUB = "github"
    EMAIL = "email"

class User(BaseModel):
    id: str
    email: str
    name: str
    avatar: Optional[str] = None
    provider: AuthProvider
    role: UserRole = UserRole.USER
    tier: str = "free"  # free, pro, enterprise
    credits: int = 10
    created_at: datetime
    last_login: Optional[datetime] = None
    is_active: bool = True
    is_verified: bool = False
    preferences: Dict[str, Any] = {}
    
    @validator('email')
    def validate_email(cls, v):
        if '@' not in v:
            raise ValueError('Invalid email format')
        return v.lower()

class AuthSession(BaseModel):
    session_id: str
    user_id: str
    access_token: str
    refresh_token: str
    expires_at: datetime
    created_at: datetime
    last_accessed: datetime
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None

class APIKey(BaseModel):
    id: str
    provider: str
    encrypted_key: str
    created_at: datetime
    updated_at: datetime
    created_by: str
    is_active: bool = True
    usage_count: int = 0
    last_used: Optional[datetime] = None

class EnhancedAuthManager:
    def __init__(self):
        self.jwt_secret = os.getenv("JWT_SECRET_KEY", "sarkargpt-super-secret-jwt-key-change-in-production")
        self.jwt_algorithm = "HS256"
        self.access_token_expire_minutes = 30
        self.refresh_token_expire_days = 7
        
        # Encryption for API keys
        encryption_key = os.getenv("ENCRYPTION_KEY")
        if not encryption_key:
            encryption_key = Fernet.generate_key().decode()
        self.encryption_key = encryption_key.encode()
        self.cipher_suite = Fernet(self.encryption_key)
        
        # OAuth configurations
        self.oauth_configs = {
            "google": {
                "client_id": os.getenv("GOOGLE_CLIENT_ID"),
                "client_secret": os.getenv("GOOGLE_CLIENT_SECRET"),
                "redirect_uri": "http://localhost:3000/auth/google/callback",
                "token_url": "https://oauth2.googleapis.com/token",
                "user_info_url": "https://www.googleapis.com/oauth2/v2/userinfo",
                "scope": "openid email profile"
            },
            "github": {
                "client_id": os.getenv("GITHUB_CLIENT_ID"),
                "client_secret": os.getenv("GITHUB_CLIENT_SECRET"),
                "redirect_uri": "http://localhost:3000/auth/github/callback",
                "token_url": "https://github.com/login/oauth/access_token",
                "user_info_url": "https://api.github.com/user",
                "emails_url": "https://api.github.com/user/emails",
                "scope": "user:email"
            }
        }
        
        # In-memory storage (replace with database in production)
        self.users_db: Dict[str, User] = {}
        self.sessions_db: Dict[str, AuthSession] = {}
        self.api_keys_db: Dict[str, APIKey] = {}
        self.refresh_tokens_db: Dict[str, str] = {}  # refresh_token -> user_id
        
        # Initialize admin user
        self._initialize_admin()

    def _initialize_admin(self):
        """Initialize default admin user"""
        admin_email = os.getenv("ADMIN_EMAIL", "admin@sarkargpt.com")
        admin_password = os.getenv("ADMIN_PASSWORD", "admin123")
        
        admin_id = f"email_{admin_email}"
        if admin_id not in self.users_db:
            admin_user = User(
                id=admin_id,
                email=admin_email,
                name="System Administrator",
                password_hash=self.hash_password(admin_password),
                provider=AuthProvider.EMAIL,
                role=UserRole.ADMIN,
                tier=Tier.ENTERPRISE,
                credits=10000,
                created_at=datetime.utcnow(),
                last_login=datetime.utcnow(),
                is_verified=True
            )
            self.users_db[admin_id] = admin_user

    def hash_password(self, password: str) -> str:
        """Hash password using bcrypt"""
        salt = bcrypt.gensalt()
        return bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')

    def verify_password(self, password: str, hashed: str) -> bool:
        """Verify password against hash"""
        return bcrypt.checkpw(password.encode('utf-8'), hashed.encode('utf-8'))

    def encrypt_data(self, data: str) -> str:
        """Encrypt sensitive data"""
        return self.cipher_suite.encrypt(data.encode()).decode()

    def decrypt_data(self, encrypted_data: str) -> str:
        """Decrypt sensitive data"""
        return self.cipher_suite.decrypt(encrypted_data.encode()).decode()

    def generate_tokens(self, user: User) -> Dict[str, str]:
        """Generate JWT access and refresh tokens"""
        now = datetime.utcnow()
        
        # Access token payload
        access_payload = {
            "sub": user.id,
            "email": user.email,
            "name": user.name,
            "role": user.role.value,
            "tier": user.tier,
            "credits": user.credits,
            "provider": user.provider.value,
            "exp": now + timedelta(minutes=self.access_token_expire_minutes),
            "iat": now,
            "type": "access"
        }
        
        # Refresh token payload
        refresh_payload = {
            "sub": user.id,
            "exp": now + timedelta(days=self.refresh_token_expire_days),
            "iat": now,
            "type": "refresh"
        }
        
        access_token = jwt.encode(access_payload, self.jwt_secret, algorithm=self.jwt_algorithm)
        refresh_token = jwt.encode(refresh_payload, self.jwt_secret, algorithm=self.jwt_algorithm)
        
        # Store refresh token
        self.refresh_tokens_db[refresh_token] = user.id
        
        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "expires_in": self.access_token_expire_minutes * 60
        }

    def verify_token(self, token: str) -> Dict[str, Any]:
        """Verify and decode JWT token"""
        try:
            payload = jwt.decode(token, self.jwt_secret, algorithms=[self.jwt_algorithm])
            return payload
        except jwt.ExpiredSignatureError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token expired"
            )
        except jwt.InvalidTokenError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )

    def create_session(self, user: User, ip_address: str = None, user_agent: str = None) -> AuthSession:
        """Create new authentication session"""
        tokens = self.generate_tokens(user)
        session_id = secrets.token_urlsafe(32)
        
        session = AuthSession(
            session_id=session_id,
            user_id=user.id,
            access_token=tokens["access_token"],
            refresh_token=tokens["refresh_token"],
            expires_at=datetime.utcnow() + timedelta(minutes=self.access_token_expire_minutes),
            created_at=datetime.utcnow(),
            last_accessed=datetime.utcnow(),
            ip_address=ip_address,
            user_agent=user_agent
        )
        
        self.sessions_db[session_id] = session
        return session

    async def authenticate_google(self, code: str) -> User:
        """Authenticate with Google OAuth"""
        config = self.oauth_configs["google"]
        
        if not config["client_id"] or not config["client_secret"]:
            raise HTTPException(
                status_code=status.HTTP_501_NOT_IMPLEMENTED,
                detail="Google OAuth not configured"
            )
        
        async with httpx.AsyncClient() as client:
            # Exchange code for access token
            token_response = await client.post(
                config["token_url"],
                data={
                    "code": code,
                    "client_id": config["client_id"],
                    "client_secret": config["client_secret"],
                    "redirect_uri": config["redirect_uri"],
                    "grant_type": "authorization_code"
                }
            )
            
            if token_response.status_code != 200:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Failed to exchange code for token"
                )
            
            token_data = token_response.json()
            access_token = token_data.get("access_token")
            
            # Get user info
            user_response = await client.get(
                config["user_info_url"],
                headers={"Authorization": f"Bearer {access_token}"}
            )
            
            if user_response.status_code != 200:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Failed to get user info"
                )
            
            user_data = user_response.json()
            
            # Create or update user
            user_id = f"google_{user_data['id']}"
            
            if user_id in self.users_db:
                user = self.users_db[user_id]
                user.last_login = datetime.utcnow()
            else:
                user = User(
                    id=user_id,
                    email=user_data["email"],
                    name=user_data["name"],
                    avatar=user_data.get("picture"),
                    provider=AuthProvider.GOOGLE,
                    tier="free",
                    credits=10,
                    created_at=datetime.utcnow(),
                    last_login=datetime.utcnow(),
                    is_verified=True
                )
                self.users_db[user_id] = user
            
            return user

    async def authenticate_github(self, code: str) -> User:
        """Authenticate with GitHub OAuth"""
        config = self.oauth_configs["github"]
        
        if not config["client_id"] or not config["client_secret"]:
            raise HTTPException(
                status_code=status.HTTP_501_NOT_IMPLEMENTED,
                detail="GitHub OAuth not configured"
            )
        
        async with httpx.AsyncClient() as client:
            # Exchange code for access token
            token_response = await client.post(
                config["token_url"],
                data={
                    "code": code,
                    "client_id": config["client_id"],
                    "client_secret": config["client_secret"],
                },
                headers={"Accept": "application/json"}
            )
            
            if token_response.status_code != 200:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Failed to exchange code for token"
                )
            
            token_data = token_response.json()
            access_token = token_data.get("access_token")
            
            # Get user info
            user_response = await client.get(
                config["user_info_url"],
                headers={"Authorization": f"Bearer {access_token}"}
            )
            
            if user_response.status_code != 200:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Failed to get user info"
                )
            
            user_data = user_response.json()
            
            # Get user email
            email_response = await client.get(
                config["emails_url"],
                headers={"Authorization": f"Bearer {access_token}"}
            )
            
            emails = email_response.json() if email_response.status_code == 200 else []
            primary_email = next((e["email"] for e in emails if e["primary"]), user_data.get("email"))
            
            if not primary_email:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Email is required but not provided by GitHub"
                )
            
            # Create or update user
            user_id = f"github_{user_data['id']}"
            
            if user_id in self.users_db:
                user = self.users_db[user_id]
                user.last_login = datetime.utcnow()
            else:
                user = User(
                    id=user_id,
                    email=primary_email,
                    name=user_data["name"] or user_data["login"],
                    avatar=user_data.get("avatar_url"),
                    provider=AuthProvider.GITHUB,
                    tier="free",
                    credits=10,
                    created_at=datetime.utcnow(),
                    last_login=datetime.utcnow(),
                    is_verified=True
                )
                self.users_db[user_id] = user
            
            return user

    def authenticate_email(self, email: str, password: str) -> User:
        """Authenticate with email and password"""
        user_id = f"email_{email}"
        
        if user_id not in self.users_db:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials"
            )
        
        user = self.users_db[user_id]
        
        if not hasattr(user, 'password_hash') or not self.verify_password(password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials"
            )
        
        user.last_login = datetime.utcnow()
        return user

    def register_email(self, email: str, password: str, name: str) -> User:
        """Register new user with email and password"""
        user_id = f"email_{email}"
        
        if user_id in self.users_db:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already registered"
            )
        
        user = User(
            id=user_id,
            email=email,
            name=name,
            provider=AuthProvider.EMAIL,
            tier="free",
            credits=10,
            created_at=datetime.utcnow(),
            last_login=datetime.utcnow(),
            is_verified=False
        )
        
        user.password_hash = self.hash_password(password)
        self.users_db[user_id] = user
        
        return user

    def refresh_access_token(self, refresh_token: str) -> Dict[str, str]:
        """Generate new access token from refresh token"""
        try:
            payload = jwt.decode(refresh_token, self.jwt_secret, algorithms=[self.jwt_algorithm])
            
            if payload.get("type") != "refresh":
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid refresh token"
                )
            
            user_id = payload.get("sub")
            if user_id not in self.users_db:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="User not found"
                )
            
            user = self.users_db[user_id]
            return self.generate_tokens(user)
            
        except jwt.ExpiredSignatureError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token expired"
            )
        except jwt.InvalidTokenError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token"
            )

    def logout(self, refresh_token: str) -> bool:
        """Logout user by removing refresh token"""
        if refresh_token in self.refresh_tokens_db:
            del self.refresh_tokens_db[refresh_token]
            return True
        return False

    def get_user_by_id(self, user_id: str) -> Optional[User]:
        """Get user by ID"""
        return self.users_db.get(user_id)

    def update_user(self, user_id: str, updates: Dict[str, Any]) -> Optional[User]:
        """Update user information"""
        if user_id in self.users_db:
            user = self.users_db[user_id]
            for key, value in updates.items():
                if hasattr(user, key):
                    setattr(user, key, value)
            return user
        return None

    def store_api_key(self, provider: str, api_key: str, created_by: str) -> str:
        """Store encrypted API key"""
        key_id = secrets.token_urlsafe(16)
        
        encrypted_key = self.encrypt_data(api_key)
        
        api_key_obj = APIKey(
            id=key_id,
            provider=provider,
            encrypted_key=encrypted_key,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
            created_by=created_by
        )
        
        self.api_keys_db[key_id] = api_key_obj
        return key_id

    def get_api_key(self, key_id: str) -> Optional[str]:
        """Get decrypted API key"""
        if key_id in self.api_keys_db:
            api_key_obj = self.api_keys_db[key_id]
            if api_key_obj.is_active:
                api_key_obj.usage_count += 1
                api_key_obj.last_used = datetime.utcnow()
                return self.decrypt_data(api_key_obj.encrypted_key)
        return None

    def list_api_keys(self, provider: str = None) -> List[Dict[str, Any]]:
        """List API keys (without exposing the actual keys)"""
        keys = []
        for key_obj in self.api_keys_db.values():
            if provider and key_obj.provider != provider:
                continue
            
            keys.append({
                "id": key_obj.id,
                "provider": key_obj.provider,
                "created_at": key_obj.created_at.isoformat(),
                "updated_at": key_obj.updated_at.isoformat(),
                "created_by": key_obj.created_by,
                "is_active": key_obj.is_active,
                "usage_count": key_obj.usage_count,
                "last_used": key_obj.last_used.isoformat() if key_obj.last_used else None
            })
        
        return keys

    def delete_api_key(self, key_id: str) -> bool:
        """Delete API key"""
        if key_id in self.api_keys_db:
            del self.api_keys_db[key_id]
            return True
        return False

    def get_all_users(self) -> List[User]:
        """Get all users (admin only)"""
        return list(self.users_db.values())

    def get_user_stats(self) -> Dict[str, Any]:
        """Get user statistics"""
        users = list(self.users_db.values())
        
        total_users = len(users)
        active_users = len([u for u in users if u.is_active])
        verified_users = len([u for u in users if u.is_verified])
        
        tier_counts = {}
        provider_counts = {}
        
        for user in users:
            tier_counts[user.tier] = tier_counts.get(user.tier, 0) + 1
            provider_counts[user.provider.value] = provider_counts.get(user.provider.value, 0) + 1
        
        return {
            "total_users": total_users,
            "active_users": active_users,
            "verified_users": verified_users,
            "tier_distribution": tier_counts,
            "provider_distribution": provider_counts,
            "total_sessions": len(self.sessions_db),
            "total_api_keys": len(self.api_keys_db)
        }

# Global auth manager instance
auth_manager = EnhancedAuthManager()
