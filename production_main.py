# production_main.py - Enhanced FastAPI Backend with Persistent Storage for Deployment
import warnings
warnings.filterwarnings('ignore', category=DeprecationWarning)

from fastapi import FastAPI, HTTPException, BackgroundTasks, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import json
import os
from datetime import datetime, timedelta
import asyncio
from pathlib import Path
import time
import uuid
import tempfile

# File processing imports
import PyPDF2
from docx import Document
import io

from dotenv import load_dotenv
load_dotenv()

# Import our persistent storage systems
from database import get_database, DatabaseManager
from storage_manager import get_storage_manager, StorageManager

# Create FastAPI app
app = FastAPI(title="Enhanced Article Writing System - Production")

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
db: DatabaseManager = None
storage: StorageManager = None

# File processing utilities (keeping from original)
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

def log_process(session_id: str, agent: str, message: str):
    """Log process activity to database"""
    try:
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "session_id": session_id,
            "agent": agent,
            "message": message,
            "id": str(uuid.uuid4())[:8]
        }
        
        db.add_process_log(log_entry)
        db.update_background_process(session_id, {"last_activity": log_entry})
    except Exception as e:
        print(f"Error logging process: {e}")

def update_session_progress(session_id: str, progress: int):
    """Update session progress in database"""
    try:
        updates = {"progress": progress, "last_updated": datetime.now().isoformat()}
        db.update_article_session(session_id, updates)
        db.update_background_process(session_id, {"progress": progress})
    except Exception as e:
        print(f"Error updating session progress: {e}")

def initialize_system():
    """Initialize the article writing system with persistent storage"""
    global content_engine, system_available, db, storage
    
    try:
        print("Initializing Enhanced Article Writing System with Persistent Storage...")
        
        # Initialize storage systems
        db = get_database()
        storage = get_storage_manager()
        
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            print("Warning: ANTHROPIC_API_KEY not found - running in simulation mode")
            system_available = False
            return False
        
        try:
            from claude_engine import ClaudeContentEngine
            content_engine = ClaudeContentEngine()
            system_available = True
            print("Enhanced Article Writing System initialized with persistent storage!")
            return True
        except ImportError as e:
            print(f"System initialization failed: {e}")
            print("Running in simulation mode with persistent storage")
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
    """Startup initialization with persistent storage"""
    try:
        # Initialize persistent storage and system
        initialize_system()
        print("FastAPI production server started with persistent storage")
    except Exception as e:
        print(f"Startup error: {e}")

# Enhanced Pydantic models (same as original)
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

