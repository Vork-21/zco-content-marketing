# main.py - Enhanced FastAPI Backend with File Upload and Tonal Reference System
import warnings
warnings.filterwarnings('ignore', category=DeprecationWarning)

from fastapi import FastAPI, HTTPException, BackgroundTasks, UploadFile, File, Form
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
import shutil
import tempfile

# File processing imports
import PyPDF2
from docx import Document
import io
import mimetypes

from dotenv import load_dotenv
load_dotenv()

# Create FastAPI app
app = FastAPI(title="Enhanced Article Writing System with Tonal Reference")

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

# File processing utilities
class FileProcessor:
    """Handle file upload and text extraction"""
    
    SUPPORTED_TYPES = {
        '.txt': 'text/plain',
        '.md': 'text/markdown', 
        '.pdf': 'application/pdf',
        '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    }
    
    MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
    
    @staticmethod
    async def extract_text_from_file(file: UploadFile) -> Dict[str, Any]:
        """Extract text content from uploaded file"""
        try:
            # Validate file size
            content = await file.read()
            if len(content) > FileProcessor.MAX_FILE_SIZE:
                raise ValueError("File too large (max 10MB)")
            
            # Reset file pointer
            await file.seek(0)
            
            # Get file extension
            file_ext = Path(file.filename).suffix.lower()
            
            if file_ext not in FileProcessor.SUPPORTED_TYPES:
                raise ValueError(f"Unsupported file type: {file_ext}")
            
            # Extract text based on file type
            if file_ext == '.txt' or file_ext == '.md':
                text = content.decode('utf-8')
            elif file_ext == '.pdf':
                text = FileProcessor._extract_pdf_text(content)
            elif file_ext == '.docx':
                text = FileProcessor._extract_docx_text(content)
            else:
                raise ValueError(f"Unsupported file type: {file_ext}")
            
            # Validate extracted text
            if not text or len(text.strip()) < 50:
                raise ValueError("File contains insufficient text content")
            
            return {
                'filename': file.filename,
                'file_type': file_ext,
                'content': text,
                'word_count': len(text.split()),
                'char_count': len(text),
                'extracted_at': datetime.now().isoformat()
            }
            
        except Exception as e:
            raise ValueError(f"Failed to process file: {str(e)}")
    
    @staticmethod
    def _extract_pdf_text(content: bytes) -> str:
        """Extract text from PDF content"""
        try:
            pdf_file = io.BytesIO(content)
            pdf_reader = PyPDF2.PdfReader(pdf_file)
            
            text_parts = []
            for page in pdf_reader.pages:
                text_parts.append(page.extract_text())
            
            text = '\n'.join(text_parts)
            return text.strip()
            
        except Exception as e:
            raise ValueError(f"Failed to extract PDF text: {str(e)}")
    
    @staticmethod
    def _extract_docx_text(content: bytes) -> str:
        """Extract text from DOCX content"""
        try:
            docx_file = io.BytesIO(content)
            doc = Document(docx_file)
            
            text_parts = []
            for paragraph in doc.paragraphs:
                if paragraph.text.strip():
                    text_parts.append(paragraph.text)
            
            text = '\n'.join(text_parts)
            return text.strip()
            
        except Exception as e:
            raise ValueError(f"Failed to extract DOCX text: {str(e)}")

# Enhanced thread-safe session management with file support
class ThreadSafeSessionManager:
    def __init__(self, max_sessions=1000, cleanup_interval=3600):
        self._article_sessions = {}
        self._background_processes = {}
        self._process_logs = deque(maxlen=1000)
        self._tonal_references = {}  # Store tonal reference files
        self._lock = threading.RLock()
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
                return datetime.fromisoformat(date_value.replace('Z', '+00:00'))
            except ValueError:
                try:
                    return datetime.strptime(date_value, "%Y-%m-%dT%H:%M:%S.%f")
                except ValueError:
                    try:
                        return datetime.strptime(date_value, "%Y-%m-%dT%H:%M:%S")
                    except ValueError:
                        print(f"Warning: Could not parse datetime: {date_value}")
                        return datetime.now()
        else:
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
                expired_keys.append(key)
        
        for key in expired_keys:
            try:
                del self._article_sessions[key]
            except KeyError:
                pass
        
        # Clean background processes
        expired_process_keys = []
        for key, process in list(self._background_processes.items()):
            try:
                process_started = self._safe_parse_datetime(process.get('started'))
                if process_started < cutoff_time:
                    expired_process_keys.append(key)
            except Exception as e:
                print(f"Error processing process {key}: {e}")
                expired_process_keys.append(key)
        
        for key in expired_process_keys:
            try:
                del self._background_processes[key]
            except KeyError:
                pass
        
        # Clean old tonal references
        expired_tonal_keys = []
        for key, ref in list(self._tonal_references.items()):
            try:
                ref_created = self._safe_parse_datetime(ref.get('created'))
                if ref_created < cutoff_time:
                    expired_tonal_keys.append(key)
            except Exception as e:
                print(f"Error processing tonal reference {key}: {e}")
                expired_tonal_keys.append(key)
        
        for key in expired_tonal_keys:
            try:
                del self._tonal_references[key]
            except KeyError:
                pass
        
        if expired_keys or expired_process_keys or expired_tonal_keys:
            total_cleaned = len(expired_keys) + len(expired_process_keys) + len(expired_tonal_keys)
            print(f"Cleaned up {total_cleaned} old sessions, processes, and tonal references")
    
    # Existing methods...
    def add_article_session(self, session_id: str, session_data: Dict):
        with self._lock:
            self._cleanup_if_needed()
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
    
    # New tonal reference methods
    def add_tonal_reference(self, ref_id: str, reference_data: Dict):
        with self._lock:
            self._cleanup_if_needed()
            if 'created' not in reference_data:
                reference_data['created'] = datetime.now().isoformat()
            self._tonal_references[ref_id] = reference_data.copy()
    
    def get_tonal_reference(self, ref_id: str) -> Optional[Dict]:
        with self._lock:
            return self._tonal_references.get(ref_id, {}).copy() if ref_id in self._tonal_references else None
    
    def get_all_tonal_references(self) -> List[Dict]:
        with self._lock:
            return [ref.copy() for ref in self._tonal_references.values()]
    
    def remove_tonal_reference(self, ref_id: str) -> bool:
        with self._lock:
            if ref_id in self._tonal_references:
                del self._tonal_references[ref_id]
                return True
            return False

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
            print("Enhanced Article Writing System initialized with tonal reference support!")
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
            "rag_databases", "logs", "uploads"
        ]
        for directory in directories:
            Path(directory).mkdir(exist_ok=True)
        
        # Initialize system
        initialize_system()
        print("FastAPI server started successfully")
    except Exception as e:
        print(f"Startup error: {e}")

