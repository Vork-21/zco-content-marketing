#!/usr/bin/env python3
import sys, os
import site

# Add user site-packages to path
site.addsitedir(os.path.expanduser('~/.local/lib/python3.10/site-packages'))

# Add current directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Create necessary directories for the application
required_dirs = ['logs', 'outputs', 'outputs/articles', 'rag_databases', 'uploads', 'data', 'cache', 'temp']
base_dir = os.path.dirname(os.path.abspath(__file__))

for directory in required_dirs:
    dir_path = os.path.join(base_dir, directory)
    if not os.path.exists(dir_path):
        try:
            os.makedirs(dir_path)
        except Exception as e:
            pass  # Continue if directory creation fails

# Set up error logging
log_dir = os.path.join(base_dir, 'logs')
error_log = os.path.join(log_dir, 'fcgi_error.log')

def log_error(message, exception=None):
    """Log errors to file with timestamp"""
    try:
        import traceback
        from datetime import datetime
        
        with open(error_log, 'a') as f:
            f.write(f"\n\n--- Error at {datetime.now().isoformat()} ---\n")
            f.write(f"Message: {message}\n")
            if exception:
                f.write(f"Exception: {str(exception)}\n")
                f.write(traceback.format_exc())
            f.write("\n" + "="*50 + "\n")
    except:
        pass  # Fail silently if logging fails

try:
    # Import FCGI server
    from flup.server.fcgi import WSGIServer
    
    # Import the ASGI to WSGI adapter
    from wsgi_adapter import create_wsgi_app
    
    # Create WSGI application from FastAPI
    wsgi_app = create_wsgi_app()
    
    log_error("FCGI server starting successfully")
    
    if __name__ == '__main__':
        # Start the FCGI server
        WSGIServer(wsgi_app).run()
        
except ImportError as e:
    log_error("Import error - missing dependencies", e)
    
    # Fallback error page
    def error_app(environ, start_response):
        status = '500 Internal Server Error'
        headers = [('Content-type', 'text/html')]
        start_response(status, headers)
        
        error_html = f"""
        <html>
        <head><title>Server Error</title></head>
        <body>
        <h1>Server Configuration Error</h1>
        <p>Missing required Python packages. Please install:</p>
        <pre>pip install --user -r requirements.txt</pre>
        <p>Error: {str(e)}</p>
        <p>Check logs/fcgi_error.log for details.</p>
        </body>
        </html>
        """
        return [error_html.encode('utf-8')]
    
    if __name__ == '__main__':
        try:
            from flup.server.fcgi import WSGIServer
            WSGIServer(error_app).run()
        except:
            pass

except Exception as e:
    log_error("Critical error during FCGI startup", e)
    
    # Fallback error application
    def critical_error_app(environ, start_response):
        status = '500 Internal Server Error'
        headers = [('Content-type', 'text/html')]
        start_response(status, headers)
        
        error_html = f"""
        <html>
        <head><title>Critical Server Error</title></head>
        <body>
        <h1>Critical Error</h1>
        <p>The application failed to start. Error details:</p>
        <pre>{str(e)}</pre>
        <p>Please check logs/fcgi_error.log for full error details.</p>
        <p>Common solutions:</p>
        <ul>
        <li>Ensure all dependencies are installed: pip install --user -r requirements.txt</li>
        <li>Check file permissions</li>
        <li>Verify .env file configuration</li>
        <li>Contact support if the issue persists</li>
        </ul>
        </body>
        </html>
        """
        return [error_html.encode('utf-8')]
    
    if __name__ == '__main__':
        try:
            from flup.server.fcgi import WSGIServer
            WSGIServer(critical_error_app).run()
        except Exception as final_error:
            log_error("Final fallback error", final_error)
            # At this point, we can't do much more