# File upload endpoints with persistent storage
@app.post("/api/tonal-reference/upload")
async def upload_tonal_reference(file: UploadFile = File(...)):
    """Upload and analyze tonal reference file with persistent storage"""
    try:
        # Extract text from file
        file_data = await FileProcessor.extract_text_from_file(file)
        
        # Generate unique reference ID
        ref_id = f"tonal_{int(time.time())}_{str(uuid.uuid4())[:8]}"
        
        # Save file content to storage
        storage_info = storage.save_tonal_reference(
            ref_id=ref_id,
            filename=file_data['filename'],
            content=file_data['content'],
            file_type=file_data['file_type']
        )
        
        # Analyze tone if Claude is available
        tonal_analysis = None
        if system_available and content_engine:
            try:
                tonal_analysis = await content_engine.analyze_tonal_reference(file_data['content'])
            except Exception as e:
                print(f"Tonal analysis failed: {e}")
                tonal_analysis = {"error": "Analysis failed", "fallback": True}
        
        # Store reference data in database
        reference_data = {
            "id": ref_id,
            "filename": file_data['filename'],
            "file_type": file_data['file_type'],
            "content_preview": file_data['content'][:500] + "..." if len(file_data['content']) > 500 else file_data['content'],
            "full_content": file_data['content'],  # Store full content for analysis
            "word_count": file_data['word_count'],
            "char_count": file_data['char_count'],
            "tonal_analysis": tonal_analysis,
            "created": datetime.now().isoformat(),
            "status": "ready"
        }
        
        # Add to database
        success = db.add_tonal_reference(reference_data)
        
        if not success:
            raise Exception("Failed to save to database")
        
        return JSONResponse(content={
            "success": True,
            "reference_id": ref_id,
            "message": f"Tonal reference '{file.filename}' uploaded and analyzed",
            "data": {
                "filename": file_data['filename'],
                "word_count": file_data['word_count'],
                "has_analysis": tonal_analysis is not None and "error" not in tonal_analysis,
                "storage_info": storage_info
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
    """Get all uploaded tonal references from database"""
    try:
        references = db.get_all_tonal_references()
        return JSONResponse(content={"success": True, "references": references})
    except Exception as e:
        return JSONResponse(
            content={"success": False, "detail": f"Error retrieving references: {str(e)}"},
            status_code=500
        )

@app.delete("/api/tonal-reference/{ref_id}")
async def delete_tonal_reference(ref_id: str):
    """Delete a tonal reference from database and storage"""
    try:
        # Remove from database
        db_success = db.remove_tonal_reference(ref_id)
        
        # Remove files from storage
        storage_success = storage.remove_tonal_reference_files(ref_id)
        
        if db_success:
            return JSONResponse(content={
                "success": True, 
                "message": "Tonal reference deleted",
                "files_removed": storage_success
            })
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
    """System health check with persistent storage stats"""
    try:
        research_stats = {}
        if content_engine and hasattr(content_engine, 'rag_manager'):
            research_stats = content_engine.rag_manager.get_context_stats()
        
        # Get storage and database stats
        storage_stats = storage.get_storage_stats() if storage else {}
        db_stats = db.get_database_stats() if db else {}
        
        return {
            "status": "healthy", 
            "system_available": system_available,
            "storage_type": "persistent",
            "active_articles": len(db.get_all_article_sessions(limit=1000)) if db else 0,
            "background_processes": len(db.get_all_background_processes()) if db else 0,
            "tonal_references": len(db.get_all_tonal_references()) if db else 0,
            "database_stats": db_stats,
            "storage_stats": storage_stats,
            "intelligent_research": research_stats,
            "approach": "Enhanced Article Writing with Persistent Storage",
            "features": [
                "Persistent database storage (SQLite)",
                "File upload for tonal reference",
                "Automatic tone analysis and application",
                "Social post generation from articles",
                "Source verification for all claims",
                "Anti-buzzword content generation", 
                "Custom word count support (500-5000)",
                "Web research with citation tracking",
                "Framework generation with placeholders",
                "Cross-session data persistence"
            ],
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        return {
            "status": "error",
            "error": str(e),
            "system_available": False,
            "storage_type": "unknown",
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
    """Create article with persistent storage and tonal reference support"""
    try:
        # Validate custom word count if provided
        if request.custom_word_count and (request.custom_word_count < 500 or request.custom_word_count > 5000):
            return JSONResponse(
                content={"success": False, "detail": "Custom word count must be between 500-5000"},
                status_code=400
            )
        
        # Validate tonal reference if specified
        if request.use_tonal_reference and request.tonal_reference_id:
            tonal_ref = db.get_tonal_reference(request.tonal_reference_id)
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
        
        # Save to database
        db.add_article_session(article_session)
        db.add_background_process(session_id, process_data)
        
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
            "estimated_time": "90-150 seconds" if request.generate_social_posts else "60-120 seconds",
            "storage": "persistent"
        })
    except Exception as e:
        return JSONResponse(
            content={"success": False, "detail": f"Failed to start article creation: {str(e)}"},
            status_code=500
        )

async def execute_article_writing(session_id: str, request: ArticleRequest):
    """Execute enhanced article writing with persistent storage"""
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
        db.update_background_process(session_id, {"status": "running"})
        
        if system_available and content_engine:
            try:
                # Get tonal reference if requested
                tonal_guidance = None
                if request.use_tonal_reference and request.tonal_reference_id:
                    tonal_ref = db.get_tonal_reference(request.tonal_reference_id)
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
                
                # Save to persistent storage
                output_file = storage.save_article_result(session_id, article_result)
                
                actual_words = article_result.get('word_count', 0)
                target_words = request.custom_word_count if request.custom_word_count else "default range"
                
                log_process(session_id, "SYSTEM", f"Article framework saved ({actual_words} words generated, target: {target_words})")
                if request.generate_social_posts:
                    log_process(session_id, "SYSTEM", f"Generated {len(article_result.get('social_posts', []))} social posts")
                
                # Update database with result
                db.update_article_session(session_id, {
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
                
                # Update database with error
                db.update_article_session(session_id, {
                    "status": "failed",
                    "error_message": user_friendly_error
                })
                db.update_background_process(session_id, {"status": "failed"})
                return
        else:
            # Simulation mode with persistent storage
            log_process(session_id, "SIMULATOR", "Running in simulation mode with persistent storage")
            await asyncio.sleep(3)
            article_result = create_simulation_article(request)
            
            # Save simulation result to storage
            output_file = storage.save_article_result(session_id, article_result)
            
            db.update_article_session(session_id, {
                "result": article_result,
                "output_file": output_file
            })
        
        # Mark as completed
        db.update_article_session(session_id, {
            "status": "completed", 
            "progress": 100
        })
        db.update_background_process(session_id, {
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
        
        db.update_article_session(session_id, {
            "status": "failed", 
            "error_message": error_msg
        })
        db.update_background_process(session_id, {"status": "failed"})

# Article retrieval endpoints with persistent storage
@app.get("/api/article/{session_id}")
async def get_article(session_id: str):
    """Get article by session ID from database"""
    try:
        article = db.get_article_session(session_id)
        if not article:
            return JSONResponse(
                content={"success": False, "detail": "Article not found"},
                status_code=404
            )
        
        # If result is not in database record, try to load from storage
        if not article.get('result') and article.get('output_file'):
            stored_result = storage.get_article_result(session_id)
            if stored_result:
                article['result'] = stored_result
        
        return JSONResponse(content={"success": True, "article": article})
    except Exception as e:
        return JSONResponse(
            content={"success": False, "detail": f"Error retrieving article: {str(e)}"},
            status_code=500
        )

@app.get("/api/articles")
async def get_all_articles():
    """Get all articles from database"""
    try:
        articles = db.get_all_article_sessions()
        return JSONResponse(content={"success": True, "articles": articles})
    except Exception as e:
        return JSONResponse(
            content={"success": False, "detail": f"Error retrieving articles: {str(e)}"},
            status_code=500
        )

@app.get("/api/background/processes")
async def get_background_processes():
    """Get background processes from database"""
    try:
        processes = db.get_all_background_processes()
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
    """Get process logs from database"""
    try:
        logs = db.get_process_logs(session_id, limit)
        return JSONResponse(content={"success": True, "logs": logs})
    except Exception as e:
        return JSONResponse(
            content={"success": False, "detail": f"Error retrieving logs: {str(e)}"},
            status_code=500
        )

# Storage management endpoints
@app.get("/api/storage/stats")
async def get_storage_stats():
    """Get storage system statistics"""
    try:
        storage_stats = storage.get_storage_stats()
        db_stats = db.get_database_stats()
        
        return JSONResponse(content={
            "success": True,
            "storage": storage_stats,
            "database": db_stats
        })
    except Exception as e:
        return JSONResponse(
            content={"success": False, "detail": f"Error retrieving storage stats: {str(e)}"},
            status_code=500
        )

def create_simulation_article(request: ArticleRequest) -> Dict:
    """Create simulation article with persistent storage features"""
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
        "generated_by": "Enhanced Simulation Mode with Persistent Storage",
        "article_type": request.article_type,
        "content_generation": request.content_generation,
        "custom_word_count": request.custom_word_count,
        "tonal_reference_applied": request.use_tonal_reference,
        "metadata": {
            "verification_system": "active",
            "source_verification_system": "active",
            "tonal_guidance": "applied" if request.use_tonal_reference else "none",
            "storage_type": "persistent"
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

# Initialize FastAPI app for production
if __name__ == "__main__":
    print("Enhanced Article Writing System - Production Mode")
    print("Features: Persistent Storage + Tonal Reference + Social Posts")
    initialize_system()