# Enhanced Pydantic models
class ArticleRequest(BaseModel):
    topic: str
    article_type: str = "comprehensive_guide"
    target_audience: str
    target_length: str
    key_angle: str
    content_generation: str = "framework_with_placeholders"
    include_seo: bool = True
    custom_word_count: Optional[int] = None
    use_tonal_reference: bool = False
    tonal_reference_id: Optional[str] = None
    generate_social_posts: bool = False

# File upload endpoints
@app.post("/api/tonal-reference/upload")
async def upload_tonal_reference(file: UploadFile = File(...)):
    """Upload and analyze tonal reference file"""
    try:
        # Extract text from file
        file_data = await FileProcessor.extract_text_from_file(file)
        
        # Generate unique reference ID
        ref_id = f"tonal_{int(time.time())}_{str(uuid.uuid4())[:8]}"
        
        # Analyze tone if Claude is available
        tonal_analysis = None
        if system_available and content_engine:
            try:
                tonal_analysis = await content_engine.analyze_tonal_reference(file_data['content'])
            except Exception as e:
                print(f"Tonal analysis failed: {e}")
                tonal_analysis = {"error": "Analysis failed", "fallback": True}
        
        # Store reference data
        reference_data = {
            "id": ref_id,
            "filename": file_data['filename'],
            "file_type": file_data['file_type'],
            "content_preview": file_data['content'][:500] + "..." if len(file_data['content']) > 500 else file_data['content'],
            "word_count": file_data['word_count'],
            "char_count": file_data['char_count'],
            "tonal_analysis": tonal_analysis,
            "created": datetime.now().isoformat(),
            "status": "ready"
        }
        
        session_manager.add_tonal_reference(ref_id, reference_data)
        
        return JSONResponse(content={
            "success": True,
            "reference_id": ref_id,
            "message": f"Tonal reference '{file.filename}' uploaded and analyzed",
            "data": {
                "filename": file_data['filename'],
                "word_count": file_data['word_count'],
                "has_analysis": tonal_analysis is not None and "error" not in tonal_analysis
            }
        })
        
    except ValueError as e:
        return JSONResponse(
            content={"success": False, "detail": str(e)},
            status_code=400
        )
    except Exception as e:
        return JSONResponse(
            content={"success": False, "detail": f"Upload failed: {str(e)}"},
            status_code=500
        )

