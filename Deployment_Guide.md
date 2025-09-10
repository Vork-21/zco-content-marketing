# Enhanced Article Writer - DreamHost Deployment Guide

This guide walks you through deploying your Enhanced Article Writer system to DreamHost shared hosting using FCGI.

## 🎯 Overview

Your system uses:
- **FastAPI** (ASGI) → **a2wsgi bridge** → **WSGI** → **FCGI** → **Apache** → **DreamHost**
- **SQLite database** for persistent storage
- **File system** for uploads and outputs
- **Your proven FCGI pattern** for reliable deployment

## 📋 Prerequisites

- DreamHost shared hosting account
- SSH access to your hosting account
- Python 3.8+ available on the server
- Domain/subdomain configured

## 🚀 Step-by-Step Deployment

### Step 1: Prepare Local Files

1. **Download all files** from this project:
   - `app.fcgi` - FCGI entry point
   - `wsgi_adapter.py` - ASGI to WSGI bridge
   - `production_main.py` - FastAPI app with persistent storage
   - `database.py` - SQLite database manager
   - `storage_manager.py` - File storage system
   - `config.py` - Configuration management
   - `setup.py` - Installation script
   - `.htaccess` - Apache configuration
   - `requirements.txt` - Python dependencies
   - `.env.example` - Environment template
   - Your existing files: `claude_engine.py`, `intelligent_rag.py`, `dynamic_rag.py`, `index.html`

2. **Create your .env file**:
   ```bash
   cp .env.example .env
   # Edit .env with your API keys
   ```

3. **Test locally** (optional but recommended):
   ```bash
   python setup.py  # Validate everything works
   ```

### Step 2: Upload to DreamHost

1. **Connect via SSH or SFTP** to your DreamHost account

2. **Navigate to your domain directory**:
   ```bash
   cd ~/your-domain.com/
   ```

3. **Upload all files** maintaining the structure:
   ```
   your-domain.com/
   ├── app.fcgi                  # Your FCGI entry point
   ├── .htaccess                 # Apache configuration
   ├── index.html                # Frontend
   ├── production_main.py        # FastAPI app
   ├── wsgi_adapter.py          # ASGI bridge
   ├── database.py              # Database manager
   ├── storage_manager.py       # Storage system
   ├── config.py                # Configuration
   ├── setup.py                 # Setup script
   ├── claude_engine.py         # Your AI engine
   ├── intelligent_rag.py       # Research system
   ├── dynamic_rag.py           # RAG system
   ├── requirements.txt         # Dependencies
   ├── .env                     # Your configuration (with real API keys)
   └── .env.example             # Template
   ```

### Step 3: Install Dependencies

1. **SSH into your DreamHost account**

2. **Install Python packages**:
   ```bash
   cd ~/your-domain.com/
   pip install --user -r requirements.txt
   ```

3. **Verify installation**:
   ```bash
   python -c "import fastapi, a2wsgi, flup; print('Core dependencies OK')"
   ```

### Step 4: Set Up Environment

1. **Configure your .env file** with real values:
   ```bash
   nano .env
   ```
   
   Add your actual API keys:
   ```env
   ANTHROPIC_API_KEY=sk-ant-api03-your-actual-key-here
   SERPER_API_KEY=your-serper-key-here
   DATABASE_PATH=./data/article_writer.db
   BASE_STORAGE_PATH=.
   DEPLOYMENT_MODE=production
   DEBUG=false
   ```

2. **Set correct permissions**:
   ```bash
   chmod +x app.fcgi
   chmod 644 .htaccess
   chmod 600 .env  # Keep environment secure
   ```

### Step 5: Initialize System

1. **Run the setup script**:
   ```bash
   python setup.py
   ```
   
   This will:
   - Create required directories
   - Initialize the database
   - Test all components
   - Validate configuration

2. **Check for any errors** and resolve them before proceeding

### Step 6: Test Deployment

1. **Test basic functionality**:
   ```bash
   # Test FCGI directly
   python app.fcgi
   # Should not error immediately
   ```

2. **Test via web browser**:
   - Visit `https://your-domain.com/`
   - Should show your article writer interface
   - Visit `https://your-domain.com/health`
   - Should show system status

### Step 7: Verify All Features

1. **Test file upload**:
   - Upload a writing sample via the interface
   - Check that it persists after page refresh

