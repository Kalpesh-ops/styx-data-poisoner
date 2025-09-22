# firebase_auth.py

import os
import json
import logging
from typing import Optional, Dict, Any
import firebase_admin
from firebase_admin import credentials, auth, firestore
from functools import wraps
from flask import request, jsonify, session
import jwt
import requests
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

class FirebaseAuthManager:
    def __init__(self):
        self.firebase_app = None
        self.db = None
        self.initialized = False
    
    def init_app(self, firebase_app):
        """Initializes the manager with a pre-configured Firebase app."""
        try:
            if not firebase_app:
                logger.warning("FirebaseAuthManager received no Firebase app to attach. Initialization skipped.")
                self.initialized = False
                return

            self.firebase_app = firebase_app
            self.db = firestore.client()
            self.initialized = True
            logger.info("FirebaseAuthManager successfully attached to Firebase app.")

        except Exception as e:
            logger.error(f"Failed to attach FirebaseAuthManager to Firebase app: {e}")
            self.initialized = False
            self.firebase_app = None
            self.db = None    
    def verify_token(self, token: str) -> Optional[Dict[str, Any]]:
        """Verify Firebase ID token"""
        if not self.initialized:
            logger.error("Firebase not initialized")
            return None
            
        try:
            decoded_token = auth.verify_id_token(token)
            return decoded_token
        except Exception as e:
            logger.error(f"Token verification failed: {e}")
            return None
    
    def get_user_info(self, uid: str) -> Optional[Dict[str, Any]]:
        """Get user information from Firebase"""
        if not self.initialized:
            return None
            
        try:
            user_record = auth.get_user(uid)
            return {
                'uid': user_record.uid,
                'email': user_record.email,
                'email_verified': user_record.email_verified,
                'display_name': user_record.display_name,
                'photo_url': user_record.photo_url,
                'provider_data': [
                    {
                        'provider_id': provider.provider_id,
                        'uid': provider.uid,
                        'display_name': provider.display_name,
                        'email': provider.email,
                        'photo_url': provider.photo_url
                    } for provider in user_record.provider_data
                ]
            }
        except Exception as e:
            logger.error(f"Failed to get user info: {e}")
            return None
    
    def create_custom_token(self, uid: str, claims: Optional[Dict] = None) -> Optional[str]:
        """Create custom token for user"""
        if not self.initialized:
            return None
            
        try:
            return auth.create_custom_token(uid, claims)
        except Exception as e:
            logger.error(f"Failed to create custom token: {e}")
            return None
    
    def create_user(self, email: str, password: str, first_name: str, last_name: str) -> Optional[Dict[str, Any]]:
        """Create a new user with Firebase and save additional metadata in Firestore"""
        if not self.initialized:
            logger.error("Firebase not initialized")
            return None
            
        try:
            user = auth.create_user(
                email=email,
                password=password,
                display_name=f"{first_name} {last_name}",
            )
            
            # Save extra metadata in Firestore
            self.db.collection("users").document(user.uid).set({
                "email": email,
                "first_name": first_name,
                "last_name": last_name,
                "created_at": firestore.SERVER_TIMESTAMP,
            })
            return user
        except Exception as e:
            logger.error(f"Failed to create user: {e}")
            return None
    
    def verify_user(self, email: str) -> Optional[Dict[str, Any]]:
        """Verify user by email (note: cannot verify password with Admin SDK)"""
        if not self.initialized:
            logger.error("Firebase not initialized")
            return None
            
        try:
            user = auth.get_user_by_email(email)
            return user
        except Exception as e:
            logger.error(f"Failed to verify user: {e}")
            return None

# Create global instance
firebase_auth = FirebaseAuthManager()

