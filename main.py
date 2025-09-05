# main.py - FastAPI Backend for Article Writing System - DATETIME FIXED VERSION
import warnings
warnings.filterwarnings('ignore', category=DeprecationWarning)

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import json
import os
from datetime import datetime, timedelta
import uvicorn
import asyncio
from pathlib import Path
import time
import uuid
from collections import deque
import threading
import weakref

from dotenv import load_dotenv
load_dotenv()

# Create FastAPI app
app = FastAPI(title="Enhanced Article Writing System with Source Verification")

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# Global variables
content_engine = None
system_available = False

# Enhanced thread-safe session management with DATETIME FIX
class ThreadSafeSessionManager:
    def __init__(self, max_sessions=1000, cleanup_interval=3600):
        self._article_sessions = {}
        self._background_processes = {}
        self._process_logs = deque(maxlen=1000)
        self._lock = threading.RLock()  # Reentrant lock for nested calls
        self._max_sessions = max_sessions
        self._cleanup_interval = cleanup_interval
        self._last_cleanup = time.time()
    
    def _cleanup_if_needed(self):
        """Clean up old sessions if needed"""
        current_time = time.time()
        if current_time - self._last_cleanup > self._cleanup_interval:
            self._cleanup_old_sessions()
            self._last_cleanup = current_time
    
    def _safe_parse_datetime(self, date_value):
        """Safely parse datetime from various formats"""
        if isinstance(date_value, datetime):
            return date_value
        elif isinstance(date_value, str):
            try:
                # Try ISO format first
                return datetime.fromisoformat(date_value.replace('Z', '+00:00'))
            except ValueError:
                try:
                    # Try with different format
                    return datetime.strptime(date_value, "%Y-%m-%dT%H:%M:%S.%f")
                except ValueError:
                    try:
                        # Try without microseconds
                        return datetime.strptime(date_value, "%Y-%m-%dT%H:%M:%S")
                    except ValueError:
                        # If all fails, return current time (will be cleaned up next time)
                        print(f"Warning: Could not parse datetime: {date_value}")
                        return datetime.now()
        else:
            # If not string or datetime, return current time
            return datetime.now()
    
    def _cleanup_old_sessions(self):
        """Remove sessions older than 24 hours with proper datetime handling"""
        cutoff_time = datetime.now() - timedelta(hours=24)
        
        # Clean article sessions
        expired_keys = []
        for key, session in list(self._article_sessions.items()):
            try:
                session_created = self._safe_parse_datetime(session.get('created'))
                if session_created < cutoff_time:
                    expired_keys.append(key)
            except Exception as e:
                print(f"Error processing session {key}: {e}")
                # Add to expired list if we can't parse the date (likely corrupted)
                expired_keys.append(key)
        
        for key in expired_keys:
            try:
                del self._article_sessions[key]
            except KeyError:
                pass  # Already deleted
        
        # Clean background processes
        expired_process_keys = []
        for key, process in list(self._background_processes.items()):
            try:
                process_started = self._safe_parse_datetime(process.get('started'))
                if process_started < cutoff_time:
                    expired_process_keys.append(key)
            except Exception as e:
                print(f"Error processing process {key}: {e}")
                # Add to expired list if we can't parse the date
                expired_process_keys.append(key)
        
        for key in expired_process_keys:
            try:
                del self._background_processes[key]
            except KeyError:
                pass  # Already deleted
        
        if expired_keys or expired_process_keys:
            total_cleaned = len(expired_keys) + len(expired_process_keys)
            print(f"Cleaned up {total_cleaned} old sessions and processes")
    
    def add_article_session(self, session_id: str, session_data: Dict):
        with self._lock:
            self._cleanup_if_needed()
            # Ensure created timestamp is properly formatted
            if 'created' not in session_data:
                session_data['created'] = datetime.now().isoformat()
            self._article_sessions[session_id] = session_data.copy()
    
    def get_article_session(self, session_id: str) -> Optional[Dict]:
        with self._lock:
            return self._article_sessions.get(session_id, {}).copy() if session_id in self._article_sessions else None
    
    def update_article_session(self, session_id: str, updates: Dict):
        with self._lock:
            if session_id in self._article_sessions:
                self._article_sessions[session_id].update(updates)
    
    def get_all_article_sessions(self) -> List[Dict]:
        with self._lock:
            return [session.copy() for session in self._article_sessions.values()]
    
    def add_background_process(self, session_id: str, process_data: Dict):
        with self._lock:
            # Ensure started timestamp is properly formatted
            if 'started' not in process_data:
                process_data['started'] = datetime.now().isoformat()
            self._background_processes[session_id] = process_data.copy()
    
    def update_background_process(self, session_id: str, updates: Dict):
        with self._lock:
            if session_id in self._background_processes:
                self._background_processes[session_id].update(updates)
    
    def get_all_background_processes(self) -> Dict[str, Dict]:
        with self._lock:
            return {k: v.copy() for k, v in self._background_processes.items()}
    
    def add_process_log(self, log_entry: Dict):
        with self._lock:
            # Ensure timestamp is properly formatted
            if 'timestamp' not in log_entry:
                log_entry['timestamp'] = datetime.now().isoformat()
            self._process_logs.append(log_entry.copy())
    
    def get_process_logs(self, session_id: Optional[str] = None, limit: int = 50) -> List[Dict]:
        with self._lock:
            logs = list(self._process_logs)
            
            if session_id:
                logs = [log for log in logs if log.get("session_id") == session_id]
            
            logs = logs[-limit:] if len(logs) > limit else logs
            return [log.copy() for log in reversed(logs)]

