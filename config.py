# config.py - Updated for Hybrid Proxy Architecture

import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

class Config:
    """Base configuration class for the Styx Hybrid Proxy Architecture"""
    
    # Flask Configuration
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'styx_feature_space_key_2025_change_in_production!'
    SESSION_PERMANENT = False
    
    # --- MODIFIED: Database Configuration moved to init_app for robustness ---
    BASE_DIR = os.path.abspath(os.path.dirname(__file__))
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # File Upload Configuration
    UPLOAD_FOLDER = 'static/uploads'
    POISONED_FOLDER = 'static/poisoned'
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}
    
    # Feature Extraction Configuration for Hybrid Model
    MITMPROXY_PORT_SYSTEM = int(os.environ.get('MITMPROXY_PORT_SYSTEM', 8080))
    MITMPROXY_PORT_BROWSER = int(os.environ.get('MITMPROXY_PORT_BROWSER', 8081))
    FEATURE_DB_PATH = os.path.join(BASE_DIR, 'instance', 'traffic_features.db')
    
    # Request Generation Configuration
    TARGET_ENDPOINTS = [
        "https://www.google-analytics.com/collect",
        "https://stats.g.doubleclick.net/j/collect",
        "https://www.facebook.com/tr/",
        "https://bat.bing.com/action/0"
    ]
    
    # Optimization Configuration
    MAX_CPU_USAGE = float(os.environ.get('MAX_CPU_USAGE', 80.0))
    MAX_MEMORY_USAGE = float(os.environ.get('MAX_MEMORY_USAGE', 85.0))
    
    # Firebase Configuration
    FIREBASE_SERVICE_ACCOUNT_PATH = os.environ.get('FIREBASE_SERVICE_ACCOUNT_PATH') or 'serviceAccountKey.json'
    FIREBASE_WEB_API_KEY = os.environ.get('FIREBASE_WEB_API_KEY')
    FIREBASE_PROJECT_ID = os.environ.get('FIREBASE_PROJECT_ID')
    FIREBASE_AUTH_DOMAIN = os.environ.get('FIREBASE_AUTH_DOMAIN')
    
    # Logging Configuration
    LOG_LEVEL = os.environ.get('LOG_LEVEL', 'INFO')
    LOG_FILE = os.path.join(BASE_DIR, 'instance', 'styx.log')
    
    @staticmethod
    def init_app(app):
        # Ensure instance folder and other necessary directories exist
        # This is crucial for SQLite and logging.
        os.makedirs(app.instance_path, exist_ok=True)
        os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)
        os.makedirs(Config.POISONED_FOLDER, exist_ok=True)

        # --- NEW: Robust database and log file path resolution ---
        # Resolve database URI to an absolute path inside the instance directory.
        # Prefer an explicit DATABASE_URL environment variable when provided.
        database_url = os.environ.get('DATABASE_URL')
        if database_url:
            app.config['SQLALCHEMY_DATABASE_URI'] = database_url
        else:
            db_path = os.path.join(app.instance_path, 'users.db')
            # Ensure path separators are forward slashes for SQLAlchemy sqlite URI
            db_uri = 'sqlite:///' + db_path.replace('\\', '/')
            app.config['SQLALCHEMY_DATABASE_URI'] = db_uri

        # Ensure the directory for logs exists
        log_dir = os.path.dirname(Config.LOG_FILE)
        if log_dir and not os.path.exists(log_dir):
            os.makedirs(log_dir, exist_ok=True)


class DevelopmentConfig(Config):
    DEBUG = True
    LOG_LEVEL = 'DEBUG'

class ProductionConfig(Config):
    DEBUG = False
    LOG_LEVEL = 'WARNING'

config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'default': DevelopmentConfig
}

def get_config():
    env = os.environ.get('STYX_ENV', 'development')
    return config.get(env, config['default'])

