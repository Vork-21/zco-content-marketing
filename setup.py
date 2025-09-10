#!/usr/bin/env python3
# setup.py - Installation and Setup Script for Enhanced Article Writer
import os
import sys
import subprocess
import sqlite3
from pathlib import Path
from datetime import datetime
import json

def print_header(title):
    """Print formatted header"""
    print("\n" + "="*60)
    print(f"  {title}")
    print("="*60)

def print_step(step, description):
    """Print formatted step"""
    print(f"\n[{step}] {description}")

def print_success(message):
    """Print success message"""
    print(f"✅ {message}")

def print_warning(message):
    """Print warning message"""
    print(f"⚠️  {message}")

def print_error(message):
    """Print error message"""
    print(f"❌ {message}")

def check_python_version():
    """Check if Python version is compatible"""
    print_step(1, "Checking Python version")
    
    version = sys.version_info
    required = (3, 8)
    
    if version >= required:
        print_success(f"Python {version.major}.{version.minor}.{version.micro} - Compatible")
        return True
    else:
        print_error(f"Python {version.major}.{version.minor} - Requires Python {required[0]}.{required[1]}+")
        return False

def create_directory_structure():
    """Create required directory structure"""
    print_step(2, "Creating directory structure")
    
    directories = [
        'logs',
        'outputs',
        'outputs/articles', 
        'rag_databases',
        'uploads',
        'data',
        'cache',
        'temp',
        'backups'
    ]
    
    created_count = 0
    for directory in directories:
        path = Path(directory)
        try:
            path.mkdir(parents=True, exist_ok=True)
            
            # Create .gitkeep file to preserve directory in git
            gitkeep = path / '.gitkeep'
            if not gitkeep.exists():
                gitkeep.touch()
            
            created_count += 1
            
        except Exception as e:
            print_warning(f"Could not create directory {directory}: {e}")
    
    print_success(f"Created {created_count}/{len(directories)} directories")
    return created_count == len(directories)

def check_dependencies():
    """Check if required dependencies are installed"""
    print_step(3, "Checking dependencies")
    
    # Required packages with import names
    required_packages = [
        ('fastapi', 'fastapi'),
        ('uvicorn', 'uvicorn'),
        ('pydantic', 'pydantic'),
        ('a2wsgi', 'a2wsgi'),
        ('flup6', 'flup'),
        ('aiohttp', 'aiohttp'),
        ('requests', 'requests'),
        ('python-dotenv', 'dotenv'),
        ('PyPDF2', 'PyPDF2'),
        ('python-docx', 'docx'),
        ('chromadb', 'chromadb'),
        ('sentence-transformers', 'sentence_transformers'),
        ('tiktoken', 'tiktoken'),
        ('numpy', 'numpy'),
        ('pandas', 'pandas')
    ]
    
    missing_packages = []
    installed_count = 0
    
    for package_name, import_name in required_packages:
        try:
            __import__(import_name)
            print_success(f"{package_name}")
            installed_count += 1
        except ImportError:
            print_error(f"{package_name} - Not installed")
            missing_packages.append(package_name)
    
    print(f"\nInstalled: {installed_count}/{len(required_packages)} packages")
    
    if missing_packages:
        print_warning("Missing packages:")
        for package in missing_packages:
            print(f"  - {package}")
        print("\nTo install missing packages:")
        print(f"pip install --user {' '.join(missing_packages)}")
        return False
    
    return True

