"""
Secure API Key Management System
Handles encryption, decryption, and storage of API keys
"""
import os
from cryptography.fernet import Fernet
from typing import Optional, Dict, List
from motor.motor_asyncio import AsyncIOMotorClient
from datetime import datetime

class KeyManager:
    """Manages encrypted API keys in MongoDB"""
    
    def __init__(self, mongodb_url: str, encryption_key: Optional[str] = None):
        """
        Initialize KeyManager
        
        Args:
            mongodb_url: MongoDB connection string
            encryption_key: Base64 encoded Fernet key (generates new if None)
        """
        self.client = AsyncIOMotorClient(mongodb_url)
        self.db = self.client.sarkargpt
        self.collection = self.db.api_keys
        
        # Get or generate encryption key
        if encryption_key:
            self.encryption_key = encryption_key.encode()
        else:
            # Try to get from environment
            env_key = os.getenv("ENCRYPTION_KEY")
            if env_key:
                self.encryption_key = env_key.encode()
            else:
                # Generate new key (should be saved to .env)
                self.encryption_key = Fernet.generate_key()
                print(f"⚠️  Generated new encryption key: {self.encryption_key.decode()}")
                print("⚠️  Save this to your .env file as ENCRYPTION_KEY")
        
        self.cipher = Fernet(self.encryption_key)
    
    def encrypt_key(self, api_key: str) -> str:
        """Encrypt an API key"""
        return self.cipher.encrypt(api_key.encode()).decode()
    
    def decrypt_key(self, encrypted_key: str) -> str:
        """Decrypt an API key"""
        return self.cipher.decrypt(encrypted_key.encode()).decode()
    
    def mask_key(self, api_key: str) -> str:
        """Mask an API key for display (show first 4 and last 4 characters)"""
        if len(api_key) <= 8:
            return "****"
        return f"{api_key[:4]}...{api_key[-4:]}"
    
    async def save_key(self, key_name: str, api_key: str, description: str = "") -> Dict:
        """
        Save or update an API key
        
        Args:
            key_name: Name of the key (e.g., "OPENAI_API_KEY")
            api_key: The actual API key value
            description: Optional description
        
        Returns:
            Dict with status and message
        """
        try:
            encrypted_key = self.encrypt_key(api_key)
            masked_key = self.mask_key(api_key)
            
            # Upsert the key
            result = await self.collection.update_one(
                {"key_name": key_name},
                {
                    "$set": {
                        "key_name": key_name,
                        "encrypted_value": encrypted_key,
                        "masked_value": masked_key,
                        "description": description,
                        "updated_at": datetime.utcnow()
                    },
                    "$setOnInsert": {
                        "created_at": datetime.utcnow()
                    }
                },
                upsert=True
            )
            
            return {
                "success": True,
                "message": f"API key '{key_name}' saved successfully",
                "masked_value": masked_key
            }
        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to save API key: {str(e)}"
            }
    
    async def get_key(self, key_name: str) -> Optional[str]:
        """
        Get decrypted API key by name
        
        Args:
            key_name: Name of the key
        
        Returns:
            Decrypted API key or None if not found
        """
        try:
            doc = await self.collection.find_one({"key_name": key_name})
            if doc and "encrypted_value" in doc:
                return self.decrypt_key(doc["encrypted_value"])
            return None
        except Exception as e:
            print(f"Error retrieving key {key_name}: {e}")
            return None
    
    async def list_keys(self) -> List[Dict]:
        """
        List all API keys (masked values only)
        
        Returns:
            List of dicts with key info (masked)
        """
        try:
            cursor = self.collection.find({})
            keys = []
            async for doc in cursor:
                keys.append({
                    "key_name": doc["key_name"],
                    "masked_value": doc.get("masked_value", "****"),
                    "description": doc.get("description", ""),
                    "created_at": doc.get("created_at"),
                    "updated_at": doc.get("updated_at")
                })
            return keys
        except Exception as e:
            print(f"Error listing keys: {e}")
            return []
    
    async def delete_key(self, key_name: str) -> Dict:
        """
        Delete an API key
        
        Args:
            key_name: Name of the key to delete
        
        Returns:
            Dict with status and message
        """
        try:
            result = await self.collection.delete_one({"key_name": key_name})
            if result.deleted_count > 0:
                return {
                    "success": True,
                    "message": f"API key '{key_name}' deleted successfully"
                }
            else:
                return {
                    "success": False,
                    "message": f"API key '{key_name}' not found"
                }
        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to delete API key: {str(e)}"
            }
    
    async def get_all_keys_dict(self) -> Dict[str, str]:
        """
        Get all API keys as a dictionary (for easy access)
        
        Returns:
            Dict mapping key_name to decrypted value
        """
        try:
            cursor = self.collection.find({})
            keys_dict = {}
            async for doc in cursor:
                if "encrypted_value" in doc:
                    keys_dict[doc["key_name"]] = self.decrypt_key(doc["encrypted_value"])
            return keys_dict
        except Exception as e:
            print(f"Error getting all keys: {e}")
            return {}

# Singleton instance
_key_manager_instance = None

def get_key_manager(mongodb_url: str = None) -> KeyManager:
    """Get or create KeyManager singleton instance"""
    global _key_manager_instance
    if _key_manager_instance is None:
        if mongodb_url is None:
            mongodb_url = os.getenv("MONGODB_URL", "mongodb://localhost:27017")
        _key_manager_instance = KeyManager(mongodb_url)
    return _key_manager_instance