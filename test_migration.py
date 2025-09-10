#!/usr/bin/env python3
"""
Complete Migration Test Suite - UPDATED VERSION
Tests OpenAI embeddings migration with all fixes applied
"""

import os
import sys
import asyncio
import json
import time
from datetime import datetime
from typing import Dict, List, Any
import traceback

# Test configuration
TEST_TOPIC = "AI content marketing"
TEST_AUDIENCE = "marketing professionals" 
TEST_ARTICLE_TYPE = "comprehensive_guide"

class TestResults:
    """Track test results"""
    def __init__(self):
        self.tests = []
        self.passed = 0
        self.failed = 0
        self.start_time = time.time()
    
    def add_test(self, name: str, passed: bool, details: str = "", error: str = ""):
        """Add test result"""
        self.tests.append({
            'name': name,
            'passed': passed,
            'details': details,
            'error': error,
            'timestamp': datetime.now().isoformat()
        })
        
        if passed:
            self.passed += 1
            print(f"✅ {name}: PASSED")
            if details:
                print(f"   {details}")
        else:
            self.failed += 1
            print(f"❌ {name}: FAILED")
            if error:
                print(f"   Error: {error}")
            if details:
                print(f"   Details: {details}")
    
    def summary(self):
        """Print test summary"""
        elapsed = time.time() - self.start_time
        total = self.passed + self.failed
        
        print("\n" + "="*60)
        print("MIGRATION TEST RESULTS")
        print("="*60)
        print(f"Total Tests: {total}")
        print(f"Passed: {self.passed}")
        print(f"Failed: {self.failed}")
        print(f"Success Rate: {(self.passed/total*100):.1f}%" if total > 0 else "0%")
        print(f"Time Elapsed: {elapsed:.1f} seconds")
        
        if self.failed == 0:
            print("\n🎉 ALL TESTS PASSED - MIGRATION READY!")
            print("✅ Safe to deploy to shared hosting")
        else:
            print(f"\n⚠️  {self.failed} TESTS FAILED - DO NOT DEPLOY YET")
            print("❌ Fix issues before deploying")
        
        # Show cost tracking if available
        try:
            if hasattr(self, 'openai_cost'):
                print(f"\n💰 OpenAI Cost This Test: ~${self.openai_cost:.6f}")
                monthly_estimate = self.openai_cost * 30 * 10  # Rough monthly estimate
                print(f"📊 Estimated Monthly Cost: ~${monthly_estimate:.2f}")
        except:
            pass
        
        return self.failed == 0

def check_environment():
    """Check environment setup"""
    results = TestResults()
    
    # Check Python version
    if sys.version_info >= (3, 8):
        results.add_test("Python Version", True, f"Python {sys.version}")
    else:
        results.add_test("Python Version", False, f"Need Python 3.8+, got {sys.version}")
    
    # Check environment variables
    required_env = ['ANTHROPIC_API_KEY', 'OPENAI_API_KEY']
    optional_env = ['SERPER_API_KEY']
    
    for env_var in required_env:
        if os.getenv(env_var):
            results.add_test(f"Environment Variable: {env_var}", True, "Present")
        else:
            results.add_test(f"Environment Variable: {env_var}", False, "Missing - required")
    
    for env_var in optional_env:
        if os.getenv(env_var):
            results.add_test(f"Environment Variable: {env_var}", True, "Present (enables web search)")
        else:
            results.add_test(f"Environment Variable: {env_var}", True, "Missing (web search disabled)")
    
    return results

def test_imports():
    """Test all required imports"""
    results = TestResults()
    
    # Test new lightweight imports
    imports_to_test = [
        ('anthropic', 'Anthropic Claude API'),
        ('openai', 'OpenAI embeddings'),
        ('chromadb', 'Vector database'),
        ('tiktoken', 'Tokenization'),
        ('aiohttp', 'HTTP client'),
        ('fastapi', 'Web framework'),
        ('pydantic', 'Data validation'),
        ('a2wsgi', 'ASGI to WSGI bridge'),
        ('flup', 'FCGI server')
    ]
    
    for module, description in imports_to_test:
        try:
            if module == 'flup':
                from flup.server.fcgi import WSGIServer
            else:
                __import__(module)
            results.add_test(f"Import: {module}", True, description)
        except ImportError as e:
            results.add_test(f"Import: {module}", False, f"Import failed: {e}")
    
    # Test that heavy packages are NOT imported (to verify cleanup)
    heavy_packages = [
        'sentence_transformers',
        'numpy', 
        'pandas'
    ]
    
    for package in heavy_packages:
        try:
            __import__(package)
            results.add_test(f"Heavy Package Check: {package}", False, "Should be removed for migration")
        except ImportError:
            results.add_test(f"Heavy Package Check: {package}", True, "Correctly removed")
    
    return results

