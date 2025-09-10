# config.py - Production Configuration Management for Enhanced Article Writer
import os
from pathlib import Path
from typing import Dict, Any, Optional
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

class Config:
    """Base configuration class"""
    
    # Application settings
    APP_NAME = "Enhanced Article Writer System"
    APP_VERSION = "2.0.0"
    
    # Deployment mode
    DEPLOYMENT_MODE = os.getenv("DEPLOYMENT_MODE", "production")
    DEBUG = os.getenv("DEBUG", "false").lower() == "true"
    
    # API Configuration
    ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
    SERPER_API_KEY = os.getenv("SERPER_API_KEY")
    
    # Database Configuration
    DATABASE_PATH = os.getenv("DATABASE_PATH", "data/article_writer.db")
    
    # Storage Configuration
    BASE_STORAGE_PATH = os.getenv("BASE_STORAGE_PATH", ".")
    
    # Rate Limiting and Timeouts
    MAX_API_CALLS_PER_DAY = int(os.getenv("MAX_API_CALLS_PER_DAY", "1000"))
    MAX_TOKENS_PER_DAY = int(os.getenv("MAX_TOKENS_PER_DAY", "500000"))
    API_TIMEOUT_SECONDS = int(os.getenv("API_TIMEOUT_SECONDS", "120"))
    
    # File Upload Limits
    MAX_FILE_SIZE_MB = int(os.getenv("MAX_FILE_SIZE_MB", "10"))
    SUPPORTED_FILE_TYPES = ['.txt', '.md', '.pdf', '.docx']
    
    # Background Task Configuration
    BACKGROUND_TASK_TIMEOUT = int(os.getenv("BACKGROUND_TASK_TIMEOUT", "300"))  # 5 minutes
    
    # Logging Configuration
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
    LOG_FILE = os.getenv("LOG_FILE", "./logs/system.log")
    
    # Performance Settings
    PARAGRAPH_BATCH_SIZE = int(os.getenv("PARAGRAPH_BATCH_SIZE", "1"))
    FLOW_OPTIMIZATION = os.getenv("FLOW_OPTIMIZATION", "true").lower() == "true"
    USE_CACHING = os.getenv("USE_CACHING", "true").lower() == "true"
    
    # Cache settings
    CACHE_DURATION_HOURS = int(os.getenv("CACHE_DURATION_HOURS", "24"))
    MAX_CACHE_SIZE_MB = int(os.getenv("MAX_CACHE_SIZE_MB", "100"))
    
    # Cleanup settings
    CLEANUP_INTERVAL_HOURS = int(os.getenv("CLEANUP_INTERVAL_HOURS", "6"))
    MAX_RECORD_AGE_HOURS = int(os.getenv("MAX_RECORD_AGE_HOURS", "72"))
    
    @classmethod
    def validate_config(cls) -> Dict[str, Any]:
        """Validate configuration and return status"""
        issues = []
        warnings = []
        
        # Check required API keys
        if not cls.ANTHROPIC_API_KEY:
            issues.append("ANTHROPIC_API_KEY is required for full functionality")
        
        if not cls.SERPER_API_KEY:
            warnings.append("SERPER_API_KEY not found - web search will be limited")
        
        # Check file paths
        try:
            Path(cls.DATABASE_PATH).parent.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            issues.append(f"Cannot create database directory: {e}")
        
        try:
            Path(cls.LOG_FILE).parent.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            warnings.append(f"Cannot create log directory: {e}")
        
        # Check storage path
        try:
            storage_path = Path(cls.BASE_STORAGE_PATH)
            if not storage_path.exists():
                storage_path.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            issues.append(f"Cannot access storage path: {e}")
        
        # Validate numeric settings
        if cls.MAX_FILE_SIZE_MB <= 0 or cls.MAX_FILE_SIZE_MB > 50:
            warnings.append("MAX_FILE_SIZE_MB should be between 1-50 MB")
        
        if cls.API_TIMEOUT_SECONDS < 30 or cls.API_TIMEOUT_SECONDS > 300:
            warnings.append("API_TIMEOUT_SECONDS should be between 30-300 seconds")
        
        return {
            "valid": len(issues) == 0,
            "issues": issues,
            "warnings": warnings,
            "config": {
                "app_name": cls.APP_NAME,
                "version": cls.APP_VERSION,
                "deployment_mode": cls.DEPLOYMENT_MODE,
                "debug": cls.DEBUG,
                "has_anthropic_key": bool(cls.ANTHROPIC_API_KEY),
                "has_serper_key": bool(cls.SERPER_API_KEY),
                "database_path": cls.DATABASE_PATH,
                "storage_path": cls.BASE_STORAGE_PATH
            }
        }
    
    @classmethod
    def get_environment_info(cls) -> Dict[str, Any]:
        """Get information about the environment"""
        return {
            "python_version": os.sys.version,
            "working_directory": os.getcwd(),
            "environment_variables": {
                "DEPLOYMENT_MODE": cls.DEPLOYMENT_MODE,
                "DEBUG": cls.DEBUG,
                "DATABASE_PATH": cls.DATABASE_PATH,
                "BASE_STORAGE_PATH": cls.BASE_STORAGE_PATH
            }
        }

