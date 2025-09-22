# firebase_config/firebase_setup.py
import os
import logging
import firebase_admin
from firebase_admin import credentials, firestore
from .firebase_auth import FirebaseAuthManager

logger = logging.getLogger(__name__)

# Initialize managers/clients as None initially
firestore_db = None
firebase_auth_manager = FirebaseAuthManager()

def initialize_firebase():
    """
    Initializes the Firebase Admin SDK and sets up the firestore client
    and auth manager. This function should only be called once.
    """
    global firestore_db, firebase_auth_manager
    
    # Check if Firebase is already initialized
    if firebase_admin._apps:
        logger.info("[FIREBASE] Admin SDK is already initialized.")
        # Ensure clients are set if already initialized
        if not firestore_db:
            firestore_db = firestore.client()
        return

    try:
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        key_path = os.path.join(base_dir, 'serviceAccountKey.json')

        if not os.path.exists(key_path):
            raise FileNotFoundError(f"serviceAccountKey.json not found at {key_path}")

        cred = credentials.Certificate(key_path)
        firebase_app = firebase_admin.initialize_app(cred)
        
        firestore_db = firestore.client()
        firebase_auth_manager.init_app(firebase_app) # Initialize our custom auth manager
        
        logger.info("[FIREBASE] Admin SDK initialized successfully.")
        
    except Exception as e:
        logger.error(f"[FIREBASE] Failed to initialize Admin SDK: {e}")
        # Ensure clients remain None on failure
        firestore_db = None