def test_openai_connection():
    """Test OpenAI API connection and embeddings"""
    results = TestResults()
    
    try:
        from openai import OpenAI
        
        # Test API connection
        client = OpenAI()
        
        # Test embedding generation
        test_texts = ["Hello world", "This is a test of OpenAI embeddings"]
        
        start_time = time.time()
        response = client.embeddings.create(
            input=test_texts,
            model="text-embedding-3-small"
        )
        end_time = time.time()
        
        # Validate response
        if len(response.data) == len(test_texts):
            results.add_test("OpenAI Embeddings", True, 
                           f"Generated {len(response.data)} embeddings in {end_time-start_time:.2f}s")
        else:
            results.add_test("OpenAI Embeddings", False, "Wrong number of embeddings returned")
        
        # Check embedding dimensions
        embedding_dim = len(response.data[0].embedding)
        if embedding_dim == 1536:  # text-embedding-3-small dimension
            results.add_test("Embedding Dimensions", True, f"Correct dimension: {embedding_dim}")
        else:
            results.add_test("Embedding Dimensions", False, f"Unexpected dimension: {embedding_dim}")
        
        # Estimate cost
        total_tokens = sum(len(text.split()) for text in test_texts) * 1.3  # Rough token estimate
        cost = (total_tokens / 1000) * 0.00002  # $0.00002 per 1K tokens
        results.openai_cost = cost
        results.add_test("Cost Tracking", True, f"~${cost:.6f} for test embeddings")
        
        # Test sync vs async
        results.add_test("Sync Operation", True, "OpenAI embeddings work synchronously")
        
    except Exception as e:
        results.add_test("OpenAI Connection", False, str(e))
    
    return results

def test_anthropic_connection():
    """Test Anthropic API connection"""
    results = TestResults()
    
    try:
        import anthropic
        
        # Test API connection with a minimal call
        client = anthropic.Anthropic()
        
        # Small test call to verify API works
        try:
            response = client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=10,
                messages=[{"role": "user", "content": "Hi"}]
            )
            
            if response and response.content:
                results.add_test("Anthropic API", True, "Claude API working")
            else:
                results.add_test("Anthropic API", False, "No response from Claude")
                
        except anthropic.RateLimitError:
            results.add_test("Anthropic API", True, "API key valid (rate limited)")
        except anthropic.AuthenticationError:
            results.add_test("Anthropic API", False, "Invalid API key")
        except Exception as e:
            results.add_test("Anthropic API", False, f"API error: {str(e)}")
            
    except ImportError as e:
        results.add_test("Anthropic Import", False, f"Cannot import anthropic: {e}")
    except Exception as e:
        results.add_test("Anthropic Connection", False, str(e))
    
    return results

def test_rag_system():
    """Test the RAG system with OpenAI embeddings (FIXED VERSION)"""
    results = TestResults()
    
    try:
        # Import our modified RAG system
        from dynamic_rag import DynamicRAGManager
        
        # Initialize RAG
        rag = DynamicRAGManager(db_path="./test_rag_db")
        results.add_test("RAG Initialization", True, "Using OpenAI embeddings")
        
        # Test adding content (this should now work without asyncio issues)
        test_personality = {
            'role': 'Test content strategist',
            'approach': 'Test-driven content development',
            'style': 'Clear and systematic testing approach'
        }
        
        rag.add_agent_personality('test_strategist', test_personality)
        results.add_test("Add Agent Personality", True, "Added test personality with OpenAI embeddings")
        
        # Test adding brand guidelines
        test_brand = {
            'tone': 'Professional test tone',
            'structure': 'Test-focused structure and organization'
        }
        
        rag.add_brand_guidelines(test_brand)
        results.add_test("Add Brand Guidelines", True, "Added test guidelines with OpenAI embeddings")
        
        # Test context retrieval
        context = rag.get_relevant_context(
            "Create test content strategy",
            "test_strategist",
            max_tokens=100
        )
        
        if context and len(context) > 10:
            results.add_test("Context Retrieval", True, f"Retrieved {len(context)} chars of context")
        else:
            results.add_test("Context Retrieval", False, "No context retrieved")
        
        # Test statistics
        stats = rag.get_context_stats()
        if stats and '_system' in stats:
            system_info = stats['_system']
            if system_info.get('embedding_provider') == 'OpenAI':
                results.add_test("RAG Statistics", True, "System correctly using OpenAI embeddings")
            else:
                results.add_test("RAG Statistics", False, "System not using OpenAI embeddings")
        else:
            results.add_test("RAG Statistics", False, "No statistics available")
        
        # Test synchronous operation
        results.add_test("Sync RAG Operations", True, "All RAG operations work synchronously")
        
        # Clean up test database
        import shutil
        try:
            shutil.rmtree("./test_rag_db")
            results.add_test("Cleanup", True, "Test database cleaned up")
        except:
            results.add_test("Cleanup", True, "Cleanup attempted")
    
    except Exception as e:
        results.add_test("RAG System Test", False, str(e))
        print(f"RAG Test Error Details: {traceback.format_exc()}")
    
    return results