# Initialize thread-safe session manager
session_manager = ThreadSafeSessionManager()

def log_process(session_id: str, agent: str, message: str):
    """Thread-safe logging with proper datetime handling"""
    log_entry = {
        "timestamp": datetime.now().isoformat(),
        "session_id": session_id,
        "agent": agent,
        "message": message,
        "id": str(uuid.uuid4())[:8]
    }
    
    session_manager.add_process_log(log_entry)
    session_manager.update_background_process(session_id, {"last_activity": log_entry})

def update_session_progress(session_id: str, progress: int):
    """Thread-safe progress updates"""
    updates = {"progress": progress, "last_updated": datetime.now().isoformat()}
    session_manager.update_article_session(session_id, updates)
    session_manager.update_background_process(session_id, {"progress": progress})

def initialize_system():
    """Initialize the article writing system with enhanced error handling"""
    global content_engine, system_available
    
    try:
        print("Initializing Enhanced Article Writing System...")
        
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            print("Warning: ANTHROPIC_API_KEY not found - running in simulation mode")
            system_available = False
            return False
        
        try:
            from claude_engine import ClaudeContentEngine
            content_engine = ClaudeContentEngine()
            system_available = True
            print("Enhanced Article Writing System initialized with source verification and intelligent research!")
            return True
        except ImportError as e:
            print(f"System initialization failed: {e}")
            print("Running in simulation mode")
            system_available = False
            return False
        except Exception as e:
            print(f"Unexpected error during initialization: {e}")
            system_available = False
            return False
        
    except Exception as e:
        print(f"System initialization error: {str(e)}")
        system_available = False
        return False

@app.on_event("startup")
async def startup_event():
    """Startup initialization with error handling"""
    try:
        # Create directories
        directories = [
            "outputs", "outputs/articles", 
            "rag_databases", "logs"
        ]
        for directory in directories:
            Path(directory).mkdir(exist_ok=True)
        
        # Initialize system
        initialize_system()
        print("FastAPI server started successfully")
    except Exception as e:
        print(f"Startup error: {e}")

# Enhanced Pydantic model for articles
class ArticleRequest(BaseModel):
    topic: str
    article_type: str = "comprehensive_guide"
    target_audience: str
    target_length: str
    key_angle: str
    content_generation: str = "framework_with_placeholders"
    include_seo: bool = True
    custom_word_count: Optional[int] = None

# Serve the frontend
@app.get("/")
async def serve_frontend():
    """Serve the main frontend"""
    return FileResponse("index.html")

