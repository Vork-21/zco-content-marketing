# wsgi_adapter.py - ASGI to WSGI Bridge for FastAPI on Shared Hosting
import os
import sys
import asyncio
import threading
from typing import Any, Dict, List, Callable
import logging
from datetime import datetime

# Configure logging for the adapter
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('logs/wsgi_adapter.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

def create_wsgi_app():
    """
    Create WSGI application from FastAPI using a2wsgi bridge
    
    This function handles the conversion from ASGI (FastAPI) to WSGI (FCGI)
    and manages the event loop properly for shared hosting environments.
    """
    try:
        # Import the FastAPI app
        from production_main import app as fastapi_app
        
        # Import a2wsgi for ASGI to WSGI conversion
        from a2wsgi import WSGIAdapter
        
        logger.info("Creating WSGI adapter for FastAPI application")
        
        # Create the WSGI adapter with optimized settings for shared hosting
        wsgi_app = WSGIAdapter(
            fastapi_app,
            # Optimize for shared hosting constraints
            lifespan_timeout=30,  # Shorter timeout for shared hosting
            startup_timeout=30,   # Reasonable startup time
            shutdown_timeout=10   # Quick shutdown
        )
        
        logger.info("WSGI adapter created successfully")
        return wsgi_app
        
    except ImportError as e:
        logger.error(f"Failed to import required modules: {e}")
        return create_fallback_wsgi_app(f"Import error: {e}")
    
    except Exception as e:
        logger.error(f"Failed to create WSGI adapter: {e}")
        return create_fallback_wsgi_app(f"Configuration error: {e}")

def create_fallback_wsgi_app(error_message: str):
    """
    Create a fallback WSGI application that shows error information
    """
    def fallback_app(environ: Dict[str, Any], start_response: Callable):
        """Simple WSGI app that returns error information"""
        
        path = environ.get('PATH_INFO', '/')
        method = environ.get('REQUEST_METHOD', 'GET')
        
        # Serve a simple error page
        if path == '/' or path == '/health':
            status = '500 Internal Server Error'
            headers = [
                ('Content-type', 'text/html; charset=utf-8'),
                ('Cache-Control', 'no-cache')
            ]
            start_response(status, headers)
            
            error_html = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Enhanced Article Writer - Configuration Error</title>
    <style>
        body {{ 
            font-family: Arial, sans-serif; 
            max-width: 800px; 
            margin: 50px auto; 
            padding: 20px;
            background: #f5f5f5;
        }}
        .container {{
            background: white;
            padding: 30px;
            border-radius: 10px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }}
        .error {{ 
            color: #d32f2f; 
            background: #ffebee; 
            padding: 15px; 
            border-radius: 5px; 
            margin: 20px 0;
        }}
        .info {{
            color: #1976d2;
            background: #e3f2fd;
            padding: 15px;
            border-radius: 5px;
            margin: 20px 0;
        }}
        .code {{
            background: #f5f5f5;
            padding: 10px;
            border-radius: 5px;
            font-family: monospace;
            margin: 10px 0;
        }}
        h1 {{ color: #333; }}
        ul {{ line-height: 1.6; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>🔧 Enhanced Article Writer - Configuration Error</h1>
        
        <div class="error">
            <strong>Error:</strong> {error_message}
        </div>
        
        <div class="info">
            <strong>System Status:</strong> The application failed to start properly. 
            This is likely a configuration or dependency issue.
        </div>
        
        <h2>Troubleshooting Steps</h2>
        
        <h3>1. Install Dependencies</h3>
        <div class="code">
            pip install --user -r requirements.txt
        </div>
        
        <h3>2. Check Required Files</h3>
        <ul>
            <li><strong>production_main.py</strong> - Main application file</li>
            <li><strong>database.py</strong> - Database management</li>
            <li><strong>storage_manager.py</strong> - File storage</li>
            <li><strong>.env</strong> - Environment configuration</li>
            <li><strong>requirements.txt</strong> - Python dependencies</li>
        </ul>
        
        <h3>3. Environment Configuration</h3>
        <p>Create a <code>.env</code> file with:</p>
        <div class="code">
            ANTHROPIC_API_KEY=your_api_key_here<br>
            SERPER_API_KEY=your_serper_key_here
        </div>
        
        <h3>4. Directory Permissions</h3>
        <p>Ensure the following directories are writable:</p>
        <ul>
            <li>logs/</li>
            <li>data/</li>
            <li>uploads/</li>
            <li>outputs/</li>
            <li>cache/</li>
        </ul>
        
        <h3>5. Check Logs</h3>
        <p>Review these log files for detailed error information:</p>
        <ul>
            <li><code>logs/fcgi_error.log</code></li>
            <li><code>logs/wsgi_adapter.log</code></li>
        </ul>
        
        <h3>6. Test Local Setup</h3>
        <div class="code">
            python production_main.py
        </div>
        
        <div class="info">
            <strong>Need Help?</strong> If the issue persists after following these steps, 
            check the error logs for specific details or contact technical support.
        </div>
        
        <hr>
        <p><small>
            Enhanced Article Writer System - Production Mode<br>
            Error logged at: {datetime.now().isoformat()}<br>
            Path: {path} | Method: {method}
        </small></p>
    </div>
</body>
</html>
            """
            
            return [error_html.encode('utf-8')]
        
        # For API endpoints, return JSON error
        elif path.startswith('/api/'):
            status = '500 Internal Server Error'
            headers = [
                ('Content-type', 'application/json'),
                ('Cache-Control', 'no-cache')
            ]
            start_response(status, headers)
            
            error_response = {
                "success": False,
                "error": "Server configuration error",
                "detail": error_message,
                "timestamp": datetime.now().isoformat(),
                "status": "misconfigured"
            }
            
            return [json.dumps(error_response).encode('utf-8')]
        
        # For other paths, redirect to main page
        else:
            status = '302 Found'
            headers = [('Location', '/')]
            start_response(status, headers)
            return [b'']
    
    return fallback_app

def test_fastapi_import():
    """
    Test if FastAPI application can be imported and initialized
    """
    try:
        from production_main import app as fastapi_app
        logger.info("FastAPI application imported successfully")
        
        # Test if the app has basic attributes
        if hasattr(fastapi_app, 'routes'):
            logger.info(f"FastAPI app has {len(fastapi_app.routes)} routes")
        
        return True, None
        
    except ImportError as e:
        error_msg = f"Cannot import FastAPI application: {e}"
        logger.error(error_msg)
        return False, error_msg
    
    except Exception as e:
        error_msg = f"Error testing FastAPI import: {e}"
        logger.error(error_msg)
        return False, error_msg

def test_dependencies():
    """
    Test if all required dependencies are available
    """
    required_packages = [
        ('fastapi', 'FastAPI web framework'),
        ('a2wsgi', 'ASGI to WSGI adapter'),
        ('flup', 'FCGI server'),
        ('sqlite3', 'Database support'),
        ('aiohttp', 'HTTP client for API calls')
    ]
    
    missing_packages = []
    
    for package, description in required_packages:
        try:
            if package == 'flup':
                from flup.server.fcgi import WSGIServer
            else:
                __import__(package)
            logger.info(f"✓ {package} - {description}")
        except ImportError:
            missing_packages.append((package, description))
            logger.error(f"✗ {package} - {description}")
    
    if missing_packages:
        error_msg = "Missing required packages: " + ", ".join([pkg for pkg, _ in missing_packages])
        return False, error_msg
    
    return True, None

def initialize_wsgi_environment():
    """
    Initialize the environment for WSGI deployment
    """
    try:
        # Set up environment variables if not already set
        if not os.getenv('PYTHONPATH'):
            current_dir = os.path.dirname(os.path.abspath(__file__))
            os.environ['PYTHONPATH'] = current_dir
        
        # Initialize logging directory
        log_dir = os.path.join(os.path.dirname(__file__), 'logs')
        os.makedirs(log_dir, exist_ok=True)
        
        # Test dependencies
        deps_ok, deps_error = test_dependencies()
        if not deps_ok:
            return False, deps_error
        
        # Test FastAPI import
        app_ok, app_error = test_fastapi_import()
        if not app_ok:
            return False, app_error
        
        logger.info("WSGI environment initialized successfully")
        return True, None
        
    except Exception as e:
        error_msg = f"Failed to initialize WSGI environment: {e}"
        logger.error(error_msg)
        return False, error_msg

# Initialize on import
try:
    import json  # Import json for fallback error responses
    
    # Run initialization
    init_success, init_error = initialize_wsgi_environment()
    
    if not init_success:
        logger.error(f"WSGI adapter initialization failed: {init_error}")
    else:
        logger.info("WSGI adapter module loaded successfully")
        
except Exception as e:
    logger.error(f"Critical error in WSGI adapter module: {e}")

# Export the main function
__all__ = ['create_wsgi_app']