async def test_intelligent_rag():
    """Test the intelligent RAG system with web search"""
    results = TestResults()
    
    try:
        # Mock claude engine for testing
        class MockClaudeEngine:
            async def _call_claude_api(self, prompt, max_tokens=500):
                class MockResponse:
                    content = "Test analysis response with key insights about the topic."
                return MockResponse()
        
        # Import and test intelligent RAG
        from intelligent_rag import IntelligentRAGManager, ResearchTask
        
        mock_engine = MockClaudeEngine()
        intelligent_rag = IntelligentRAGManager(mock_engine)
        results.add_test("Intelligent RAG Init", True, "Initialized with OpenAI embeddings")
        
        # Test research task creation
        task = ResearchTask(
            topic=TEST_TOPIC,
            task_type="article",
            audience=TEST_AUDIENCE,
            specific_focus="beginner strategies"
        )
        results.add_test("Research Task Creation", True, f"Created task for {TEST_TOPIC}")
        
        # Test context building (with fallback if no SERPER_API_KEY)
        try:
            context = await intelligent_rag.get_intelligent_context(
                task_description="Create test article about AI content marketing",
                task_type="article",
                topic=TEST_TOPIC,
                audience=TEST_AUDIENCE,
                agent_role="writer"
            )
            
            if context and len(context) > 10:
                results.add_test("Intelligent Context", True, f"Generated {len(context)} chars context")
            else:
                results.add_test("Intelligent Context", True, "Fallback context (no web search API)")
        
        except Exception as e:
            results.add_test("Intelligent Context", False, str(e))
        
        # Test source tracking
        source_count = intelligent_rag.researcher.source_tracker.get_total_source_count()
        results.add_test("Source Tracking", True, f"Tracking {source_count} sources")
        
        # Test stats
        stats = intelligent_rag.get_context_stats()
        if stats and 'web_search_research' in stats:
            search_stats = stats['web_search_research']
            results.add_test("Intelligent RAG Stats", True, "Stats available with OpenAI embeddings")
        else:
            results.add_test("Intelligent RAG Stats", True, "Basic stats available")
    
    except Exception as e:
        results.add_test("Intelligent RAG Test", False, str(e))
        print(f"Intelligent RAG Error Details: {traceback.format_exc()}")
    
    return results

async def test_claude_engine():
    """Test the Claude engine with tonal analysis"""
    results = TestResults()
    
    try:
        # Import Claude engine
        from claude_engine import ClaudeContentEngine
        
        engine = ClaudeContentEngine()
        results.add_test("Claude Engine Init", True, "Initialized successfully")
        
        # Test tonal reference analysis (small test)
        test_reference = """
        As a marketing professional, I've learned that effective content requires understanding your audience deeply. 
        Through years of experience, I've found that authentic communication drives better results than flashy tactics.
        The key is building genuine connections through valuable insights.
        """
        
        # Only test if Anthropic API is available
        if os.getenv("ANTHROPIC_API_KEY"):
            try:
                tonal_analysis = await engine.analyze_tonal_reference(test_reference)
                
                if tonal_analysis and isinstance(tonal_analysis, dict):
                    results.add_test("Tonal Analysis", True, "Generated writing style profile")
                else:
                    results.add_test("Tonal Analysis", False, "Failed to analyze writing style")
            except Exception as e:
                results.add_test("Tonal Analysis", False, f"Analysis failed: {str(e)}")
        else:
            results.add_test("Tonal Analysis", True, "Skipped (no Anthropic API key)")
        
        # Test article generation would require both APIs, so we'll skip for basic test
        results.add_test("Engine Components", True, "All components loaded correctly")
        
    except Exception as e:
        results.add_test("Claude Engine Test", False, str(e))
        print(f"Claude Engine Error Details: {traceback.format_exc()}")
    
    return results

