# dynamic_rag.py - Dynamic RAG Context Manager
import os
import json
import numpy as np
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass
import chromadb
from chromadb.config import Settings
from sentence_transformers import SentenceTransformer
import tiktoken
from pathlib import Path
import time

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
    """Dynamic RAG system for content context management"""
    
    def __init__(self, db_path: str = "./rag_databases", model_name: str = "all-MiniLM-L6-v2"):
        """
        Initialize dynamic RAG manager
        
        Recommended models:
        - "all-MiniLM-L6-v2": 22MB, fast, good quality
        - "all-mpnet-base-v2": 109MB, slower but better
        - "BAAI/bge-small-en-v1.5": 133MB, excellent retrieval
        """
        self.model_name = model_name
        self.db_path = db_path
        
        # Create database directory
        Path(db_path).mkdir(exist_ok=True)
        
        print(f"Initializing RAG with {model_name}...")
        self.embedder = SentenceTransformer(model_name)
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
        
        print(f"RAG initialized with {self._get_model_size()}MB model")
        print(f"Database location: {db_path}")
    
    def _get_or_create_collection(self, name: str):
        """Get existing or create new collection"""
        try:
            return self.client.get_collection(name)
        except:
            return self.client.create_collection(
                name=name,
                metadata={"hnsw:space": "cosine"}
            )
    
    def _get_model_size(self) -> str:
        """Get estimated model size"""
        sizes = {
            "all-MiniLM-L6-v2": "22",
            "all-mpnet-base-v2": "109",
            "BAAI/bge-small-en-v1.5": "133"
        }
        return sizes.get(self.model_name, "Unknown")
    
    def _count_tokens(self, text: str) -> int:
        """Count tokens in text"""
        return len(self.tokenizer.encode(text))
    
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
        
        self._add_chunks_to_collection('personalities', chunks)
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
        
        self._add_chunks_to_collection('brand', chunks)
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
        
        self._add_chunks_to_collection('knowledge', chunks)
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
        
        self._add_chunks_to_collection('examples', chunks)
        print(f"Added {len(chunks)} example chunks")
    
    def _add_chunks_to_collection(self, collection_name: str, chunks: List[ContextChunk]):
        """Add chunks to collection with embeddings"""
        if not chunks:
            return
        
        collection = self.collections[collection_name]
        
        # Generate embeddings
        contents = [chunk.content for chunk in chunks]
        embeddings = self.embedder.encode(contents, show_progress_bar=False)
        
        # Add to collection
        collection.add(
            ids=[chunk.id for chunk in chunks],
            embeddings=embeddings.tolist(),
            documents=contents,
            metadatas=[chunk.metadata or {} for chunk in chunks]
        )
    
    def get_relevant_context(self, task_description: str, agent_role: str, 
                           max_tokens: int = 200, categories: List[str] = None) -> str:
        """
        Get relevant context for task
        
        Args:
            task_description: What task is being performed
            agent_role: Which agent role (strategist, writer, optimizer)
            max_tokens: Maximum tokens to return
            categories: Which categories to search
        """
        if categories is None:
            categories = ['personality', 'brand', 'knowledge']
        
        # Generate query embedding
        query_embedding = self.embedder.encode([task_description], show_progress_bar=False)[0]
        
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
                    query_embeddings=[query_embedding.tolist()],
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
        """Get statistics about stored contexts"""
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
        
        # Add system info
        stats['_system'] = {
            'model': self.model_name,
            'model_size_mb': self._get_model_size(),
            'database_path': self.db_path
        }
        
        return stats
    
    def search_contexts(self, query: str, category: str = None, limit: int = 5) -> List[Dict]:
        """Search contexts by query"""
        query_embedding = self.embedder.encode([query], show_progress_bar=False)[0]
        
        collections_to_search = [category] if category else list(self.collections.keys())
        
        all_results = []
        
        for coll_name in collections_to_search:
            if coll_name not in self.collections:
                continue
            
            try:
                results = self.collections[coll_name].query(
                    query_embeddings=[query_embedding.tolist()],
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

# Usage example and testing
if __name__ == "__main__":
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
    
    print(f"\nRAG system ready for dynamic updates!")