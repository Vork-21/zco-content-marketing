# dynamic_rag.py - Dynamic RAG Context Manager with OpenAI Embeddings
import os
import json
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass
import chromadb
from chromadb.config import Settings
import tiktoken
from pathlib import Path
import time

# OpenAI for embeddings (replaces sentence-transformers)
import openai
from openai import OpenAI

@dataclass
class ContextChunk:
    """Individual context chunk"""
    id: str
    content: str
    category: str  # 'personality', 'brand', 'knowledge', 'examples'
    agent_role: Optional[str] = None
    tokens: int = 0
    metadata: Dict = None

class DynamicRAGManager:
    """Dynamic RAG system for content context management using OpenAI embeddings"""
    
    def __init__(self, db_path: str = "./rag_databases"):
        """
        Initialize dynamic RAG manager with OpenAI embeddings
        
        Much lighter than sentence-transformers:
        - No 3GB model downloads
        - API-based embeddings
        - Consistent high quality
        """
        self.db_path = db_path
        
        # Create database directory
        Path(db_path).mkdir(exist_ok=True)
        
        # Initialize OpenAI client
        self.openai_api_key = os.getenv("OPENAI_API_KEY")
        if not self.openai_api_key:
            raise ValueError("OPENAI_API_KEY required in .env file for embeddings")
        
        self.openai_client = OpenAI(api_key=self.openai_api_key)
        self.embedding_model = "text-embedding-3-small"  # Cost-effective, good quality
        
        print(f"Initializing RAG with OpenAI embeddings ({self.embedding_model})...")
        self.tokenizer = tiktoken.get_encoding("cl100k_base")
        
        # Initialize ChromaDB
        self.client = chromadb.PersistentClient(
            path=db_path,
            settings=Settings(anonymized_telemetry=False)
        )
        
        # Create collections
        self.collections = {
            'personalities': self._get_or_create_collection('agent_personalities'),
            'brand': self._get_or_create_collection('brand_guidelines'), 
            'knowledge': self._get_or_create_collection('industry_knowledge'),
            'examples': self._get_or_create_collection('content_examples')
        }
        
        # Track API usage for cost monitoring
        self.embedding_requests_today = 0
        self.tokens_processed_today = 0
        
        print(f"RAG initialized with OpenAI embeddings")
        print(f"Database location: {db_path}")
        print(f"Embedding model: {self.embedding_model}")
    
    def _get_or_create_collection(self, name: str):
        """Get existing or create new collection"""
        try:
            return self.client.get_collection(name)
        except:
            return self.client.create_collection(
                name=name,
                metadata={"hnsw:space": "cosine"}
            )
    
    def _count_tokens(self, text: str) -> int:
        """Count tokens in text"""
        return len(self.tokenizer.encode(text))
    
    async def _generate_embeddings(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings using OpenAI API with error handling and cost tracking"""
        if not texts:
            return []
        
        try:
            # Count tokens for cost tracking
            total_tokens = sum(self._count_tokens(text) for text in texts)
            self.tokens_processed_today += total_tokens
            self.embedding_requests_today += 1
            
            # Log cost tracking info
            estimated_cost = (total_tokens / 1000) * 0.00002  # $0.00002 per 1K tokens for text-embedding-3-small
            print(f"Generating embeddings for {len(texts)} texts ({total_tokens} tokens, ~${estimated_cost:.6f})")
            
            # Generate embeddings
            response = self.openai_client.embeddings.create(
                input=texts,
                model=self.embedding_model
            )
            
            # Extract embeddings
            embeddings = [data.embedding for data in response.data]
            
            return embeddings
            
        except openai.RateLimitError as e:
            print(f"OpenAI rate limit hit: {e}")
            # Wait and retry once
            await asyncio.sleep(2)
            try:
                response = self.openai_client.embeddings.create(
                    input=texts,
                    model=self.embedding_model
                )
                return [data.embedding for data in response.data]
            except Exception as retry_e:
                print(f"Retry failed: {retry_e}")
                raise
        
        except openai.AuthenticationError as e:
            print(f"OpenAI authentication error: {e}")
            print("Please check your OPENAI_API_KEY in .env file")
            raise
        
        except Exception as e:
            print(f"OpenAI embedding generation failed: {e}")
            raise
    
    def add_agent_personality(self, agent_role: str, personality_data: Dict[str, str]):
        """Add or update agent personality"""
        chunks = []
        
        # Remove existing personality for this agent
        try:
            existing_ids = self.collections['personalities'].get(
                where={"agent": agent_role}
            )
            if existing_ids and existing_ids['ids']:
                self.collections['personalities'].delete(ids=existing_ids['ids'])
                print(f"Updated existing personality for {agent_role}")
        except:
            pass
        
        # Add new personality chunks
        for key, content in personality_data.items():
            chunk_id = f"{agent_role}_{key}_{int(time.time())}"
            chunk = ContextChunk(
                id=chunk_id,
                content=content,
                category="personality",
                agent_role=agent_role,
                tokens=self._count_tokens(content),
                metadata={"type": key, "agent": agent_role, "updated": time.time()}
            )
            chunks.append(chunk)
        
        # Use asyncio.run for sync interface
        asyncio.run(self._add_chunks_to_collection_async('personalities', chunks))
        print(f"Added {len(chunks)} personality chunks for {agent_role}")
    
    def add_brand_guidelines(self, brand_data: Dict[str, str]):
        """Add or update brand guidelines"""
        chunks = []
        
        # Clear existing brand guidelines
        try:
            existing = self.collections['brand'].get()
            if existing['ids']:
                self.collections['brand'].delete(ids=existing['ids'])
                print("Updated existing brand guidelines")
        except:
            pass
        
        for key, content in brand_data.items():
            chunk_id = f"brand_{key}_{int(time.time())}"
            chunk = ContextChunk(
                id=chunk_id,
                content=content,
                category="brand",
                tokens=self._count_tokens(content),
                metadata={"type": key, "category": "brand", "updated": time.time()}
            )
            chunks.append(chunk)
        
        asyncio.run(self._add_chunks_to_collection_async('brand', chunks))
        print(f"Added {len(chunks)} brand guideline chunks")
    
    def add_industry_knowledge(self, knowledge_data: Dict[str, str]):
        """Add industry knowledge (can accumulate)"""
        chunks = []
        
        for topic, content in knowledge_data.items():
            chunk_id = f"knowledge_{topic}_{int(time.time())}"
            chunk = ContextChunk(
                id=chunk_id,
                content=content,
                category="knowledge",
                tokens=self._count_tokens(content),
                metadata={"topic": topic, "category": "knowledge", "updated": time.time()}
            )
            chunks.append(chunk)
        
        asyncio.run(self._add_chunks_to_collection_async('knowledge', chunks))
        print(f"Added {len(chunks)} knowledge chunks")
    
    def add_content_examples(self, examples_data: Dict[str, str]):
        """Add content examples"""
        chunks = []
        
        for example_type, content in examples_data.items():
            chunk_id = f"example_{example_type}_{int(time.time())}"
            chunk = ContextChunk(
                id=chunk_id,
                content=content,
                category="examples",
                tokens=self._count_tokens(content),
                metadata={"example_type": example_type, "category": "examples", "updated": time.time()}
            )
            chunks.append(chunk)
        
        asyncio.run(self._add_chunks_to_collection_async('examples', chunks))
        print(f"Added {len(chunks)} example chunks")
    
    async def _add_chunks_to_collection_async(self, collection_name: str, chunks: List[ContextChunk]):
        """Add chunks to collection with OpenAI embeddings (async version)"""
        if not chunks:
            return
        
        collection = self.collections[collection_name]
        
        # Generate embeddings using OpenAI
        contents = [chunk.content for chunk in chunks]
        embeddings = await self._generate_embeddings(contents)
        
        # Add to collection
        collection.add(
            ids=[chunk.id for chunk in chunks],
            embeddings=embeddings,
            documents=contents,
            metadatas=[chunk.metadata or {} for chunk in chunks]
        )
    
    def get_relevant_context(self, task_description: str, agent_role: str, 
                           max_tokens: int = 200, categories: List[str] = None) -> str:
        """
        Get relevant context for task using OpenAI embeddings
        
        Args:
            task_description: What task is being performed
            agent_role: Which agent role (strategist, writer, optimizer)
            max_tokens: Maximum tokens to return
            categories: Which categories to search
        """
        if categories is None:
            categories = ['personality', 'brand', 'knowledge']
        
        # Generate query embedding using OpenAI
        try:
            embeddings = asyncio.run(self._generate_embeddings([task_description]))
            if not embeddings:
                print("Failed to generate query embedding")
                return ""
            
            query_embedding = embeddings[0]
        except Exception as e:
            print(f"Error generating query embedding: {e}")
            return ""
        
        all_results = []
        
        # Search each category
        for category in categories:
            if category not in self.collections:
                continue
            
            collection = self.collections[category]
            
            # Build where clause
            where_clause = None
            if category == 'personality':
                where_clause = {"agent": agent_role}
            
            try:
                # Query collection
                results = collection.query(
                    query_embeddings=[query_embedding],
                    n_results=2,  # Top 2 per category
                    where=where_clause
                )
                
                if results['documents'] and results['documents'][0]:
                    for i, doc in enumerate(results['documents'][0]):
                        distance = results['distances'][0][i] if results['distances'] else 0
                        all_results.append({
                            'content': doc,
                            'category': category,
                            'distance': distance,
                            'metadata': results['metadatas'][0][i] if results['metadatas'] else {}
                        })
            except Exception as e:
                print(f"Error querying {category}: {e}")
                continue
        
        if not all_results:
            return ""
        
        # Sort by relevance
        all_results.sort(key=lambda x: x['distance'])
        
        # Build context within token limit
        context_parts = []
        total_tokens = 0
        
        for result in all_results:
            content = result['content']
            tokens = self._count_tokens(content)
            
            if total_tokens + tokens > max_tokens:
                break
            
            # Format by category
            if result['category'] == 'personality':
                context_parts.append(f"Your approach: {content}")
            elif result['category'] == 'brand':
                context_parts.append(f"Brand guideline: {content}")
            elif result['category'] == 'knowledge':
                context_parts.append(f"Industry context: {content}")
            elif result['category'] == 'examples':
                context_parts.append(f"Example: {content}")
            
            total_tokens += tokens
        
        return "\n".join(context_parts) if context_parts else ""
    
    def get_context_stats(self) -> Dict[str, Any]:
        """Get statistics about stored contexts and API usage"""
        stats = {}
        
        for name, collection in self.collections.items():
            try:
                count = collection.count()
                
                # Get sample to check average tokens
                if count > 0:
                    sample = collection.get(limit=min(5, count))
                    avg_tokens = 0
                    if sample['documents']:
                        total_tokens = sum(self._count_tokens(doc) for doc in sample['documents'])
                        avg_tokens = total_tokens / len(sample['documents'])
                
                stats[name] = {
                    'total_chunks': count,
                    'avg_tokens_per_chunk': int(avg_tokens) if count > 0 else 0,
                    'estimated_total_tokens': int(count * avg_tokens) if count > 0 else 0
                }
            except Exception as e:
                stats[name] = {'error': str(e)}
        
        # Add system info including cost tracking
        estimated_daily_cost = (self.tokens_processed_today / 1000) * 0.00002
        stats['_system'] = {
            'embedding_provider': 'OpenAI',
            'embedding_model': self.embedding_model,
            'database_path': self.db_path,
            'api_requests_today': self.embedding_requests_today,
            'tokens_processed_today': self.tokens_processed_today,
            'estimated_cost_today': f"${estimated_daily_cost:.6f}",
            'cost_per_1k_tokens': "$0.00002"
        }
        
        return stats
    
    def search_contexts(self, query: str, category: str = None, limit: int = 5) -> List[Dict]:
        """Search contexts by query using OpenAI embeddings"""
        try:
            embeddings = asyncio.run(self._generate_embeddings([query]))
            if not embeddings:
                return []
            
            query_embedding = embeddings[0]
        except Exception as e:
            print(f"Error generating search embedding: {e}")
            return []
        
        collections_to_search = [category] if category else list(self.collections.keys())
        
        all_results = []
        
        for coll_name in collections_to_search:
            if coll_name not in self.collections:
                continue
            
            try:
                results = self.collections[coll_name].query(
                    query_embeddings=[query_embedding],
                    n_results=limit
                )
                
                if results['documents'] and results['documents'][0]:
                    for i, doc in enumerate(results['documents'][0]):
                        all_results.append({
                            'content': doc,
                            'category': coll_name,
                            'distance': results['distances'][0][i] if results['distances'] else 0,
                            'metadata': results['metadatas'][0][i] if results['metadatas'] else {}
                        })
            except Exception as e:
                print(f"Error searching {coll_name}: {e}")
        
        # Sort by relevance and limit
        all_results.sort(key=lambda x: x['distance'])
        return all_results[:limit]
    
    def clear_collection(self, collection_name: str):
        """Clear specific collection"""
        if collection_name not in self.collections:
            return False
        
        try:
            # Delete collection and recreate
            self.client.delete_collection(collection_name)
            self.collections[collection_name] = self._get_or_create_collection(collection_name)
            print(f"Cleared {collection_name} collection")
            return True
        except Exception as e:
            print(f"Error clearing {collection_name}: {e}")
            return False
    
    def clear_agent_personality(self, agent_role: str):
        """Clear personality for specific agent"""
        try:
            existing = self.collections['personalities'].get(
                where={"agent": agent_role}
            )
            if existing['ids']:
                self.collections['personalities'].delete(ids=existing['ids'])
                print(f"Cleared personality for {agent_role}")
                return True
        except Exception as e:
            print(f"Error clearing personality for {agent_role}: {e}")
        return False
    
    def backup_database(self, backup_path: str):
        """Create backup of database"""
        try:
            import shutil
            shutil.copytree(self.db_path, backup_path)
            print(f"Database backed up to {backup_path}")
            return True
        except Exception as e:
            print(f"Backup failed: {e}")
            return False
    
    def get_collection_preview(self, collection_name: str, limit: int = 3) -> List[Dict]:
        """Get preview of collection contents"""
        if collection_name not in self.collections:
            return []
        
        try:
            results = self.collections[collection_name].get(limit=limit)
            preview = []
            
            if results['documents']:
                for i, doc in enumerate(results['documents']):
                    preview.append({
                        'id': results['ids'][i] if results['ids'] else f"item_{i}",
                        'content_preview': doc[:100] + "..." if len(doc) > 100 else doc,
                        'tokens': self._count_tokens(doc),
                        'metadata': results['metadatas'][i] if results['metadatas'] else {}
                    })
            
            return preview
        except Exception as e:
            print(f"Error getting preview for {collection_name}: {e}")
            return []

# Compatibility function for testing
def test_openai_embeddings():
    """Test OpenAI embeddings functionality"""
    try:
        client = OpenAI()
        response = client.embeddings.create(
            input=["Hello world", "This is a test"],
            model="text-embedding-3-small"
        )
        print(f"✅ OpenAI embeddings working: {len(response.data)} embeddings generated")
        print(f"✅ Embedding dimension: {len(response.data[0].embedding)}")
        return True
    except Exception as e:
        print(f"❌ OpenAI embeddings test failed: {e}")
        return False

# Usage example and testing
if __name__ == "__main__":
    # Test OpenAI connection first
    print("Testing OpenAI embeddings...")
    if not test_openai_embeddings():
        exit(1)
    
    # Initialize RAG manager
    rag = DynamicRAGManager()
    
    # Test adding personality
    test_personality = {
        'role': 'Content strategist specializing in professional audiences',
        'approach': 'Data-driven planning with clear frameworks and actionable insights',
        'style': 'Professional, strategic, structured thinking with specific recommendations'
    }
    
    rag.add_agent_personality('strategist', test_personality)
    
    # Test adding brand guidelines
    test_brand = {
        'tone': 'Professional yet accessible, authoritative but not academic',
        'structure': 'Clear hierarchies, logical flow, actionable takeaways'
    }
    
    rag.add_brand_guidelines(test_brand)
    
    # Test context retrieval
    context = rag.get_relevant_context(
        "Create content strategy for AI marketing",
        "strategist",
        max_tokens=150
    )
    
    print("\nRetrieved Context:")
    print("-" * 50)
    print(context)
    print("-" * 50)
    
    # Show stats
    stats = rag.get_context_stats()
    print("\nRAG Statistics:")
    for category, stat in stats.items():
        print(f"{category}: {stat}")
    
    print(f"\n✅ RAG system ready with OpenAI embeddings!")