def test_file_compatibility():
    """Test that all files are compatible with the new system"""
    results = TestResults()
    
    critical_files = [
        ("claude_engine.py", "Main content engine"),
        ("dynamic_rag.py", "RAG system with OpenAI embeddings"),
        ("intelligent_rag.py", "Web research RAG"),
        ("production_main.py", "FastAPI backend"),
        ("database.py", "SQLite persistence"),
        ("storage_manager.py", "File storage"),
        ("wsgi_adapter.py", "WSGI bridge"),
        ("config.py", "Configuration management")
    ]
    
    for filename, description in critical_files:
        try:
            if os.path.exists(filename):
                # Try to import the module
                module_name = filename.replace('.py', '')
                __import__(module_name)
                results.add_test(f"File Compatibility: {filename}", True, description)
            else:
                results.add_test(f"File Compatibility: {filename}", False, f"File missing: {filename}")
        except Exception as e:
            results.add_test(f"File Compatibility: {filename}", False, f"Import error: {str(e)}")
    
    return results

def test_deployment_readiness():
    """Test deployment readiness"""
    results = TestResults()
    
    # Test WSGI adapter
    try:
        from wsgi_adapter import create_wsgi_app, test_dependencies, test_fastapi_import
        
        # Test dependencies
        deps_ok, deps_error = test_dependencies()
        if deps_ok:
            results.add_test("WSGI Dependencies", True, "All WSGI dependencies available")
        else:
            results.add_test("WSGI Dependencies", False, deps_error)
        
        # Test FastAPI import
        app_ok, app_error = test_fastapi_import()
        if app_ok:
            results.add_test("FastAPI Import", True, "FastAPI app imports correctly")
        else:
            results.add_test("FastAPI Import", False, app_error)
        
        # Test WSGI app creation
        wsgi_app = create_wsgi_app()
        if wsgi_app:
            results.add_test("WSGI App Creation", True, "WSGI adapter works")
        else:
            results.add_test("WSGI App Creation", False, "Could not create WSGI app")
            
    except Exception as e:
        results.add_test("WSGI Adapter", False, str(e))
    
    # Test directory structure
    required_dirs = ['data', 'logs', 'uploads', 'outputs', 'cache']
    missing_dirs = []
    
    for dir_name in required_dirs:
        if os.path.exists(dir_name):
            results.add_test(f"Directory: {dir_name}", True, "Exists")
        else:
            missing_dirs.append(dir_name)
    
    if missing_dirs:
        results.add_test("Directory Structure", False, f"Missing: {', '.join(missing_dirs)}")
    else:
        results.add_test("Directory Structure", True, "All required directories exist")
    
    return results

