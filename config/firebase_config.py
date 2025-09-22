import os
from typing import Dict, Any, Optional
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

class FirebaseConfig:
    """Firebase configuration manager"""
    
    @staticmethod
    def get_config() -> Dict[str, Any]:
        """Get Firebase configuration with validation"""
        config = {
            'apiKey': os.environ.get('FIREBASE_WEB_API_KEY'),
            'authDomain': os.environ.get('FIREBASE_AUTH_DOMAIN'),
            'projectId': os.environ.get('FIREBASE_PROJECT_ID'),
            'storageBucket': f"{os.environ.get('FIREBASE_PROJECT_ID')}.appspot.com",
            'messagingSenderId': os.environ.get('FIREBASE_MESSAGING_SENDER_ID', '642542392754'),
            'appId': os.environ.get('FIREBASE_APP_ID', '1:642542392754:web:6b523c724a2316f94f00ab')
        }
        
        # Validate required fields
        missing = [k for k, v in config.items() if not v and k in ['apiKey', 'authDomain', 'projectId']]
        if missing:
            logger.error(f"Missing required Firebase configuration: {', '.join(missing)}")
            raise ValueError(f"Missing required Firebase configuration: {', '.join(missing)}")
            
        return config
    
    @staticmethod
    def get_service_account() -> Optional[Dict[str, Any]]:
        """Get Firebase service account configuration"""
        # Try to load from file first
        service_account_path = os.environ.get('FIREBASE_SERVICE_ACCOUNT_PATH')
        if service_account_path and Path(service_account_path).exists():
            try:
                with open(service_account_path) as f:
                    return json.load(f)
            except Exception as e:
                logger.error(f"Failed to load service account from file: {e}")
        
        # Try to load from environment variable
        service_account_json = os.environ.get('FIREBASE_CONFIG_JSON')
        if service_account_json:
            try:
                return json.loads(service_account_json)
            except Exception as e:
                logger.error(f"Failed to parse FIREBASE_CONFIG_JSON: {e}")
        
        return None
    
    @staticmethod
    def get_oauth_config() -> Dict[str, Dict[str, Optional[str]]]:
        """Get OAuth provider configuration"""
        return {
            'google': {
                'client_id': os.environ.get('GOOGLE_CLIENT_ID'),
                'client_secret': os.environ.get('GOOGLE_CLIENT_SECRET'),
                'redirect_uri': os.environ.get('GOOGLE_REDIRECT_URI', 'http://localhost:5000/auth/google/callback')
            },
            'microsoft': {
                'client_id': os.environ.get('MICROSOFT_CLIENT_ID'),
                'client_secret': os.environ.get('MICROSOFT_CLIENT_SECRET'),
                'redirect_uri': os.environ.get('MICROSOFT_REDIRECT_URI', 'http://localhost:5000/auth/microsoft/callback')
            },
            'apple': {
                'client_id': os.environ.get('APPLE_CLIENT_ID'),
                'client_secret': os.environ.get('APPLE_CLIENT_SECRET'),
                'redirect_uri': os.environ.get('APPLE_REDIRECT_URI', 'http://localhost:5000/auth/apple/callback')
            }
        }
    
    @staticmethod
    def validate_oauth_config(provider: str) -> bool:
        """Validate OAuth provider configuration"""
        config = FirebaseConfig.get_oauth_config().get(provider, {})
        return bool(config.get('client_id') and config.get('client_secret'))