2. **Test article generation**:
   - Create a test article
   - Verify it appears in sessions list
   - Check that data persists across page reloads

3. **Check logs**:
   ```bash
   tail -f logs/fcgi_error.log
   tail -f logs/wsgi_adapter.log
   tail -f logs/system.log
   ```

## 🔧 Troubleshooting

### Common Issues and Solutions

#### 1. "Import Error" - Missing Dependencies
```bash
# Install missing packages
pip install --user package-name

# Check Python path
python -c "import sys; print(sys.path)"
```

#### 2. "Permission Denied" Errors
```bash
# Fix permissions
chmod +x app.fcgi
chmod -R 755 logs/ data/ uploads/ outputs/
```

#### 3. "Database Error" 
```bash
# Check database path and permissions
ls -la data/
# Reinitialize if needed
python -c "from database import get_database; db = get_database(); print('DB OK')"
```

#### 4. "Configuration Error"
```bash
# Validate configuration
python -c "from config import get_config; c = get_config(); print(c.validate_config())"
```

#### 5. FCGI Not Starting
- Check `logs/fcgi_error.log` for specific errors
- Verify `flup6` is installed: `python -c "from flup.server.fcgi import WSGIServer; print('FCGI OK')"`
- Test WSGI adapter: `python -c "from wsgi_adapter import create_wsgi_app; print('WSGI OK')"`

#### 6. API Keys Not Working
- Verify keys in `.env` file
- Test API access: `python -c "import os; from dotenv import load_dotenv; load_dotenv(); print('Key:', bool(os.getenv('ANTHROPIC_API_KEY')))"`

### Performance Optimization

1. **Monitor resource usage**:
   ```bash
   # Check disk usage
   du -sh data/ uploads/ outputs/ logs/
   
   # Check database size
   ls -lah data/article_writer.db
   ```

2. **Run cleanup regularly**:
   ```bash
   python -c "from database import get_database; get_database().cleanup_old_records()"
   python -c "from storage_manager import get_storage_manager; get_storage_manager().cleanup_old_files()"
   ```

## 🔄 Maintenance

### Regular Tasks

1. **Monitor logs** for errors
2. **Clean up old files** monthly
3. **Backup database** regularly:
   ```bash
   cp data/article_writer.db backups/article_writer_$(date +%Y%m%d).db
   ```
4. **Update dependencies** as needed

### System Updates

1. **Backup everything** before updates
2. **Test changes locally** first
3. **Deploy incrementally** for safety

## 📊 Monitoring

### Check System Health
```bash
# Database stats
python -c "from database import get_database; print(get_database().get_database_stats())"

# Storage stats  
python -c "from storage_manager import get_storage_manager; print(get_storage_manager().get_storage_stats())"

# Configuration status
python -c "from config import get_config; print(get_config().validate_config())"
```

### View Logs
```bash
# Recent errors
tail -20 logs/fcgi_error.log

# System activity
tail -50 logs/system.log

# WSGI adapter status
tail -20 logs/wsgi_adapter.log
```

## 🆘 Getting Help

If you encounter issues:

1. **Check logs first** - they usually contain specific error details
2. **Run `python setup.py`** - validates entire system
3. **Test components individually**:
   - Database: `python -c "from database import get_database; get_database()"`
   - Storage: `python -c "from storage_manager import get_storage_manager; get_storage_manager()"`
   - WSGI: `python -c "from wsgi_adapter import create_wsgi_app; create_wsgi_app()"`

## ✅ Success Checklist

- [ ] All files uploaded to DreamHost
- [ ] Dependencies installed (`pip install --user -r requirements.txt`)
- [ ] `.env` file configured with real API keys
- [ ] Permissions set correctly (`chmod +x app.fcgi`)
- [ ] Setup script completed successfully (`python setup.py`)
- [ ] Website accessible at your domain
- [ ] Health check shows all systems working (`/health`)
- [ ] File upload works and persists
- [ ] Article generation works end-to-end
- [ ] Data persists across page reloads

## 🎉 You're Done!

Your Enhanced Article Writer should now be running on DreamHost with:
- ✅ Persistent storage across sessions
- ✅ File upload for writing style analysis  
- ✅ Complete FastAPI functionality via FCGI
- ✅ Automatic cleanup and maintenance
- ✅ Production-ready error handling

Enjoy your deployed article writing system!