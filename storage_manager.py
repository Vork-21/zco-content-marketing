# storage_manager.py - File System Management for Enhanced Article Writer
import os
import json
import shutil
import tempfile
import hashlib
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple
import threading
import time

class StorageManager:
    """Manage persistent file storage for uploads, outputs, and cache"""
    
    def __init__(self, base_path: str = "."):
        """Initialize storage manager with organized directory structure"""
        self.base_path = Path(base_path).resolve()
        self._lock = threading.RLock()
        
        # Directory structure
        self.directories = {
            'uploads': self.base_path / 'uploads',
            'outputs': self.base_path / 'outputs',
            'articles': self.base_path / 'outputs' / 'articles',
            'cache': self.base_path / 'cache',
            'logs': self.base_path / 'logs',
            'data': self.base_path / 'data',
            'rag_databases': self.base_path / 'rag_databases',
            'temp': self.base_path / 'temp'
        }
        
        # Create all directories
        self._create_directory_structure()
        
        # Cleanup settings
        self._last_cleanup = time.time()
        self._cleanup_interval = 3600  # 1 hour
        
        print(f"Storage manager initialized at: {self.base_path}")
    
    def _create_directory_structure(self):
        """Create all required directories"""
        for name, path in self.directories.items():
            try:
                path.mkdir(parents=True, exist_ok=True)
                # Create .gitkeep files to preserve directory structure
                gitkeep = path / '.gitkeep'
                if not gitkeep.exists():
                    gitkeep.touch()
            except Exception as e:
                print(f"Warning: Could not create directory {path}: {e}")
    
    def _cleanup_if_needed(self):
        """Run cleanup if enough time has passed"""
        current_time = time.time()
        if current_time - self._last_cleanup > self._cleanup_interval:
            self.cleanup_old_files()
            self._last_cleanup = current_time
    
    def get_directory(self, dir_type: str) -> Path:
        """Get path for specific directory type"""
        return self.directories.get(dir_type, self.base_path)
    
    # Tonal Reference File Management
    def save_tonal_reference(self, ref_id: str, filename: str, content: str, 
                           file_type: str) -> Dict[str, Any]:
        """Save tonal reference file and return storage info"""
        with self._lock:
            try:
                # Create unique filename to avoid conflicts
                safe_filename = self._create_safe_filename(filename)
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                stored_filename = f"{ref_id}_{timestamp}_{safe_filename}"
                
                file_path = self.directories['uploads'] / stored_filename
                
                # Save file content
                with open(file_path, 'w', encoding='utf-8') as f:
                    f.write(content)
                
                # Create metadata
                metadata = {
                    'ref_id': ref_id,
                    'original_filename': filename,
                    'stored_filename': stored_filename,
                    'file_path': str(file_path),
                    'file_type': file_type,
                    'file_size': len(content.encode('utf-8')),
                    'stored_at': datetime.now().isoformat(),
                    'content_hash': hashlib.md5(content.encode('utf-8')).hexdigest()
                }
                
                # Save metadata file
                metadata_path = file_path.with_suffix('.meta.json')
                with open(metadata_path, 'w', encoding='utf-8') as f:
                    json.dump(metadata, f, indent=2)
                
                return metadata
                
            except Exception as e:
                print(f"Error saving tonal reference: {e}")
                return {}
    
    def get_tonal_reference_content(self, ref_id: str) -> Optional[str]:
        """Get full content of tonal reference by ID"""
        with self._lock:
            try:
                # Find file by ref_id prefix
                uploads_dir = self.directories['uploads']
                for file_path in uploads_dir.glob(f"{ref_id}_*"):
                    if file_path.suffix not in ['.json', '.meta']:
                        with open(file_path, 'r', encoding='utf-8') as f:
                            return f.read()
                
                return None
                
            except Exception as e:
                print(f"Error getting tonal reference content: {e}")
                return None
    
    def remove_tonal_reference_files(self, ref_id: str) -> bool:
        """Remove all files associated with a tonal reference"""
        with self._lock:
            try:
                uploads_dir = self.directories['uploads']
                removed_files = 0
                
                # Remove all files with this ref_id prefix
                for file_path in uploads_dir.glob(f"{ref_id}_*"):
                    file_path.unlink()
                    removed_files += 1
                
                return removed_files > 0
                
            except Exception as e:
                print(f"Error removing tonal reference files: {e}")
                return False
    
    # Article Output Management
    def save_article_result(self, session_id: str, article_result: Dict[str, Any]) -> str:
        """Save article result and return file path"""
        with self._lock:
            try:
                # Create filename with timestamp
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                filename = f"article_{session_id}_{timestamp}.json"
                file_path = self.directories['articles'] / filename
                
                # Add metadata to result
                article_result['storage_metadata'] = {
                    'session_id': session_id,
                    'saved_at': datetime.now().isoformat(),
                    'file_path': str(file_path),
                    'filename': filename
                }
                
                # Save article result
                with open(file_path, 'w', encoding='utf-8') as f:
                    json.dump(article_result, f, indent=2, ensure_ascii=False)
                
                # Also create a latest symlink for easy access
                latest_path = self.directories['articles'] / f"latest_{session_id}.json"
                if latest_path.exists():
                    latest_path.unlink()
                
                # Create relative symlink
                try:
                    latest_path.symlink_to(filename)
                except OSError:
                    # Fallback for systems that don't support symlinks
                    shutil.copy2(file_path, latest_path)
                
                return str(file_path)
                
            except Exception as e:
                print(f"Error saving article result: {e}")
                return ""
    
    def get_article_result(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Get article result by session ID"""
        with self._lock:
            try:
                # Try latest symlink first
                latest_path = self.directories['articles'] / f"latest_{session_id}.json"
                if latest_path.exists():
                    with open(latest_path, 'r', encoding='utf-8') as f:
                        return json.load(f)
                
                # Fallback: search for files with session_id
                articles_dir = self.directories['articles']
                for file_path in sorted(articles_dir.glob(f"article_{session_id}_*.json"), reverse=True):
                    with open(file_path, 'r', encoding='utf-8') as f:
                        return json.load(f)
                
                return None
                
            except Exception as e:
                print(f"Error getting article result: {e}")
                return None
    
    def list_article_files(self, limit: int = 50) -> List[Dict[str, Any]]:
        """List all article files with metadata"""
        with self._lock:
            try:
                articles_dir = self.directories['articles']
                article_files = []
                
                # Get all JSON files except latest symlinks
                for file_path in sorted(articles_dir.glob("article_*.json"), 
                                      key=lambda p: p.stat().st_mtime, reverse=True):
                    
                    if file_path.name.startswith('latest_'):
                        continue
                    
                    try:
                        stat = file_path.stat()
                        
                        # Extract session_id from filename
                        name_parts = file_path.stem.split('_')
                        session_id = name_parts[1] if len(name_parts) >= 2 else 'unknown'
                        
                        file_info = {
                            'filename': file_path.name,
                            'session_id': session_id,
                            'file_path': str(file_path),
                            'size_bytes': stat.st_size,
                            'created': datetime.fromtimestamp(stat.st_mtime).isoformat(),
                            'size_mb': round(stat.st_size / (1024 * 1024), 2)
                        }
                        
                        article_files.append(file_info)
                        
                        if len(article_files) >= limit:
                            break
                            
                    except Exception as e:
                        print(f"Error processing file {file_path}: {e}")
                        continue
                
                return article_files
                
            except Exception as e:
                print(f"Error listing article files: {e}")
                return []
    
    # Cache Management
    def save_cache_item(self, cache_key: str, data: Any, expiry_hours: int = 24) -> bool:
        """Save item to cache with expiry"""
        with self._lock:
            try:
                cache_file = self.directories['cache'] / f"{cache_key}.json"
                
                cache_data = {
                    'data': data,
                    'cached_at': datetime.now().isoformat(),
                    'expires_at': (datetime.now() + timedelta(hours=expiry_hours)).isoformat(),
                    'cache_key': cache_key
                }
                
                with open(cache_file, 'w', encoding='utf-8') as f:
                    json.dump(cache_data, f, indent=2)
                
                return True
                
            except Exception as e:
                print(f"Error saving cache item: {e}")
                return False
    
    def get_cache_item(self, cache_key: str) -> Optional[Any]:
        """Get item from cache if not expired"""
        with self._lock:
            try:
                cache_file = self.directories['cache'] / f"{cache_key}.json"
                
                if not cache_file.exists():
                    return None
                
                with open(cache_file, 'r', encoding='utf-8') as f:
                    cache_data = json.load(f)
                
                # Check expiry
                expires_at = datetime.fromisoformat(cache_data['expires_at'])
                if datetime.now() > expires_at:
                    cache_file.unlink()  # Remove expired cache
                    return None
                
                return cache_data['data']
                
            except Exception as e:
                print(f"Error getting cache item: {e}")
                return None
    
    # Log Management
    def rotate_log_files(self, max_size_mb: int = 10, max_files: int = 5):
        """Rotate log files when they get too large"""
        with self._lock:
            try:
                logs_dir = self.directories['logs']
                
                for log_file in logs_dir.glob("*.log"):
                    if log_file.stat().st_size > max_size_mb * 1024 * 1024:
                        # Create rotated filename
                        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                        rotated_name = f"{log_file.stem}_{timestamp}.log"
                        rotated_path = logs_dir / rotated_name
                        
                        # Rotate the file
                        shutil.move(log_file, rotated_path)
                        
                        # Clean up old rotated files
                        pattern = f"{log_file.stem}_*.log"
                        rotated_files = sorted(logs_dir.glob(pattern), 
                                             key=lambda p: p.stat().st_mtime, reverse=True)
                        
                        for old_file in rotated_files[max_files:]:
                            old_file.unlink()
                
            except Exception as e:
                print(f"Error rotating log files: {e}")
    
    # Cleanup Operations
    def cleanup_old_files(self, max_age_hours: int = 72):
        """Clean up old temporary and cache files"""
        with self._lock:
            try:
                cutoff_time = datetime.now() - timedelta(hours=max_age_hours)
                cleaned_count = 0
                
                # Clean cache files
                for cache_file in self.directories['cache'].glob("*.json"):
                    try:
                        if datetime.fromtimestamp(cache_file.stat().st_mtime) < cutoff_time:
                            cache_file.unlink()
                            cleaned_count += 1
                    except Exception:
                        continue
                
                # Clean temp files
                for temp_file in self.directories['temp'].glob("*"):
                    try:
                        if datetime.fromtimestamp(temp_file.stat().st_mtime) < cutoff_time:
                            if temp_file.is_file():
                                temp_file.unlink()
                            elif temp_file.is_dir():
                                shutil.rmtree(temp_file)
                            cleaned_count += 1
                    except Exception:
                        continue
                
                # Clean old upload files (keep for longer - 7 days)
                old_cutoff = datetime.now() - timedelta(days=7)
                for upload_file in self.directories['uploads'].glob("*"):
                    try:
                        if (upload_file.name != '.gitkeep' and 
                            datetime.fromtimestamp(upload_file.stat().st_mtime) < old_cutoff):
                            upload_file.unlink()
                            cleaned_count += 1
                    except Exception:
                        continue
                
                if cleaned_count > 0:
                    print(f"Cleaned up {cleaned_count} old files")
                
            except Exception as e:
                print(f"Error during file cleanup: {e}")
    
    def cleanup_orphaned_files(self, session_ids: List[str]):
        """Remove files for sessions that no longer exist"""
        with self._lock:
            try:
                active_sessions = set(session_ids)
                cleaned_count = 0
                
                # Clean article files for non-existent sessions
                for article_file in self.directories['articles'].glob("article_*.json"):
                    try:
                        # Extract session_id from filename
                        name_parts = article_file.stem.split('_')
                        if len(name_parts) >= 2:
                            session_id = name_parts[1]
                            if session_id not in active_sessions:
                                article_file.unlink()
                                cleaned_count += 1
                                
                                # Also remove latest symlink
                                latest_path = self.directories['articles'] / f"latest_{session_id}.json"
                                if latest_path.exists():
                                    latest_path.unlink()
                                    
                    except Exception:
                        continue
                
                if cleaned_count > 0:
                    print(f"Cleaned up {cleaned_count} orphaned files")
                
            except Exception as e:
                print(f"Error cleaning orphaned files: {e}")
    
    # Utility Methods
    def _create_safe_filename(self, filename: str) -> str:
        """Create safe filename by removing problematic characters"""
        # Remove or replace problematic characters
        safe_chars = []
        for char in filename:
            if char.isalnum() or char in '.-_':
                safe_chars.append(char)
            elif char in ' ':
                safe_chars.append('_')
        
        safe_filename = ''.join(safe_chars)
        
        # Ensure it's not too long
        if len(safe_filename) > 100:
            name, ext = os.path.splitext(safe_filename)
            safe_filename = name[:100-len(ext)] + ext
        
        return safe_filename
    
    def get_storage_stats(self) -> Dict[str, Any]:
        """Get storage usage statistics"""
        with self._lock:
            try:
                stats = {
                    'base_path': str(self.base_path),
                    'directories': {}
                }
                
                for name, path in self.directories.items():
                    try:
                        if path.exists():
                            # Count files and calculate total size
                            file_count = 0
                            total_size = 0
                            
                            for item in path.rglob("*"):
                                if item.is_file() and item.name != '.gitkeep':
                                    file_count += 1
                                    total_size += item.stat().st_size
                            
                            stats['directories'][name] = {
                                'path': str(path),
                                'exists': True,
                                'file_count': file_count,
                                'total_size_bytes': total_size,
                                'total_size_mb': round(total_size / (1024 * 1024), 2)
                            }
                        else:
                            stats['directories'][name] = {
                                'path': str(path),
                                'exists': False
                            }
                            
                    except Exception as e:
                        stats['directories'][name] = {
                            'path': str(path),
                            'error': str(e)
                        }
                
                return stats
                
            except Exception as e:
                return {'error': str(e)}
    
    def create_backup(self, backup_name: Optional[str] = None) -> str:
        """Create backup of important data"""
        with self._lock:
            try:
                if not backup_name:
                    backup_name = f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
                
                backup_dir = self.base_path / 'backups' / backup_name
                backup_dir.mkdir(parents=True, exist_ok=True)
                
                # Backup important directories
                important_dirs = ['data', 'outputs', 'uploads']
                
                for dir_name in important_dirs:
                    source_dir = self.directories.get(dir_name)
                    if source_dir and source_dir.exists():
                        target_dir = backup_dir / dir_name
                        shutil.copytree(source_dir, target_dir, dirs_exist_ok=True)
                
                # Create backup metadata
                metadata = {
                    'backup_name': backup_name,
                    'created_at': datetime.now().isoformat(),
                    'directories_backed_up': important_dirs,
                    'backup_path': str(backup_dir)
                }
                
                with open(backup_dir / 'backup_metadata.json', 'w') as f:
                    json.dump(metadata, f, indent=2)
                
                return str(backup_dir)
                
            except Exception as e:
                print(f"Error creating backup: {e}")
                return ""

# Global storage manager instance
storage_manager = None

def get_storage_manager() -> StorageManager:
    """Get global storage manager instance"""
    global storage_manager
    if storage_manager is None:
        storage_manager = StorageManager()
    return storage_manager

def initialize_storage(base_path: str = ".") -> StorageManager:
    """Initialize storage manager with custom base path"""
    global storage_manager
    storage_manager = StorageManager(base_path)
    return storage_manager