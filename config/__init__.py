"""
Styx configuration package
"""
import os
from typing import Dict, Any

class Config:
    """Base configuration class for Feature-Space Architecture"""
    
    # Flask Configuration
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'styx_feature_space_key_2025_change_in_production!'
    SESSION_PERMANENT = False
    
    # File Upload Configuration
    UPLOAD_FOLDER = os.environ.get('UPLOAD_FOLDER') or 'static/uploads'
    POISONED_FOLDER = os.environ.get('POISONED_FOLDER') or 'static/poisoned'
    MAX_CONTENT_LENGTH = int(os.environ.get('MAX_CONTENT_LENGTH', 16 * 1024 * 1024))  # 16MB max file size
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'bmp', 'tiff', 'webp'}
    
    # Feature Extraction Configuration
    MITMPROXY_PORT = int(os.environ.get('MITMPROXY_PORT', 8080))
    FEATURE_DB_PATH = os.environ.get('FEATURE_DB_PATH') or 'traffic_features.db'
    TRACKER_DOMAINS = os.environ.get('TRACKER_DOMAINS', 'google.com,facebook.com,doubleclick.net,amazon-adsystem.com').split(',')
    TOP_FEATURES_COUNT = int(os.environ.get('TOP_FEATURES_COUNT', 20))
    
    # Request Generation Configuration
    MAX_CONCURRENT_REQUESTS = int(os.environ.get('MAX_CONCURRENT_REQUESTS', 100))
    REQUEST_INTERVAL_MS = float(os.environ.get('REQUEST_INTERVAL_MS', 1.0))
    REQUEST_BATCH_SIZE = int(os.environ.get('REQUEST_BATCH_SIZE', 1000))
    
    # Poisoning Strategy Configuration
    POISONING_STRATEGIES = ['gaussian_noise', 'random_walk', 'extreme_outlier']
    EVALUATION_INTERVAL = int(os.environ.get('EVALUATION_INTERVAL', 3600))  # 1 hour
    HOLDOUT_TRACKERS = os.environ.get('HOLDOUT_TRACKERS', 'https://tracker1.example.com/metrics,https://tracker2.example.com/collect').split(',')
    
    # Swarm Network Configuration
    SWARM_COORDINATOR_HOST = os.environ.get('SWARM_COORDINATOR_HOST') or 'localhost:50051'
    SWARM_REPORT_INTERVAL = int(os.environ.get('SWARM_REPORT_INTERVAL', 60))  # 60 seconds
    SWARM_AGGREGATION_INTERVAL = int(os.environ.get('SWARM_AGGREGATION_INTERVAL', 300))  # 5 minutes
    
    # Optimization Configuration
    MAX_CPU_USAGE = float(os.environ.get('MAX_CPU_USAGE', 70.0))
    MAX_MEMORY_USAGE = float(os.environ.get('MAX_MEMORY_USAGE', 80.0))
    TARGET_REQUEST_RATE = int(os.environ.get('TARGET_REQUEST_RATE', 50))  # requests per second
    AUTO_START_SERVICES = os.environ.get('AUTO_START_SERVICES', 'false').lower() == 'true'
    
    # Image Poisoning Configuration
    IMAGE_POISONING_EPSILON_LOW = float(os.environ.get('IMAGE_POISONING_EPSILON_LOW', 0.01))
    IMAGE_POISONING_EPSILON_MEDIUM = float(os.environ.get('IMAGE_POISONING_EPSILON_MEDIUM', 0.015))
    IMAGE_POISONING_EPSILON_HIGH = float(os.environ.get('IMAGE_POISONING_EPSILON_HIGH', 0.02))
    DFT_WATERMARK_STRENGTH = float(os.environ.get('DFT_WATERMARK_STRENGTH', 0.08))
    
    # Security Configuration
    CSRF_ENABLED = os.environ.get('CSRF_ENABLED', 'false').lower() == 'true'
    SESSION_COOKIE_SECURE = os.environ.get('SESSION_COOKIE_SECURE', 'false').lower() == 'true'
    SESSION_COOKIE_HTTPONLY = os.environ.get('SESSION_COOKIE_HTTPONLY', 'true').lower() == 'true'
    SESSION_COOKIE_SAMESITE = os.environ.get('SESSION_COOKIE_SAMESITE', 'Lax')
    
    # Logging Configuration
    LOG_LEVEL = os.environ.get('LOG_LEVEL', 'INFO')
    LOG_FILE = os.environ.get('LOG_FILE', 'styx_feature_space.log')
    
    # Database Configuration
    DATABASE_URL = os.environ.get('DATABASE_URL') or 'sqlite:///users.db'
    
    # Firebase Configuration (Maintained for Authentication)
    FIREBASE_SERVICE_ACCOUNT_PATH = os.environ.get('FIREBASE_SERVICE_ACCOUNT_PATH')
    FIREBASE_CONFIG_JSON = os.environ.get('FIREBASE_CONFIG_JSON')
    FIREBASE_WEB_API_KEY = os.environ.get('FIREBASE_WEB_API_KEY')
    FIREBASE_PROJECT_ID = os.environ.get('FIREBASE_PROJECT_ID')
    FIREBASE_AUTH_DOMAIN = os.environ.get('FIREBASE_AUTH_DOMAIN')
    
    # OAuth Provider Configuration (Maintained)
    GOOGLE_CLIENT_ID = os.environ.get('GOOGLE_CLIENT_ID')
    GOOGLE_CLIENT_SECRET = os.environ.get('GOOGLE_CLIENT_SECRET')
    MICROSOFT_CLIENT_ID = os.environ.get('MICROSOFT_CLIENT_ID')
    MICROSOFT_CLIENT_SECRET = os.environ.get('MICROSOFT_CLIENT_SECRET')
    APPLE_CLIENT_ID = os.environ.get('APPLE_CLIENT_ID')
    APPLE_CLIENT_SECRET = os.environ.get('APPLE_CLIENT_SECRET')
    
    # UI Configuration
    DEFAULT_THEME = os.environ.get('DEFAULT_THEME', 'dark')
    ENABLE_DARK_MODE = os.environ.get('ENABLE_DARK_MODE', 'true').lower() == 'true'
    
    # Forensics Configuration
    FORENSICS_DB_PATH = os.environ.get('FORENSICS_DB_PATH') or 'forensics_data.db'
    DEFAULT_REPORT_DAYS = int(os.environ.get('DEFAULT_REPORT_DAYS', 7))
    
    @staticmethod
    def init_app(app):
        os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)
        os.makedirs(Config.POISONED_FOLDER, exist_ok=True)
        os.makedirs('static/reports', exist_ok=True)

        # safe mkdir for feature DB
        feat_dir = os.path.dirname(Config.FEATURE_DB_PATH)
        if feat_dir:
            os.makedirs(feat_dir, exist_ok=True)

        forensic_dir = os.path.dirname(Config.FORENSICS_DB_PATH)
        if forensic_dir:
            os.makedirs(forensic_dir, exist_ok=True)

class DevelopmentConfig(Config):
    """Development configuration"""
    DEBUG = True
    TESTING = False
    LOG_LEVEL = 'DEBUG'
    AUTO_START_SERVICES = True

class ProductionConfig(Config):
    """Production configuration"""
    DEBUG = False
    TESTING = False
    SESSION_COOKIE_SECURE = True
    CSRF_ENABLED = True
    LOG_LEVEL = 'WARNING'
    AUTO_START_SERVICES = True

class TestingConfig(Config):
    """Testing configuration"""
    DEBUG = True
    TESTING = True
    WTF_CSRF_ENABLED = False
    UPLOAD_FOLDER = 'test_uploads'
    POISONED_FOLDER = 'test_poisoned'
    FEATURE_DB_PATH = 'test_traffic_features.db'
    FORENSICS_DB_PATH = 'test_forensics_data.db'
    AUTO_START_SERVICES = False

# Configuration dictionary
config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    'default': DevelopmentConfig
}

def get_config():
    """Get configuration based on environment"""
    env = os.environ.get('STYX_ENV', 'development')
    return config.get(env, config['default'])