def check_environment_file():
    """Check for .env file and required variables"""
    print_step(4, "Checking environment configuration")
    
    env_file = Path('.env')
    
    if not env_file.exists():
        print_warning(".env file not found")
        
        # Create sample .env file
        sample_env = """# Enhanced Article Writer System - Environment Configuration
# Copy this file to .env and add your actual values

# REQUIRED: Anthropic Claude API Key
# Get from: https://console.anthropic.com/
ANTHROPIC_API_KEY=

# REQUIRED: Serper API Key for Web Search
# Get from: https://serper.dev/
SERPER_API_KEY=

# Database Configuration
DATABASE_PATH=./data/article_writer.db

# Storage Configuration
BASE_STORAGE_PATH=.

# Optional: API Rate Limiting
MAX_API_CALLS_PER_DAY=1000
MAX_TOKENS_PER_DAY=500000

# Optional: Performance Settings
DEPLOYMENT_MODE=production
DEBUG=false
API_TIMEOUT_SECONDS=120
MAX_FILE_SIZE_MB=10

# Optional: Logging Configuration
LOG_LEVEL=INFO
LOG_FILE=./logs/system.log

# Optional: Cleanup Settings
CLEANUP_INTERVAL_HOURS=6
MAX_RECORD_AGE_HOURS=72
"""
        
        try:
            with open('.env.example', 'w') as f:
                f.write(sample_env)
            print_success("Created .env.example file")
            print("Please copy .env.example to .env and configure your API keys")
        except Exception as e:
            print_error(f"Could not create .env.example: {e}")
        
        return False
    
    # Check for required environment variables
    from dotenv import load_dotenv
    load_dotenv()
    
    required_vars = ['ANTHROPIC_API_KEY']
    optional_vars = ['SERPER_API_KEY', 'DATABASE_PATH', 'BASE_STORAGE_PATH']
    
    missing_required = []
    missing_optional = []
    
    for var in required_vars:
        if not os.getenv(var):
            missing_required.append(var)
        else:
            print_success(f"{var} configured")
    
    for var in optional_vars:
        if not os.getenv(var):
            missing_optional.append(var)
        else:
            print_success(f"{var} configured")
    
    if missing_required:
        print_error("Missing required environment variables:")
        for var in missing_required:
            print(f"  - {var}")
        return False
    
    if missing_optional:
        print_warning("Missing optional environment variables:")
        for var in missing_optional:
            print(f"  - {var}")
    
    return True

def initialize_database():
    """Initialize the database"""
    print_step(5, "Initializing database")
    
    try:
        # Import database module
        from database import get_database
        
        # Initialize database
        db = get_database()
        
        # Test database operations
        stats = db.get_database_stats()
        
        print_success(f"Database initialized: {stats.get('database_path', 'Unknown path')}")
        print_success(f"Database size: {stats.get('database_size_bytes', 0)} bytes")
        
        return True
        
    except Exception as e:
        print_error(f"Database initialization failed: {e}")
        return False

def initialize_storage():
    """Initialize storage manager"""
    print_step(6, "Initializing storage system")
    
    try:
        # Import storage module
        from storage_manager import get_storage_manager
        
        # Initialize storage
        storage = get_storage_manager()
        
        # Test storage operations
        stats = storage.get_storage_stats()
        
        print_success(f"Storage initialized: {stats.get('base_path', 'Unknown path')}")
        
        # Print directory status
        for name, info in stats.get('directories', {}).items():
            if info.get('exists'):
                print_success(f"  {name}: {info.get('file_count', 0)} files")
            else:
                print_warning(f"  {name}: not accessible")
        
        return True
        
    except Exception as e:
        print_error(f"Storage initialization failed: {e}")
        return False

def test_wsgi_adapter():
    """Test WSGI adapter functionality"""
    print_step(7, "Testing WSGI adapter")
    
    try:
        # Import WSGI adapter
        from wsgi_adapter import create_wsgi_app, test_dependencies, test_fastapi_import
        
        # Test dependencies
        deps_ok, deps_error = test_dependencies()
        if not deps_ok:
            print_error(f"Dependencies test failed: {deps_error}")
            return False
        
        # Test FastAPI import
        app_ok, app_error = test_fastapi_import()
        if not app_ok:
            print_error(f"FastAPI import failed: {app_error}")
            return False
        
        # Test WSGI app creation
        wsgi_app = create_wsgi_app()
        if wsgi_app:
            print_success("WSGI adapter created successfully")
            return True
        else:
            print_error("WSGI adapter creation failed")
            return False
        
    except Exception as e:
        print_error(f"WSGI adapter test failed: {e}")
        return False

def validate_configuration():
    """Validate system configuration"""
    print_step(8, "Validating configuration")
    
    try:
        # Import config module
        from config import get_config
        
        config = get_config()
        validation_result = config.validate_config()
        
        if validation_result["valid"]:
            print_success("Configuration validation passed")
            
            # Print configuration summary
            config_info = validation_result["config"]
            print(f"  App: {config_info['app_name']} v{config_info['version']}")
            print(f"  Mode: {config_info['deployment_mode']}")
            print(f"  Debug: {config_info['debug']}")
            print(f"  Anthropic API: {'✅' if config_info['has_anthropic_key'] else '❌'}")
            print(f"  Serper API: {'✅' if config_info['has_serper_key'] else '⚠️'}")
            
        else:
            print_error("Configuration validation failed")
            for issue in validation_result["issues"]:
                print(f"  - {issue}")
        
        if validation_result["warnings"]:
            print_warning("Configuration warnings:")
            for warning in validation_result["warnings"]:
                print(f"  - {warning}")
        
        return validation_result["valid"]
        
    except Exception as e:
        print_error(f"Configuration validation failed: {e}")
        return False