@app.get("/health")
async def health_check():
    """System health check with enhanced stats"""
    try:
        research_stats = {}
        if content_engine and hasattr(content_engine, 'rag_manager'):
            research_stats = content_engine.rag_manager.get_context_stats()
        
        return {
            "status": "healthy", 
            "system_available": system_available,
            "active_articles": len(session_manager.get_all_article_sessions()),
            "background_processes": len(session_manager.get_all_background_processes()),
            "intelligent_research": research_stats,
            "approach": "Enhanced Article Writing with Source Verification System and Custom Word Count",
            "features": [
                "Source verification for all claims",
                "Anti-buzzword content generation", 
                "Custom word count support (500-5000)",
                "Web research with citation tracking",
                "Framework generation with placeholders",
                "Automatic retry on API overload"
            ],
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        return {
            "status": "error",
            "error": str(e),
            "system_available": False,
            "timestamp": datetime.now().isoformat()
        }

@app.get("/api/research/stats")
async def get_research_stats():
    """Get intelligent research system statistics"""
    try:
        if not content_engine or not hasattr(content_engine, 'rag_manager'):
            return JSONResponse(
                content={"success": False, "detail": "Research system not available"},
                status_code=400
            )
        
        stats = content_engine.rag_manager.get_context_stats()
        return JSONResponse(content={"success": True, "stats": stats})
    except Exception as e:
        return JSONResponse(
            content={"success": False, "detail": f"Error retrieving research stats: {str(e)}"},
            status_code=500
        )

@app.post("/api/article/create")
async def create_article(request: ArticleRequest, background_tasks: BackgroundTasks):
    """Create article with enhanced parameters, custom word count, and error handling"""
    try:
        # Validate custom word count if provided
        if request.custom_word_count and (request.custom_word_count < 500 or request.custom_word_count > 5000):
            return JSONResponse(
                content={"success": False, "detail": "Custom word count must be between 500-5000"},
                status_code=400
            )
        
        session_id = f"article_{int(time.time())}_{str(uuid.uuid4())[:8]}"
        
        article_session = {
            "id": session_id,
            "topic": request.topic,
            "article_type": request.article_type,
            "target_audience": request.target_audience,
            "target_length": request.target_length,
            "key_angle": request.key_angle,
            "content_generation": request.content_generation,
            "include_seo": request.include_seo,
            "custom_word_count": request.custom_word_count,
            "status": "writing",
            "created": datetime.now().isoformat(),
            "progress": 0,
            "result": None
        }
        
        process_data = {
            "type": "article_writing",
            "status": "starting",
            "started": datetime.now().isoformat(),
            "progress": 0
        }
        
        session_manager.add_article_session(session_id, article_session)
        session_manager.add_background_process(session_id, process_data)
        
        background_tasks.add_task(execute_article_writing, session_id, request)
        
        # Enhanced message with custom word count info
        word_count_msg = f" (custom: {request.custom_word_count} words)" if request.custom_word_count else ""
        
        return JSONResponse(content={
            "success": True, 
            "session_id": session_id,
            "message": f"Source-verified article framework generation started ({request.article_type.replace('_', ' ')} with {request.content_generation.replace('_', ' ')}){word_count_msg}",
            "estimated_time": "60-120 seconds"
        })
    except Exception as e:
        return JSONResponse(
            content={"success": False, "detail": f"Failed to start article creation: {str(e)}"},
            status_code=500
        )

async def execute_article_writing(session_id: str, request: ArticleRequest):
    """Execute enhanced article writing with source verification system and comprehensive error handling"""
    try:
        word_count_info = f" (custom: {request.custom_word_count} words)" if request.custom_word_count else ""
        log_process(session_id, "SYSTEM", f"Starting {request.article_type.replace('_', ' ')} creation: '{request.topic}'{word_count_info}")
        
        if request.custom_word_count:
            log_process(session_id, "SYSTEM", f"Using custom word count: {request.custom_word_count}")
        
        update_session_progress(session_id, 10)
        session_manager.update_background_process(session_id, {"status": "running"})
        
        if system_available and content_engine:
            try:
                log_process(session_id, "CLAUDE", f"Activating source verification system and researching topic...")
                update_session_progress(session_id, 30)
                
                log_process(session_id, "CLAUDE", f"Generating verified content frameworks (with retry protection)...")
                update_session_progress(session_id, 60)
                
                log_process(session_id, "CLAUDE", f"Creating practical framework with placeholders for your insights...")
                update_session_progress(session_id, 80)
                
                # Use enhanced article writing method with custom word count
                article_result = await content_engine.write_enhanced_article(
                    topic=request.topic,
                    article_type=request.article_type,
                    audience=request.target_audience,
                    length=request.target_length,
                    angle=request.key_angle,
                    content_generation=request.content_generation,
                    include_seo=request.include_seo,
                    custom_word_count=request.custom_word_count
                )
                
                # Save to file
                output_file = f"outputs/articles/article_{session_id}.json"
                with open(output_file, 'w', encoding='utf-8') as f:
                    json.dump(article_result, f, indent=2, ensure_ascii=False)
                
                actual_words = article_result.get('word_count', 0)
                target_words = request.custom_word_count if request.custom_word_count else "default range"
                
                log_process(session_id, "SYSTEM", f"Article framework saved ({actual_words} words generated, target: {target_words})")
                log_process(session_id, "SYSTEM", f"Source verification system applied - all claims verified or qualified")
                log_process(session_id, "SYSTEM", f"Found {len(article_result.get('sources', []))} research sources for verification")
                
                session_manager.update_article_session(session_id, {
                    "result": article_result,
                    "output_file": output_file
                })
                
            except Exception as api_error:
                error_message = str(api_error)
                
                # Handle specific API errors with user-friendly messages
                if "overloaded" in error_message.lower() or "529" in error_message:
                    log_process(session_id, "ERROR", "Claude API is experiencing high demand. Automatic retries were attempted.")
                    user_friendly_error = "The AI service is currently experiencing high demand. Please try again in a few minutes."
                elif "rate_limit" in error_message.lower() or "429" in error_message:
                    log_process(session_id, "ERROR", "Rate limit reached. Please wait before trying again.")
                    user_friendly_error = "Rate limit reached. Please wait a few minutes before creating another article."
                elif "authentication" in error_message.lower() or "401" in error_message or "403" in error_message:
                    log_process(session_id, "ERROR", "API authentication failed. Check your API key.")
                    user_friendly_error = "API authentication failed. Please check your API key configuration."
                else:
                    log_process(session_id, "ERROR", f"Unexpected API error: {error_message}")
                    user_friendly_error = f"An unexpected error occurred: {error_message}"
                
                # Mark as failed with user-friendly error
                session_manager.update_article_session(session_id, {
                    "status": "failed",
                    "error": user_friendly_error,
                    "technical_error": error_message
                })
                session_manager.update_background_process(session_id, {"status": "failed"})
                return
        else:
            # Simulation mode
            log_process(session_id, "SIMULATOR", "Running in simulation mode with source verification features")
            await asyncio.sleep(3)
            article_result = create_simulation_article(request)
            
            session_manager.update_article_session(session_id, {"result": article_result})
        
        # Mark as completed
        session_manager.update_article_session(session_id, {
            "status": "completed", 
            "progress": 100
        })
        session_manager.update_background_process(session_id, {
            "status": "completed", 
            "progress": 100
        })
        
        log_process(session_id, "SYSTEM", "Enhanced article framework completed - source-verified and ready for your insights!")
        
    except Exception as e:
        error_msg = f"Article failed: {str(e)}"
        log_process(session_id, "ERROR", error_msg)
        
        session_manager.update_article_session(session_id, {
            "status": "failed", 
            "error": error_msg
        })
        session_manager.update_background_process(session_id, {"status": "failed"})

@app.get("/api/article/{session_id}")
async def get_article(session_id: str):
    try:
        article = session_manager.get_article_session(session_id)
        if not article:
            return JSONResponse(
                content={"success": False, "detail": "Article not found"},
                status_code=404
            )
        return JSONResponse(content={"success": True, "article": article})
    except Exception as e:
        return JSONResponse(
            content={"success": False, "detail": f"Error retrieving article: {str(e)}"},
            status_code=500
        )

@app.get("/api/articles")
async def get_all_articles():
    try:
        articles = session_manager.get_all_article_sessions()
        return JSONResponse(content={"success": True, "articles": articles})
    except Exception as e:
        return JSONResponse(
            content={"success": False, "detail": f"Error retrieving articles: {str(e)}"},
            status_code=500
        )

@app.get("/api/background/processes")
async def get_background_processes():
    try:
        processes = session_manager.get_all_background_processes()
        total_active = len([p for p in processes.values() if p["status"] == "running"])
        
        return JSONResponse(content={
            "success": True,
            "processes": processes,
            "total_active": total_active
        })
    except Exception as e:
        return JSONResponse(
            content={"success": False, "detail": f"Error retrieving processes: {str(e)}"},
            status_code=500
        )

@app.get("/api/background/logs")
async def get_process_logs(session_id: str = None, limit: int = 50):
    try:
        logs = session_manager.get_process_logs(session_id, limit)
        return JSONResponse(content={"success": True, "logs": logs})
    except Exception as e:
        return JSONResponse(
            content={"success": False, "detail": f"Error retrieving logs: {str(e)}"},
            status_code=500
        )

@app.get("/api/word-count-options")
async def get_word_count_options():
    """Get available word count options"""
    try:
        if content_engine and hasattr(content_engine, 'get_word_count_options'):
            options = content_engine.get_word_count_options()
            return JSONResponse(content={"success": True, "options": options})
        else:
            # Fallback options
            options = {
                'short': {'min': 800, 'max': 1200, 'default': 1000},
                'medium': {'min': 1200, 'max': 1800, 'default': 1500}, 
                'long': {'min': 1800, 'max': 2500, 'default': 2200},
                'extended': {'min': 2500, 'max': 3500, 'default': 3000}
            }
            return JSONResponse(content={"success": True, "options": options})
    except Exception as e:
        return JSONResponse(
            content={"success": False, "detail": f"Error retrieving word count options: {str(e)}"},
            status_code=500
        )

@app.get("/api/article-types")
async def get_article_types():
    """Get available article types and their descriptions"""
    try:
        if content_engine and hasattr(content_engine, 'get_article_type_descriptions'):
            types = content_engine.get_article_type_descriptions()
            return JSONResponse(content={"success": True, "types": types})
        else:
            # Fallback types
            types = {
                'comprehensive_guide': 'Complete guide with step-by-step information and examples',
                'opinion_piece': 'Persuasive article expressing viewpoints and arguments',
                'case_study_analysis': 'Detailed analysis of specific examples or situations',
                'trend_analysis': 'Analysis of current and future trends in your industry',
                'how_to_guide': 'Practical step-by-step instructions and tutorials',
                'thought_leadership': 'Visionary content positioning you as an industry leader',
                'industry_insights': 'Expert commentary and insider knowledge sharing',
                'comparison_review': 'Side-by-side evaluation and recommendations'
            }
            return JSONResponse(content={"success": True, "types": types})
    except Exception as e:
        return JSONResponse(
            content={"success": False, "detail": f"Error retrieving article types: {str(e)}"},
            status_code=500
        )

def create_simulation_article(request: ArticleRequest) -> Dict:
    # Calculate word count based on custom or default
    if request.custom_word_count:
        framework_words = int(request.custom_word_count * 0.7)  # 70% framework
    else:
        word_counts = {'short': 700, 'medium': 1050, 'long': 1540}
        framework_words = word_counts.get(request.target_length, 1050)
    
    return {
        "title": f"Practical Guide: {request.topic}",
        "subtitle": f"Source-verified insights for {request.target_audience}",
        "sections": [
            {
                "title": "Current State Analysis", 
                "content": f"Current analysis of {request.topic} based on industry research...\n\n[PLACEHOLDER: Add your specific industry observations here]"
            },
            {
                "title": "Documented Implementation Approaches", 
                "content": f"Established approaches for {request.topic} implementation...\n\n[PLACEHOLDER: Add your practical experience with these approaches]"
            },
            {
                "title": "Verified Solution Methods",
                "content": f"Documented solution methods for {request.topic}...\n\n[PLACEHOLDER: Add your tested approaches and measured results]"
            }
        ],
        "word_count": framework_words,
        "sources": [
            {"title": "Industry Research Report", "link": "https://example.com/1", "snippet": "Documented industry practices and trends..."},
            {"title": "Implementation Study", "link": "https://example.com/2", "snippet": "Real-world application examples with measured outcomes..."}
        ],
        "generated_by": "Enhanced Source Verification Simulation Mode",
        "article_type": request.article_type,
        "content_generation": request.content_generation,
        "custom_word_count": request.custom_word_count,
        "framework_approach": "Verified content, no fabricated metrics, source-based claims",
        "metadata": {
            "verification_system": "active",
            "source_verification_system": "active"
        }
    }

if __name__ == "__main__":
    print("Starting Enhanced Article Writing System...")
    print("Server: http://localhost:8000")
    print("\nEnhanced Features:")
    print("✅ Source verification system (no fabricated metrics)")
    print("✅ Custom word count support (500-5000 words)")
    print("✅ Article type selection with verified content")
    print("✅ 70% content generation with strategic placeholders")
    print("✅ Source tracking and citation from web research") 
    print("✅ Framework generation optimized for your insights")
    print("✅ Real-time monitoring with source collection")
    print("✅ Anti-buzzword content (no consultant-speak)")
    print("✅ Automatic retry on API overload with backoff")
    
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("\n⚠️  Add ANTHROPIC_API_KEY to .env for full functionality")
    
    if not os.getenv("SERPER_API_KEY"):
        print("⚠️  Add SERPER_API_KEY to .env for web search research and source tracking")
    
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)