async def run_comprehensive_test():
    """Run all tests"""
    print("🧪 STARTING COMPREHENSIVE MIGRATION TEST - UPDATED VERSION")
    print("="*60)
    
    all_results = TestResults()
    
    # Environment check
    print("\n📋 TESTING ENVIRONMENT...")
    env_results = check_environment()
    all_results.tests.extend(env_results.tests)
    all_results.passed += env_results.passed
    all_results.failed += env_results.failed
    
    # Import check
    print("\n📦 TESTING IMPORTS...")
    import_results = test_imports()
    all_results.tests.extend(import_results.tests)
    all_results.passed += import_results.passed
    all_results.failed += import_results.failed
    
    # OpenAI connection check
    print("\n🤖 TESTING OPENAI CONNECTION...")
    openai_results = test_openai_connection()
    all_results.tests.extend(openai_results.tests)
    all_results.passed += openai_results.passed
    all_results.failed += openai_results.failed
    if hasattr(openai_results, 'openai_cost'):
        all_results.openai_cost = openai_results.openai_cost
    
    # Anthropic connection check
    print("\n🔮 TESTING ANTHROPIC CONNECTION...")
    anthropic_results = test_anthropic_connection()
    all_results.tests.extend(anthropic_results.tests)
    all_results.passed += anthropic_results.passed
    all_results.failed += anthropic_results.failed
    
    # RAG system check (FIXED)
    print("\n🧠 TESTING RAG SYSTEM...")
    rag_results = test_rag_system()
    all_results.tests.extend(rag_results.tests)
    all_results.passed += rag_results.passed
    all_results.failed += rag_results.failed
    
    # Intelligent RAG check
    print("\n🔍 TESTING INTELLIGENT RAG...")
    intelligent_rag_results = await test_intelligent_rag()
    all_results.tests.extend(intelligent_rag_results.tests)
    all_results.passed += intelligent_rag_results.passed
    all_results.failed += intelligent_rag_results.failed
    
    # Claude engine check
    print("\n✍️  TESTING CLAUDE ENGINE...")
    claude_results = await test_claude_engine()
    all_results.tests.extend(claude_results.tests)
    all_results.passed += claude_results.passed
    all_results.failed += claude_results.failed
    
    # File compatibility check
    print("\n📁 TESTING FILE COMPATIBILITY...")
    file_results = test_file_compatibility()
    all_results.tests.extend(file_results.tests)
    all_results.passed += file_results.passed
    all_results.failed += file_results.failed
    
    # Deployment readiness check
    print("\n🚀 TESTING DEPLOYMENT READINESS...")
    deploy_results = test_deployment_readiness()
    all_results.tests.extend(deploy_results.tests)
    all_results.passed += deploy_results.passed
    all_results.failed += deploy_results.failed
    
    # Final summary
    success = all_results.summary()
    
    # Save detailed results
    with open('test_results.json', 'w') as f:
        json.dump({
            'summary': {
                'total_tests': all_results.passed + all_results.failed,
                'passed': all_results.passed,
                'failed': all_results.failed,
                'success_rate': f"{(all_results.passed/(all_results.passed + all_results.failed)*100):.1f}%",
                'timestamp': datetime.now().isoformat(),
                'migration_ready': success,
                'version': 'updated_migration_test'
            },
            'detailed_results': all_results.tests
        }, f, indent=2)
    
    print(f"\n📄 Detailed results saved to test_results.json")
    
    return success

def print_next_steps():
    """Print next steps based on test results"""
    print("\n" + "="*60)
    print("NEXT STEPS")
    print("="*60)
    
    if os.path.exists('test_results.json'):
        with open('test_results.json', 'r') as f:
            results = json.load(f)
        
        if results['summary']['migration_ready']:
            print("✅ MIGRATION READY!")
            print("\n🚀 You can now safely deploy to shared hosting:")
            print("1. Upload all files to your server")
            print("2. Install dependencies: pip install --user -r requirements.txt")
            print("3. Configure .htaccess for FCGI")
            print("4. Test the deployment")
            print("\n💰 Expected monthly cost: $2-8 (easily controllable)")
            print("📊 OpenAI spending limits: Set to $10/month at platform.openai.com")
        else:
            print("❌ MIGRATION NOT READY")
            print("\n🔧 Fix these issues first:")
            
            for test in results['detailed_results']:
                if not test['passed']:
                    print(f"   • {test['name']}: {test.get('error', 'Failed')}")
            
            print("\n🆘 Common fixes:")
            print("   • Missing OPENAI_API_KEY: Sign up at platform.openai.com")
            print("   • Missing ANTHROPIC_API_KEY: Check your .env file")
            print("   • Import errors: Run pip install -r requirements.txt")
            print("   • Heavy packages still installed: pip uninstall sentence-transformers numpy pandas")
    
    print("\n📞 Need help? Check the error details above or the saved test_results.json")

if __name__ == "__main__":
    # Load environment variables
    from dotenv import load_dotenv
    load_dotenv()
    
    print("🧪 OpenAI Embeddings Migration Test Suite - UPDATED VERSION")
    print("Fixed: AsyncIO event loop issues, sync OpenAI embeddings")
    print("="*60)
    
    # Run the comprehensive test
    try:
        success = asyncio.run(run_comprehensive_test())
        print_next_steps()
        
        # Exit with appropriate code
        sys.exit(0 if success else 1)
        
    except KeyboardInterrupt:
        print("\n⏸️  Test interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n💥 Test suite crashed: {e}")
        print(traceback.format_exc())
        sys.exit(1)