def test_system_functionality():
    """Test basic system functionality"""
    print_step(9, "Testing system functionality")
    
    try:
        # Test database operations
        from database import get_database
        db = get_database()
        
        # Test adding and retrieving a test record
        test_ref = {
            "id": "test_setup_ref",
            "filename": "test.txt",
            "file_type": ".txt",
            "content_preview": "Test content",
            "full_content": "This is test content for setup validation",
            "word_count": 8,
            "char_count": 45,
            "status": "ready"
        }
        
        success = db.add_tonal_reference(test_ref)
        if success:
            retrieved = db.get_tonal_reference("test_setup_ref")
            if retrieved:
                print_success("Database read/write test passed")
                # Clean up test record
                db.remove_tonal_reference("test_setup_ref")
            else:
                print_error("Database read test failed")
                return False
        else:
            print_error("Database write test failed")
            return False
        
        # Test storage operations
        from storage_manager import get_storage_manager
        storage = get_storage_manager()
        
        # Test file storage
        test_storage = storage.save_tonal_reference(
            ref_id="test_setup_storage",
            filename="test_storage.txt",
            content="Test storage content",
            file_type=".txt"
        )
        
        if test_storage:
            print_success("Storage write test passed")
            
            # Test retrieval
            retrieved_content = storage.get_tonal_reference_content("test_setup_storage")
            if retrieved_content == "Test storage content":
                print_success("Storage read test passed")
                # Clean up test files
                storage.remove_tonal_reference_files("test_setup_storage")
            else:
                print_error("Storage read test failed")
                return False
        else:
            print_error("Storage write test failed")
            return False
        
        return True
        
    except Exception as e:
        print_error(f"System functionality test failed: {e}")
        return False

def create_deployment_info():
    """Create deployment information file"""
    print_step(10, "Creating deployment information")
    
    try:
        deployment_info = {
            "setup_completed": datetime.now().isoformat(),
            "python_version": sys.version,
            "platform": sys.platform,
            "setup_version": "2.0.0",
            "components": {
                "database": "SQLite with persistent storage",
                "storage": "File-based with organized directories",
                "wsgi_bridge": "a2wsgi for FastAPI to FCGI",
                "web_server": "Apache with FCGI"
            },
            "features": [
                "Persistent cross-session storage",
                "File upload for tonal reference",
                "ASGI to WSGI bridge for deployment",
                "Automatic cleanup and maintenance",
                "Enhanced error handling and logging",
                "Production optimizations for shared hosting"
            ]
        }
        
        with open('deployment_info.json', 'w') as f:
            json.dump(deployment_info, f, indent=2)
        
        print_success("Created deployment_info.json")
        return True
        
    except Exception as e:
        print_error(f"Could not create deployment info: {e}")
        return False

def main():
    """Main setup function"""
    print_header("Enhanced Article Writer System - Setup & Installation")
    print("This script will set up and validate your production deployment.")
    
    steps = [
        ("Python Version", check_python_version),
        ("Directory Structure", create_directory_structure),
        ("Dependencies", check_dependencies),
        ("Environment Config", check_environment_file),
        ("Database", initialize_database),
        ("Storage System", initialize_storage),
        ("WSGI Adapter", test_wsgi_adapter),
        ("Configuration", validate_configuration),
        ("System Tests", test_system_functionality),
        ("Deployment Info", create_deployment_info)
    ]
    
    passed_steps = 0
    total_steps = len(steps)
    
    for step_name, step_function in steps:
        try:
            if step_function():
                passed_steps += 1
            else:
                print_warning(f"{step_name} step had issues")
        except Exception as e:
            print_error(f"{step_name} step failed: {e}")
    
    print_header("Setup Complete")
    print(f"Passed: {passed_steps}/{total_steps} steps")
    
    if passed_steps == total_steps:
        print_success("🎉 All setup steps completed successfully!")
        print("\nNext steps:")
        print("1. Configure your .env file with API keys")
        print("2. Upload files via FCGI: app.fcgi")
        print("3. Configure Apache with .htaccess")
        print("4. Test your deployment")
        
        print("\nDeployment checklist:")
        print("✅ Python dependencies installed")
        print("✅ Directory structure created")
        print("✅ Database initialized")
        print("✅ Storage system ready")
        print("✅ WSGI adapter configured")
        print("✅ System functionality tested")
        
    else:
        print_warning("Setup completed with issues. Please review the errors above.")
        print("\nCommon solutions:")
        print("- Install missing dependencies: pip install --user -r requirements.txt")
        print("- Create and configure .env file with your API keys")
        print("- Check file permissions for directories")
        print("- Ensure Python 3.8+ is being used")
    
    return passed_steps == total_steps

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)