def firebase_required(f):
    """Decorator to require Firebase authentication"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # Check for Authorization header
        auth_header = request.headers.get('Authorization')
        if not auth_header or not auth_header.startswith('Bearer '):
            return jsonify({'error': 'Missing or invalid authorization header'}), 401
        
        token = auth_header.split(' ')[1]
        decoded_token = firebase_auth.verify_token(token)
        
        if not decoded_token:
            return jsonify({'error': 'Invalid or expired token'}), 401
        
        # Add user info to request context
        request.firebase_user = decoded_token
        return f(*args, **kwargs)
    
    return decorated_function

def get_oauth_providers_config():
    """Get OAuth provider configurations"""
    return {
        'google': {
            'client_id': os.environ.get('GOOGLE_CLIENT_ID'),
            'client_secret': os.environ.get('GOOGLE_CLIENT_SECRET'),
            'redirect_uri': os.environ.get('GOOGLE_REDIRECT_URI', 'http://localhost:5000/auth/google/callback'),
            'scope': 'openid email profile',
            'auth_url': 'https://accounts.google.com/o/oauth2/auth',
            'token_url': 'https://oauth2.googleapis.com/token',
            'userinfo_url': 'https://www.googleapis.com/oauth2/v2/userinfo'
        },
        'microsoft': {
            'client_id': os.environ.get('MICROSOFT_CLIENT_ID'),
            'client_secret': os.environ.get('MICROSOFT_CLIENT_SECRET'),
            'redirect_uri': os.environ.get('MICROSOFT_REDIRECT_URI', 'http://localhost:5000/auth/microsoft/callback'),
            'scope': 'openid email profile',
            'auth_url': 'https://login.microsoftonline.com/common/oauth2/v2.0/authorize',
            'token_url': 'https://login.microsoftonline.com/common/oauth2/v2.0/token',
            'userinfo_url': 'https://graph.microsoft.com/v1.0/me'
        },
        'apple': {
            'client_id': os.environ.get('APPLE_CLIENT_ID'),
            'client_secret': os.environ.get('APPLE_CLIENT_SECRET'),  # This needs to be generated from private key
            'redirect_uri': os.environ.get('APPLE_REDIRECT_URI', 'http://localhost:5000/auth/apple/callback'),
            'scope': 'email name',
            'auth_url': 'https://appleid.apple.com/auth/authorize',
            'token_url': 'https://appleid.apple.com/auth/token',
            'userinfo_url': None  # Apple doesn't provide userinfo endpoint
        }
    }

class OAuthManager:
    """Simplified OAuth manager for development/testing without Firebase"""
    
    @staticmethod
    def generate_auth_url(provider: str, state: str = None) -> str:
        """Generate OAuth authorization URL"""
        providers_config = get_oauth_providers_config()
        config = providers_config.get(provider)
        
        if not config or not config['client_id']:
            return None
        
        params = {
            'client_id': config['client_id'],
            'redirect_uri': config['redirect_uri'],
            'scope': config['scope'],
            'response_type': 'code',
            'state': state or 'styx_auth'
        }
        
        if provider == 'microsoft':
            params['response_mode'] = 'query'
        elif provider == 'apple':
            params['response_mode'] = 'form_post'
        
        param_string = '&'.join([f"{k}={v}" for k, v in params.items()])
        return f"{config['auth_url']}?{param_string}"
    
    @staticmethod
    def exchange_code_for_token(provider: str, code: str) -> Optional[Dict]:
        """Exchange authorization code for access token"""
        providers_config = get_oauth_providers_config()
        config = providers_config.get(provider)
        
        if not config:
            logger.error(f"No configuration found for provider: {provider}")
            return None
            
        if not config['client_id'] or not config['client_secret']:
            logger.error(f"Missing client credentials for provider: {provider}")
            return None
            
        data = {
            'client_id': config['client_id'],
            'client_secret': config['client_secret'],
            'code': code,
            'grant_type': 'authorization_code',
            'redirect_uri': config['redirect_uri']
        }
        
        try:
            headers = {'Accept': 'application/json'}
            response = requests.post(
                config['token_url'],
                data=data,
                headers=headers,
                timeout=10  # Add timeout
            )
            
            if response.status_code != 200:
                logger.error(f"Token exchange failed for {provider}. Status: {response.status_code}, Response: {response.text}")
                return None
                
            token_data = response.json()
            if 'access_token' not in token_data:
                logger.error(f"Invalid token response from {provider}: {token_data}")
                return None
                
            return token_data
            
        except requests.Timeout:
            logger.error(f"Token exchange timed out for {provider}")
            return None
        except requests.RequestException as e:
            logger.error(f"Token exchange network error for {provider}: {e}")
            return None
        except ValueError as e:
            logger.error(f"Invalid JSON response from {provider}: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error in token exchange for {provider}: {e}")
            return None
    
    @staticmethod
    def get_user_info(provider: str, access_token: str) -> Optional[Dict]:
        """Get user information from OAuth provider"""
        providers_config = get_oauth_providers_config()
        config = providers_config.get(provider)
        
        if not config or not config.get('userinfo_url'):
            return None
        
        headers = {'Authorization': f'Bearer {access_token}'}
        
        try:
            response = requests.get(config['userinfo_url'], headers=headers)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.error(f"Failed to get user info from {provider}: {e}")
            return None