class DevelopmentConfig(Config):
    """Development configuration"""
    
    DEBUG = True
    DEPLOYMENT_MODE = "development"
    
    # Shorter timeouts for development
    API_TIMEOUT_SECONDS = 60
    BACKGROUND_TASK_TIMEOUT = 180
    
    # More frequent cleanup for testing
    CLEANUP_INTERVAL_HOURS = 1
    MAX_RECORD_AGE_HOURS = 24
    
    # Smaller limits for testing
    MAX_API_CALLS_PER_DAY = 100
    MAX_TOKENS_PER_DAY = 50000

class ProductionConfig(Config):
    """Production configuration for shared hosting"""
    
    DEBUG = False
    DEPLOYMENT_MODE = "production"
    
    # Optimized for shared hosting constraints
    API_TIMEOUT_SECONDS = 120
    BACKGROUND_TASK_TIMEOUT = 300
    
    # Conservative rate limits
    MAX_API_CALLS_PER_DAY = 1000
    MAX_TOKENS_PER_DAY = 500000
    
    # Production cleanup schedule
    CLEANUP_INTERVAL_HOURS = 6
    MAX_RECORD_AGE_HOURS = 72
    
    # Production file limits
    MAX_FILE_SIZE_MB = 10

class TestingConfig(Config):
    """Testing configuration"""
    
    DEBUG = True
    DEPLOYMENT_MODE = "testing"
    
    # Use in-memory database for testing
    DATABASE_PATH = ":memory:"
    
    # Faster cleanup for tests
    CLEANUP_INTERVAL_HOURS = 1
    MAX_RECORD_AGE_HOURS = 1
    
    # Lower limits for testing
    MAX_API_CALLS_PER_DAY = 10
    MAX_TOKENS_PER_DAY = 5000

# Configuration factory
def get_config() -> Config:
    """Get configuration based on environment"""
    mode = os.getenv("DEPLOYMENT_MODE", "production").lower()
    
    if mode == "development":
        return DevelopmentConfig()
    elif mode == "testing":
        return TestingConfig()
    else:
        return ProductionConfig()

# Shared hosting optimizations
class SharedHostingOptimizations:
    """Optimizations specific to shared hosting environments"""
    
    @staticmethod
    def get_optimization_settings() -> Dict[str, Any]:
        """Get optimization settings for shared hosting"""
        return {
            # Process management
            "max_workers": 2,  # Conservative for shared hosting
            "worker_timeout": 120,  # 2 minutes max per request
            
            # Memory management
            "max_memory_mb": 256,  # Conservative memory limit
            "enable_gc": True,  # Enable garbage collection
            
            # Request handling
            "request_timeout": 90,  # Shorter timeout for web requests
            "keep_alive": False,  # Disable keep-alive for shared hosting
            
            # Caching
            "enable_file_cache": True,
            "cache_max_size": 50,  # 50MB max cache
            
            # Database
            "db_pool_size": 1,  # Single connection for SQLite
            "db_timeout": 30,
            
            # Logging
            "log_rotation": True,
            "max_log_size_mb": 10,
            "max_log_files": 3,
            
            # Background tasks
            "sync_background_tasks": True,  # Convert async to sync for shared hosting
            "task_queue_size": 10,
        }
    
    @staticmethod
    def apply_optimizations():
        """Apply shared hosting optimizations"""
        try:
            import gc
            import threading
            
            # Enable garbage collection
            gc.enable()
            
            # Set threading limits
            threading.stack_size(262144)  # 256KB stack size
            
            return True
        except Exception as e:
            print(f"Warning: Could not apply all optimizations: {e}")
            return False

# Environment detection
def detect_environment() -> str:
    """Detect the current environment"""
    
    # Check for common shared hosting indicators
    if any(indicator in os.environ.get('SERVER_SOFTWARE', '').lower() 
           for indicator in ['apache', 'nginx', 'fcgi']):
        return "shared_hosting"
    
    # Check for development indicators
    if os.path.exists('.git') or os.environ.get('DEBUG') == 'true':
        return "development"
    
    # Check for specific hosting providers
    if 'dreamhost' in os.environ.get('SERVER_NAME', '').lower():
        return "dreamhost"
    
    return "unknown"

# Configuration validation and setup
def setup_production_environment():
    """Set up production environment with validation"""
    
    config = get_config()
    validation_result = config.validate_config()
    
    if not validation_result["valid"]:
        print("Configuration validation failed:")
        for issue in validation_result["issues"]:
            print(f"  ❌ {issue}")
        return False
    
    if validation_result["warnings"]:
        print("Configuration warnings:")
        for warning in validation_result["warnings"]:
            print(f"  ⚠️  {warning}")
    
    # Apply shared hosting optimizations
    if detect_environment() in ["shared_hosting", "dreamhost"]:
        SharedHostingOptimizations.apply_optimizations()
        print("✅ Applied shared hosting optimizations")
    
    print("✅ Production environment setup complete")
    return True

# Export main configuration
config = get_config()

# Export key settings for easy access
DATABASE_PATH = config.DATABASE_PATH
BASE_STORAGE_PATH = config.BASE_STORAGE_PATH
API_TIMEOUT = config.API_TIMEOUT_SECONDS
MAX_FILE_SIZE = config.MAX_FILE_SIZE_MB * 1024 * 1024  # Convert to bytes
DEBUG_MODE = config.DEBUG