@app.get("/api/tonal-references")
async def get_tonal_references():
    """Get all uploaded tonal references"""
    try:
        references = session_manager.get_all_tonal_references()
        return JSONResponse(content={"success": True, "references": references})
    except Exception as e:
        return JSONResponse(
            content={"success": False, "detail": f"Error retrieving references: {str(e)}"},
            status_code=500
        )

@app.delete("/api/tonal-reference/{ref_id}")
async def delete_tonal_reference(ref_id: str):
    """Delete a tonal reference"""
    try:
        success = session_manager.remove_tonal_reference(ref_id)
        if success:
            return JSONResponse(content={"success": True, "message": "Tonal reference deleted"})
        else:
            return JSONResponse(
                content={"success": False, "detail": "Reference not found"},
                status_code=404
            )
    except Exception as e:
        return JSONResponse(
            content={"success": False, "detail": f"Error deleting reference: {str(e)}"},
            status_code=500
        )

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
            "tonal_references": len(session_manager.get_all_tonal_references()),
            "intelligent_research": research_stats,
            "approach": "Enhanced Article Writing with Tonal Reference System",
            "features": [
                "File upload for tonal reference",
                "Automatic tone analysis and application",
                "Social post generation from articles",
                "Source verification for all claims",
                "Anti-buzzword content generation", 
                "Custom word count support (500-5000)",
                "Web research with citation tracking",
                "Framework generation with placeholders"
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
    """Create article with tonal reference and social posts support"""
    try:
        # Validate custom word count if provided
        if request.custom_word_count and (request.custom_word_count < 500 or request.custom_word_count > 5000):
            return JSONResponse(
                content={"success": False, "detail": "Custom word count must be between 500-5000"},
                status_code=400
            )
        
        # Validate tonal reference if specified
        if request.use_tonal_reference and request.tonal_reference_id:
            tonal_ref = session_manager.get_tonal_reference(request.tonal_reference_id)
            if not tonal_ref:
                return JSONResponse(
                    content={"success": False, "detail": "Tonal reference not found"},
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
            "use_tonal_reference": request.use_tonal_reference,
            "tonal_reference_id": request.tonal_reference_id,
            "generate_social_posts": request.generate_social_posts,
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
        
        # Enhanced message
        features = []
        if request.custom_word_count:
            features.append(f"custom: {request.custom_word_count} words")
        if request.use_tonal_reference:
            features.append("tonal reference applied")
        if request.generate_social_posts:
            features.append("+ 4 social posts")
        
        feature_text = f" ({', '.join(features)})" if features else ""
        
        return JSONResponse(content={
            "success": True, 
            "session_id": session_id,
            "message": f"Enhanced article generation started ({request.article_type.replace('_', ' ')}){feature_text}",
            "estimated_time": "90-150 seconds" if request.generate_social_posts else "60-120 seconds"
        })
    except Exception as e:
        return JSONResponse(
            content={"success": False, "detail": f"Failed to start article creation: {str(e)}"},
            status_code=500
        )

async def execute_article_writing(session_id: str, request: ArticleRequest):
    """Execute enhanced article writing with tonal reference and social posts"""
    try:
        features = []
        if request.custom_word_count:
            features.append(f"custom: {request.custom_word_count} words")
        if request.use_tonal_reference:
            features.append("tonal reference")
        if request.generate_social_posts:
            features.append("+ social posts")
        
        feature_text = f" ({', '.join(features)})" if features else ""
        log_process(session_id, "SYSTEM", f"Starting {request.article_type.replace('_', ' ')} creation: '{request.topic}'{feature_text}")
        
        update_session_progress(session_id, 10)
        session_manager.update_background_process(session_id, {"status": "running"})
        
        if system_available and content_engine:
            try:
                # Get tonal reference if requested
                tonal_guidance = None
                if request.use_tonal_reference and request.tonal_reference_id:
                    tonal_ref = session_manager.get_tonal_reference(request.tonal_reference_id)
                    if tonal_ref and tonal_ref.get('tonal_analysis'):
                        tonal_guidance = tonal_ref['tonal_analysis']
                        log_process(session_id, "SYSTEM", f"Applying tonal reference: {tonal_ref['filename']}")
                
                log_process(session_id, "CLAUDE", "Researching topic and verifying sources...")
                update_session_progress(session_id, 30)
                
                log_process(session_id, "CLAUDE", "Generating verified content with your tone...")
                update_session_progress(session_id, 60)
                
                # Generate main article with tonal guidance
                article_result = await content_engine.write_enhanced_article_with_tone(
                    topic=request.topic,
                    article_type=request.article_type,
                    audience=request.target_audience,
                    length=request.target_length,
                    angle=request.key_angle,
                    content_generation=request.content_generation,
                    include_seo=request.include_seo,
                    custom_word_count=request.custom_word_count,
                    tonal_guidance=tonal_guidance
                )
                
                # Generate social posts if requested
                if request.generate_social_posts:
                    log_process(session_id, "CLAUDE", "Extracting social post snippets...")
                    update_session_progress(session_id, 85)
                    
                    social_posts = await content_engine.generate_social_posts_from_article(
                        article_result, tonal_guidance
                    )
                    article_result['social_posts'] = social_posts
                
                # Save to file
                output_file = f"outputs/articles/article_{session_id}.json"
                with open(output_file, 'w', encoding='utf-8') as f:
                    json.dump(article_result, f, indent=2, ensure_ascii=False)
                
                actual_words = article_result.get('word_count', 0)
                target_words = request.custom_word_count if request.custom_word_count else "default range"
                
                log_process(session_id, "SYSTEM", f"Article framework saved ({actual_words} words generated, target: {target_words})")
                if request.generate_social_posts:
                    log_process(session_id, "SYSTEM", f"Generated {len(article_result.get('social_posts', []))} social posts")
                
                session_manager.update_article_session(session_id, {
                    "result": article_result,
                    "output_file": output_file
                })
                
            except Exception as api_error:
                error_message = str(api_error)
                
                # Handle specific API errors
                if "overloaded" in error_message.lower() or "529" in error_message:
                    log_process(session_id, "ERROR", "Claude API experiencing high demand. Retries attempted.")
                    user_friendly_error = "The AI service is currently experiencing high demand. Please try again in a few minutes."
                elif "rate_limit" in error_message.lower() or "429" in error_message:
                    log_process(session_id, "ERROR", "Rate limit reached. Please wait before trying again.")
                    user_friendly_error = "Rate limit reached. Please wait a few minutes before creating another article."
                else:
                    log_process(session_id, "ERROR", f"Unexpected API error: {error_message}")
                    user_friendly_error = f"An unexpected error occurred: {error_message}"
                
                session_manager.update_article_session(session_id, {
                    "status": "failed",
                    "error": user_friendly_error,
                    "technical_error": error_message
                })
                session_manager.update_background_process(session_id, {"status": "failed"})
                return
        else:
            # Simulation mode
            log_process(session_id, "SIMULATOR", "Running in simulation mode with enhanced features")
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
        
        completion_msg = "Enhanced article framework completed"
        if request.generate_social_posts:
            completion_msg += " with social posts"
        log_process(session_id, "SYSTEM", completion_msg + "!")
        
    except Exception as e:
        error_msg = f"Article failed: {str(e)}"
        log_process(session_id, "ERROR", error_msg)
        
        session_manager.update_article_session(session_id, {
            "status": "failed", 
            "error": error_msg
        })
        session_manager.update_background_process(session_id, {"status": "failed"})

# Existing endpoints... (get_article, get_all_articles, etc.)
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

def create_simulation_article(request: ArticleRequest) -> Dict:
    """Create simulation article with enhanced features"""
    # Calculate word count based on custom or default
    if request.custom_word_count:
        framework_words = int(request.custom_word_count * 0.7)
    else:
        word_counts = {'short': 700, 'medium': 1050, 'long': 1540}
        framework_words = word_counts.get(request.target_length, 1050)
    
    result = {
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
        "generated_by": "Enhanced Simulation Mode",
        "article_type": request.article_type,
        "content_generation": request.content_generation,
        "custom_word_count": request.custom_word_count,
        "tonal_reference_applied": request.use_tonal_reference,
        "metadata": {
            "verification_system": "active",
            "source_verification_system": "active",
            "tonal_guidance": "applied" if request.use_tonal_reference else "none"
        }
    }
    
    # Add social posts if requested
    if request.generate_social_posts:
        result['social_posts'] = [
            {
                "post_number": 1,
                "content": f"Key insight from my latest article on {request.topic}: Current state analysis shows significant opportunities for improvement.",
                "hook": "Industry analysis reveals",
                "length": "short"
            },
            {
                "post_number": 2,
                "content": f"Implementation approaches for {request.topic} that actually work: Focus on documented methodologies with proven results.",
                "hook": "What really works",
                "length": "medium"
            },
            {
                "post_number": 3,
                "content": f"Solution methods I've tested for {request.topic}: The data shows clear patterns in successful implementations.",
                "hook": "Tested solutions",
                "length": "medium"
            },
            {
                "post_number": 4,
                "content": f"Bottom line on {request.topic}: Stop using untested approaches and focus on verified methods that deliver results.",
                "hook": "Bottom line",
                "length": "short"
            }
        ]
    
    return result

if __name__ == "__main__":
    print("Starting Enhanced Article Writing System with Tonal Reference...")
    print("Server: http://localhost:8000")
    print("\nNew Features:")
    print("✅ File upload for tonal reference (PDF, DOCX, TXT, MD)")
    print("✅ Automatic tone analysis and application")
    print("✅ Social post generation from article content")
    print("✅ Enhanced workflow: 1 hour → LinkedIn article + 4 posts")
    print("\nExisting Features:")
    print("✅ Source verification system (no fabricated metrics)")
    print("✅ Custom word count support (500-5000 words)")
    print("✅ Web research with citation tracking")
    print("✅ Framework generation with placeholders")
    
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("\n⚠️  Add ANTHROPIC_API_KEY to .env for full functionality")
    
    if not os.getenv("SERPER_API_KEY"):
        print("⚠️  Add SERPER_API_KEY to .env for web search research")
    
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)