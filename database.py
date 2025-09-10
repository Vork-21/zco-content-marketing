# database.py - SQLite Persistence Layer for Enhanced Article Writer
import sqlite3
import json
import threading
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from pathlib import Path
import uuid
import time

class DatabaseManager:
    """Thread-safe SQLite database manager for persistent storage"""
    
    def __init__(self, db_path: str = "data/article_writer.db"):
        """Initialize database manager with automatic schema creation"""
        self.db_path = db_path
        self._lock = threading.RLock()
        
        # Ensure data directory exists
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        
        # Initialize database schema
        self._init_database()
        
        # Auto-cleanup settings
        self._last_cleanup = time.time()
        self._cleanup_interval = 3600  # 1 hour
    
    def _init_database(self):
        """Create database tables if they don't exist"""
        with self._lock:
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row
            
            try:
                cursor = conn.cursor()
                
                # Article sessions table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS article_sessions (
                        id TEXT PRIMARY KEY,
                        topic TEXT NOT NULL,
                        article_type TEXT NOT NULL,
                        target_audience TEXT NOT NULL,
                        target_length TEXT NOT NULL,
                        key_angle TEXT NOT NULL,
                        content_generation TEXT NOT NULL,
                        include_seo BOOLEAN DEFAULT TRUE,
                        custom_word_count INTEGER,
                        use_tonal_reference BOOLEAN DEFAULT FALSE,
                        tonal_reference_id TEXT,
                        generate_social_posts BOOLEAN DEFAULT FALSE,
                        status TEXT DEFAULT 'writing',
                        progress INTEGER DEFAULT 0,
                        created TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        result_json TEXT,
                        output_file TEXT,
                        error_message TEXT
                    )
                ''')
                
                # Tonal references table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS tonal_references (
                        id TEXT PRIMARY KEY,
                        filename TEXT NOT NULL,
                        file_type TEXT NOT NULL,
                        content_preview TEXT,
                        full_content TEXT,
                        word_count INTEGER,
                        char_count INTEGER,
                        tonal_analysis_json TEXT,
                        status TEXT DEFAULT 'ready',
                        created TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                ''')
                
                # Background processes table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS background_processes (
                        session_id TEXT PRIMARY KEY,
                        process_type TEXT NOT NULL,
                        status TEXT DEFAULT 'starting',
                        progress INTEGER DEFAULT 0,
                        started TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        last_activity_json TEXT,
                        error_message TEXT
                    )
                ''')
                
                # Process logs table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS process_logs (
                        id TEXT PRIMARY KEY,
                        session_id TEXT NOT NULL,
                        agent TEXT NOT NULL,
                        message TEXT NOT NULL,
                        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        log_level TEXT DEFAULT 'INFO'
                    )
                ''')
                
                # System state table for app configuration
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS system_state (
                        key TEXT PRIMARY KEY,
                        value_json TEXT,
                        updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                ''')
                
                # Create indexes for performance
                cursor.execute('CREATE INDEX IF NOT EXISTS idx_sessions_created ON article_sessions(created)')
                cursor.execute('CREATE INDEX IF NOT EXISTS idx_sessions_status ON article_sessions(status)')
                cursor.execute('CREATE INDEX IF NOT EXISTS idx_logs_session ON process_logs(session_id)')
                cursor.execute('CREATE INDEX IF NOT EXISTS idx_logs_timestamp ON process_logs(timestamp)')
                cursor.execute('CREATE INDEX IF NOT EXISTS idx_processes_status ON background_processes(status)')
                
                conn.commit()
                print(f"Database initialized: {self.db_path}")
                
            except Exception as e:
                print(f"Database initialization error: {e}")
                conn.rollback()
                raise
            finally:
                conn.close()
    
    def _get_connection(self) -> sqlite3.Connection:
        """Get database connection with row factory"""
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        return conn
    
    def _cleanup_if_needed(self):
        """Cleanup old records if needed"""
        current_time = time.time()
        if current_time - self._last_cleanup > self._cleanup_interval:
            self.cleanup_old_records()
            self._last_cleanup = current_time
    
    # Article Sessions Operations
    def add_article_session(self, session_data: Dict[str, Any]) -> bool:
        """Add new article session"""
        with self._lock:
            self._cleanup_if_needed()
            
            try:
                conn = self._get_connection()
                cursor = conn.cursor()
                
                # Prepare data
                session_id = session_data.get('id')
                result_json = json.dumps(session_data.get('result')) if session_data.get('result') else None
                
                cursor.execute('''
                    INSERT INTO article_sessions (
                        id, topic, article_type, target_audience, target_length, 
                        key_angle, content_generation, include_seo, custom_word_count,
                        use_tonal_reference, tonal_reference_id, generate_social_posts,
                        status, progress, created, result_json, output_file, error_message
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    session_id,
                    session_data.get('topic'),
                    session_data.get('article_type'),
                    session_data.get('target_audience'),
                    session_data.get('target_length'),
                    session_data.get('key_angle'),
                    session_data.get('content_generation'),
                    session_data.get('include_seo', True),
                    session_data.get('custom_word_count'),
                    session_data.get('use_tonal_reference', False),
                    session_data.get('tonal_reference_id'),
                    session_data.get('generate_social_posts', False),
                    session_data.get('status', 'writing'),
                    session_data.get('progress', 0),
                    session_data.get('created', datetime.now().isoformat()),
                    result_json,
                    session_data.get('output_file'),
                    session_data.get('error')
                ))
                
                conn.commit()
                return True
                
            except Exception as e:
                print(f"Error adding article session: {e}")
                return False
            finally:
                conn.close()
    
    def get_article_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Get article session by ID"""
        with self._lock:
            try:
                conn = self._get_connection()
                cursor = conn.cursor()
                
                cursor.execute('SELECT * FROM article_sessions WHERE id = ?', (session_id,))
                row = cursor.fetchone()
                
                if row:
                    session_data = dict(row)
                    # Parse JSON fields
                    if session_data.get('result_json'):
                        session_data['result'] = json.loads(session_data['result_json'])
                    session_data.pop('result_json', None)
                    return session_data
                
                return None
                
            except Exception as e:
                print(f"Error getting article session: {e}")
                return None
            finally:
                conn.close()
    
    def update_article_session(self, session_id: str, updates: Dict[str, Any]) -> bool:
        """Update article session"""
        with self._lock:
            try:
                conn = self._get_connection()
                cursor = conn.cursor()
                
                # Build dynamic UPDATE query
                set_clauses = []
                values = []
                
                # Handle special fields
                if 'result' in updates:
                    set_clauses.append('result_json = ?')
                    values.append(json.dumps(updates['result']))
                    updates.pop('result')
                
                # Handle regular fields
                for key, value in updates.items():
                    if key in ['status', 'progress', 'error_message', 'output_file']:
                        set_clauses.append(f'{key} = ?')
                        values.append(value)
                
                if set_clauses:
                    set_clauses.append('last_updated = ?')
                    values.append(datetime.now().isoformat())
                    values.append(session_id)
                    
                    query = f'UPDATE article_sessions SET {", ".join(set_clauses)} WHERE id = ?'
                    cursor.execute(query, values)
                    conn.commit()
                
                return True
                
            except Exception as e:
                print(f"Error updating article session: {e}")
                return False
            finally:
                conn.close()
    
    def get_all_article_sessions(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Get all article sessions ordered by creation date"""
        with self._lock:
            try:
                conn = self._get_connection()
                cursor = conn.cursor()
                
                cursor.execute('''
                    SELECT * FROM article_sessions 
                    ORDER BY created DESC 
                    LIMIT ?
                ''', (limit,))
                
                sessions = []
                for row in cursor.fetchall():
                    session_data = dict(row)
                    # Parse JSON fields
                    if session_data.get('result_json'):
                        session_data['result'] = json.loads(session_data['result_json'])
                    session_data.pop('result_json', None)
                    sessions.append(session_data)
                
                return sessions
                
            except Exception as e:
                print(f"Error getting all article sessions: {e}")
                return []
            finally:
                conn.close()
    
    # Tonal References Operations
    def add_tonal_reference(self, ref_data: Dict[str, Any]) -> bool:
        """Add tonal reference"""
        with self._lock:
            try:
                conn = self._get_connection()
                cursor = conn.cursor()
                
                tonal_analysis_json = None
                if ref_data.get('tonal_analysis'):
                    tonal_analysis_json = json.dumps(ref_data['tonal_analysis'])
                
                cursor.execute('''
                    INSERT INTO tonal_references (
                        id, filename, file_type, content_preview, full_content,
                        word_count, char_count, tonal_analysis_json, status, created
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    ref_data.get('id'),
                    ref_data.get('filename'),
                    ref_data.get('file_type'),
                    ref_data.get('content_preview'),
                    ref_data.get('full_content'),
                    ref_data.get('word_count'),
                    ref_data.get('char_count'),
                    tonal_analysis_json,
                    ref_data.get('status', 'ready'),
                    ref_data.get('created', datetime.now().isoformat())
                ))
                
                conn.commit()
                return True
                
            except Exception as e:
                print(f"Error adding tonal reference: {e}")
                return False
            finally:
                conn.close()
    
    def get_tonal_reference(self, ref_id: str) -> Optional[Dict[str, Any]]:
        """Get tonal reference by ID"""
        with self._lock:
            try:
                conn = self._get_connection()
                cursor = conn.cursor()
                
                cursor.execute('SELECT * FROM tonal_references WHERE id = ?', (ref_id,))
                row = cursor.fetchone()
                
                if row:
                    ref_data = dict(row)
                    # Parse JSON fields
                    if ref_data.get('tonal_analysis_json'):
                        ref_data['tonal_analysis'] = json.loads(ref_data['tonal_analysis_json'])
                    ref_data.pop('tonal_analysis_json', None)
                    return ref_data
                
                return None
                
            except Exception as e:
                print(f"Error getting tonal reference: {e}")
                return None
            finally:
                conn.close()
    
    def get_all_tonal_references(self) -> List[Dict[str, Any]]:
        """Get all tonal references"""
        with self._lock:
            try:
                conn = self._get_connection()
                cursor = conn.cursor()
                
                cursor.execute('SELECT * FROM tonal_references ORDER BY created DESC')
                
                references = []
                for row in cursor.fetchall():
                    ref_data = dict(row)
                    # Parse JSON fields but exclude full_content for list view
                    if ref_data.get('tonal_analysis_json'):
                        ref_data['tonal_analysis'] = json.loads(ref_data['tonal_analysis_json'])
                    ref_data.pop('tonal_analysis_json', None)
                    ref_data.pop('full_content', None)  # Don't include full content in list
                    references.append(ref_data)
                
                return references
                
            except Exception as e:
                print(f"Error getting all tonal references: {e}")
                return []
            finally:
                conn.close()
    
    def remove_tonal_reference(self, ref_id: str) -> bool:
        """Remove tonal reference"""
        with self._lock:
            try:
                conn = self._get_connection()
                cursor = conn.cursor()
                
                cursor.execute('DELETE FROM tonal_references WHERE id = ?', (ref_id,))
                deleted = cursor.rowcount > 0
                conn.commit()
                
                return deleted
                
            except Exception as e:
                print(f"Error removing tonal reference: {e}")
                return False
            finally:
                conn.close()
    
    # Background Processes Operations
    def add_background_process(self, session_id: str, process_data: Dict[str, Any]) -> bool:
        """Add background process"""
        with self._lock:
            try:
                conn = self._get_connection()
                cursor = conn.cursor()
                
                cursor.execute('''
                    INSERT OR REPLACE INTO background_processes (
                        session_id, process_type, status, progress, started, last_activity_json
                    ) VALUES (?, ?, ?, ?, ?, ?)
                ''', (
                    session_id,
                    process_data.get('type'),
                    process_data.get('status', 'starting'),
                    process_data.get('progress', 0),
                    process_data.get('started', datetime.now().isoformat()),
                    json.dumps(process_data.get('last_activity')) if process_data.get('last_activity') else None
                ))
                
                conn.commit()
                return True
                
            except Exception as e:
                print(f"Error adding background process: {e}")
                return False
            finally:
                conn.close()
    
    def update_background_process(self, session_id: str, updates: Dict[str, Any]) -> bool:
        """Update background process"""
        with self._lock:
            try:
                conn = self._get_connection()
                cursor = conn.cursor()
                
                # Build dynamic UPDATE
                set_clauses = []
                values = []
                
                if 'last_activity' in updates:
                    set_clauses.append('last_activity_json = ?')
                    values.append(json.dumps(updates['last_activity']))
                    updates.pop('last_activity')
                
                for key, value in updates.items():
                    if key in ['status', 'progress', 'error_message']:
                        set_clauses.append(f'{key} = ?')
                        values.append(value)
                
                if set_clauses:
                    values.append(session_id)
                    query = f'UPDATE background_processes SET {", ".join(set_clauses)} WHERE session_id = ?'
                    cursor.execute(query, values)
                    conn.commit()
                
                return True
                
            except Exception as e:
                print(f"Error updating background process: {e}")
                return False
            finally:
                conn.close()
    
    def get_all_background_processes(self) -> Dict[str, Dict[str, Any]]:
        """Get all background processes"""
        with self._lock:
            try:
                conn = self._get_connection()
                cursor = conn.cursor()
                
                cursor.execute('SELECT * FROM background_processes')
                
                processes = {}
                for row in cursor.fetchall():
                    process_data = dict(row)
                    # Parse JSON fields
                    if process_data.get('last_activity_json'):
                        process_data['last_activity'] = json.loads(process_data['last_activity_json'])
                    process_data.pop('last_activity_json', None)
                    
                    # Convert to expected format
                    session_id = process_data.pop('session_id')
                    process_data['type'] = process_data.pop('process_type')
                    processes[session_id] = process_data
                
                return processes
                
            except Exception as e:
                print(f"Error getting background processes: {e}")
                return {}
            finally:
                conn.close()
    
    # Process Logs Operations
    def add_process_log(self, log_entry: Dict[str, Any]) -> bool:
        """Add process log entry"""
        with self._lock:
            try:
                conn = self._get_connection()
                cursor = conn.cursor()
                
                log_id = log_entry.get('id', str(uuid.uuid4())[:8])
                
                cursor.execute('''
                    INSERT INTO process_logs (
                        id, session_id, agent, message, timestamp, log_level
                    ) VALUES (?, ?, ?, ?, ?, ?)
                ''', (
                    log_id,
                    log_entry.get('session_id'),
                    log_entry.get('agent'),
                    log_entry.get('message'),
                    log_entry.get('timestamp', datetime.now().isoformat()),
                    log_entry.get('log_level', 'INFO')
                ))
                
                conn.commit()
                return True
                
            except Exception as e:
                print(f"Error adding process log: {e}")
                return False
            finally:
                conn.close()
    
    def get_process_logs(self, session_id: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        """Get process logs"""
        with self._lock:
            try:
                conn = self._get_connection()
                cursor = conn.cursor()
                
                if session_id:
                    cursor.execute('''
                        SELECT * FROM process_logs 
                        WHERE session_id = ? 
                        ORDER BY timestamp DESC 
                        LIMIT ?
                    ''', (session_id, limit))
                else:
                    cursor.execute('''
                        SELECT * FROM process_logs 
                        ORDER BY timestamp DESC 
                        LIMIT ?
                    ''', (limit,))
                
                logs = []
                for row in cursor.fetchall():
                    logs.append(dict(row))
                
                return logs
                
            except Exception as e:
                print(f"Error getting process logs: {e}")
                return []
            finally:
                conn.close()
    
    # Cleanup Operations
    def cleanup_old_records(self, max_age_hours: int = 72):
        """Clean up old records to prevent database bloat"""
        with self._lock:
            try:
                conn = self._get_connection()
                cursor = conn.cursor()
                
                cutoff_time = (datetime.now() - timedelta(hours=max_age_hours)).isoformat()
                
                # Clean old completed sessions
                cursor.execute('''
                    DELETE FROM article_sessions 
                    WHERE created < ? AND status IN ('completed', 'failed')
                ''', (cutoff_time,))
                
                # Clean old process logs
                cursor.execute('''
                    DELETE FROM process_logs 
                    WHERE timestamp < ?
                ''', (cutoff_time,))
                
                # Clean old background processes
                cursor.execute('''
                    DELETE FROM background_processes 
                    WHERE started < ? AND status IN ('completed', 'failed')
                ''', (cutoff_time,))
                
                conn.commit()
                print(f"Cleaned up records older than {max_age_hours} hours")
                
            except Exception as e:
                print(f"Error during cleanup: {e}")
            finally:
                conn.close()
    
    # System State Operations
    def set_system_state(self, key: str, value: Any) -> bool:
        """Set system state value"""
        with self._lock:
            try:
                conn = self._get_connection()
                cursor = conn.cursor()
                
                cursor.execute('''
                    INSERT OR REPLACE INTO system_state (key, value_json, updated)
                    VALUES (?, ?, ?)
                ''', (key, json.dumps(value), datetime.now().isoformat()))
                
                conn.commit()
                return True
                
            except Exception as e:
                print(f"Error setting system state: {e}")
                return False
            finally:
                conn.close()
    
    def get_system_state(self, key: str, default: Any = None) -> Any:
        """Get system state value"""
        with self._lock:
            try:
                conn = self._get_connection()
                cursor = conn.cursor()
                
                cursor.execute('SELECT value_json FROM system_state WHERE key = ?', (key,))
                row = cursor.fetchone()
                
                if row and row['value_json']:
                    return json.loads(row['value_json'])
                
                return default
                
            except Exception as e:
                print(f"Error getting system state: {e}")
                return default
            finally:
                conn.close()
    
    def get_database_stats(self) -> Dict[str, Any]:
        """Get database statistics"""
        with self._lock:
            try:
                conn = self._get_connection()
                cursor = conn.cursor()
                
                stats = {}
                
                # Count records in each table
                tables = ['article_sessions', 'tonal_references', 'background_processes', 'process_logs']
                for table in tables:
                    cursor.execute(f'SELECT COUNT(*) as count FROM {table}')
                    stats[f'{table}_count'] = cursor.fetchone()['count']
                
                # Database file size
                stats['database_size_bytes'] = Path(self.db_path).stat().st_size
                stats['database_path'] = self.db_path
                
                return stats
                
            except Exception as e:
                print(f"Error getting database stats: {e}")
                return {}
            finally:
                conn.close()

# Global database instance
db_manager = None

def get_database() -> DatabaseManager:
    """Get global database manager instance"""
    global db_manager
    if db_manager is None:
        db_manager = DatabaseManager()
    return db_manager

def initialize_database(db_path: str = "data/article_writer.db") -> DatabaseManager:
    """Initialize database with custom path"""
    global db_manager
    db_manager = DatabaseManager(db_path)
    return db_manager