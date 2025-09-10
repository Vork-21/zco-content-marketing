# intelligent_rag.py - Real Web Search Driven RAG System with OpenAI Embeddings
import os
import json
import asyncio
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass
import time
from datetime import datetime, timedelta
import hashlib
import re
from collections import defaultdict

# Web search integration using Serper API with async HTTP
import aiohttp

# Import base RAG system with error handling
try:
    from dynamic_rag import DynamicRAGManager
    RAG_AVAILABLE = True
except ImportError as e:
    print(f"Dynamic RAG manager not available: {e}")
    print("Install missing dependencies: pip install chromadb openai")
    RAG_AVAILABLE = False
    
    # Create fallback class
    class DynamicRAGManager:
        def __init__(self, *args, **kwargs):
            pass
        def add_agent_personality(self, *args): pass
        def add_brand_guidelines(self, *args): pass  
        def add_industry_knowledge(self, *args): pass
        def get_relevant_context(self, *args, **kwargs): return ""
        def get_context_stats(self): return {"error": "RAG dependencies not available"}

@dataclass
class ResearchTask:
    """Research task for building context"""
    topic: str
    task_type: str  # 'strategy' or 'article'
    audience: str
    specific_focus: Optional[str] = None

@dataclass
class SourceItem:
    """Individual source item with all required properties"""
    title: str
    link: str
    snippet: str
    date: str = ""
    search_query: str = ""
    relevance_score: float = 1.0
    timestamp: datetime = None
    domain: str = ""
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now()
        if not self.domain and self.link:
            self.domain = self._extract_domain(self.link)
    
    def _extract_domain(self, url: str) -> str:
        """Extract domain from URL"""
        try:
            from urllib.parse import urlparse
            parsed = urlparse(url)
            return parsed.netloc
        except:
            return url.split('//')[1].split('/')[0] if '//' in url else url

class SourceTracker:
    """Enhanced source tracking system for research citations"""
    
    def __init__(self, max_sources_per_task: int = 50):
        self.sources_by_task = defaultdict(list)  # task_key -> List[SourceItem]
        self.all_sources = []  # Global list of all sources
        self.max_sources_per_task = max_sources_per_task
        self.source_lookup = {}  # url -> SourceItem for deduplication
    
    def add_sources(self, task_key: str, sources: List[Dict[str, Any]], 
                   search_query: str = "", relevance_score: float = 1.0):
        """Add sources from search results"""
        added_count = 0
        
        for source_data in sources:
            # Create SourceItem from search result
            try:
                source_item = SourceItem(
                    title=source_data.get('title', 'No title'),
                    link=source_data.get('link', ''),
                    snippet=source_data.get('snippet', ''),
                    date=source_data.get('date', ''),
                    search_query=search_query,
                    relevance_score=relevance_score,
                    timestamp=datetime.now()
                )
                
                # Skip if no valid link
                if not source_item.link:
                    continue
                
                # Check for duplicates by URL
                if source_item.link not in self.source_lookup:
                    self.source_lookup[source_item.link] = source_item
                    self.sources_by_task[task_key].append(source_item)
                    self.all_sources.append(source_item)
                    added_count += 1
                
                # Limit sources per task
                if len(self.sources_by_task[task_key]) >= self.max_sources_per_task:
                    break
                    
            except Exception as e:
                print(f"Error adding source: {e}")
                continue
        
        print(f"Added {added_count} new sources for task {task_key}")
        return added_count
    
    def get_recent_sources(self, limit: int = 15, task_key: str = None) -> List[SourceItem]:
        """Get recent sources, optionally filtered by task"""
        if task_key:
            sources = self.sources_by_task.get(task_key, [])
        else:
            sources = self.all_sources
        
        # Sort by timestamp (most recent first)
        sorted_sources = sorted(sources, key=lambda x: x.timestamp, reverse=True)
        return sorted_sources[:limit]
    
    def export_sources_for_task(self, task_key: str) -> List[Dict[str, str]]:
        """Export sources for a task in the format expected by claude_engine"""
        sources = self.sources_by_task.get(task_key, [])
        
        exported = []
        for source in sources:
            exported.append({
                'title': source.title,
                'link': source.link,
                'snippet': source.snippet,
                'date': source.date,
                'domain': source.domain,
                'search_query': source.search_query,
                'relevance_score': source.relevance_score,
                'timestamp': source.timestamp.isoformat()
            })
        
        return exported
    
    def get_task_source_count(self, task_key: str) -> int:
        """Get number of sources for a specific task"""
        return len(self.sources_by_task.get(task_key, []))
    
    def get_total_source_count(self) -> int:
        """Get total number of unique sources"""
        return len(self.all_sources)
    
    def clear_old_sources(self, max_age_hours: int = 24):
        """Clean up sources older than specified hours"""
        cutoff_time = datetime.now() - timedelta(hours=max_age_hours)
        
        # Remove from all_sources
        self.all_sources = [s for s in self.all_sources if s.timestamp > cutoff_time]
        
        # Remove from task-specific sources
        for task_key in list(self.sources_by_task.keys()):
            self.sources_by_task[task_key] = [
                s for s in self.sources_by_task[task_key] 
                if s.timestamp > cutoff_time
            ]
            
            # Remove empty task entries
            if not self.sources_by_task[task_key]:
                del self.sources_by_task[task_key]
        
        # Rebuild lookup
        self.source_lookup = {s.link: s for s in self.all_sources}

class WebResearcher:
    """Real web search researcher that builds RAG context from actual search results"""
    
    def __init__(self, claude_engine, rag_manager: DynamicRAGManager):
        self.claude_engine = claude_engine
        self.rag_manager = rag_manager
        self.serper_api_key = os.getenv("SERPER_API_KEY")
        
        if not self.serper_api_key:
            print("Warning: SERPER_API_KEY not found - web research will be limited")
        
        # Initialize source tracker
        self.source_tracker = SourceTracker()
        
        # Cache to avoid re-searching same topics (with size limit)
        self.research_cache = {}
        self.cache_duration = timedelta(hours=6)  # Search results valid for 6 hours
        self.max_cache_size = 100  # Prevent unlimited cache growth
        
        # Enhanced search rate limiting
        self.last_search_time = 0
        self.min_search_interval = 1  # 1 second between searches
        self.consecutive_failures = 0
        self.backoff_multiplier = 2
    
    async def build_dynamic_context(self, task: ResearchTask) -> Dict[str, Any]:
        """Main method: Build context from real web search results with source tracking"""
        print(f"Researching {task.topic} with real web search...")
        
        # Generate unique task key for source tracking
        task_key = f"{task.topic}_{task.task_type}_{int(time.time())}"
        
        try:
            # Check cache first
            cache_key = self._generate_cache_key(task)
            if self._is_cache_valid(cache_key):
                print("Using cached web search results")
                cached_context = self.research_cache[cache_key]['context']
                
                # Still add sources to tracker for this task
                if 'search_results' in self.research_cache[cache_key]:
                    self.source_tracker.add_sources(
                        task_key, 
                        self.research_cache[cache_key]['search_results'],
                        search_query=f"Cached: {task.topic}"
                    )
                
                return cached_context
            
            # Clean cache if it's getting too large
            self._cleanup_cache()
            
            # Conduct fresh web research with source tracking
            context = await self._conduct_comprehensive_web_research(task, task_key)
            
            # Cache the results
            self.research_cache[cache_key] = {
                'context': context,
                'timestamp': datetime.now(),
                'task': task,
                'search_results': context.get('_raw_search_results', [])
            }
            
            # Update RAG databases with research findings (using OpenAI embeddings)
            await self._update_rag_with_research(context, task)
            
            # Reset failure counter on success
            self.consecutive_failures = 0
            
            return context
            
        except Exception as e:
            print(f"Dynamic context building failed: {e}")
            self.consecutive_failures += 1
            
            # Return fallback context on failure
            return self._fallback_research_context(task)
    
    async def _conduct_comprehensive_web_research(self, task: ResearchTask, task_key: str) -> Dict[str, Any]:
        """Conduct comprehensive web research using real search with source tracking"""
        
        if not self.serper_api_key:
            return self._fallback_research_context(task)
        
        all_search_results = []  # Track all raw search results
        
        # Step 1: Industry Analysis
        print("Searching for industry insights...")
        industry_context, industry_results = await self._search_industry_context(task, task_key)
        all_search_results.extend(industry_results)
        
        # Step 2: Audience Research
        print("Searching for audience insights...")
        audience_context, audience_results = await self._search_audience_context(task, task_key)
        all_search_results.extend(audience_results)
        
        # Step 3: Content Trends
        print("Searching for content trends...")
        content_trends, trends_results = await self._search_content_trends(task, task_key)
        all_search_results.extend(trends_results)
        
        # Step 4: Best Practices
        print("Searching for best practices...")
        best_practices, practices_results = await self._search_best_practices(task, task_key)
        all_search_results.extend(practices_results)
        
        # Step 5: Recent Developments
        print("Searching for recent developments...")
        recent_developments, recent_results = await self._search_recent_developments(task, task_key)
        all_search_results.extend(recent_results)
        
        context = {
            'industry_analysis': industry_context,
            'audience_insights': audience_context,
            'content_trends': content_trends,
            'best_practices': best_practices,
            'recent_developments': recent_developments,
            'research_metadata': {
                'topic': task.topic,
                'task_type': task.task_type,
                'audience': task.audience,
                'search_timestamp': datetime.now().isoformat(),
                'research_method': 'real_web_search',
                'total_sources': len(all_search_results),
                'task_key': task_key,
                'embedding_provider': 'OpenAI'  # Note the change
            },
            '_raw_search_results': all_search_results  # For caching
        }
        
        return context
    
    async def _web_search(self, query: str, num_results: int = 8) -> Tuple[List[Dict[str, str]], List[Dict[str, str]]]:
        """Perform actual web search using Serper API - returns (processed_results, raw_results)"""
        
        # Enhanced rate limiting with backoff
        current_time = time.time()
        wait_time = self.min_search_interval
        
        if self.consecutive_failures > 0:
            wait_time *= (self.backoff_multiplier ** min(self.consecutive_failures, 3))
        
        if current_time - self.last_search_time < wait_time:
            sleep_duration = wait_time - (current_time - self.last_search_time)
            await asyncio.sleep(sleep_duration)
        
        try:
            # Serper API endpoint and headers
            url = "https://google.serper.dev/search"
            headers = {
                'X-API-KEY': self.serper_api_key,
                'Content-Type': 'application/json'
            }
            
            payload = {
                "q": query,
                "num": num_results
            }
            
            # Make async request using aiohttp with timeout
            timeout = aiohttp.ClientTimeout(total=30)  # 30 second timeout
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(url, headers=headers, json=payload) as response:
                    if response.status == 200:
                        results = await response.json()
                        self.last_search_time = time.time()
                        
                        # Extract organic results from Serper format
                        organic_results = results.get("organic", [])
                        
                        search_results = []
                        raw_results = []
                        
                        for result in organic_results:
                            processed_result = {
                                "title": result.get("title", ""),
                                "snippet": result.get("snippet", ""),
                                "link": result.get("link", ""),
                                "date": result.get("date", "")
                            }
                            search_results.append(processed_result)
                            raw_results.append(result)  # Keep raw result for source tracking
                        
                        print(f"Found {len(search_results)} results for: {query}")
                        return search_results, raw_results
                    else:
                        error_text = await response.text()
                        raise Exception(f"Serper API error {response.status}: {error_text}")
            
        except asyncio.TimeoutError:
            print(f"Web search timeout for '{query}'")
            self.consecutive_failures += 1
            return [], []
        except Exception as e:
            print(f"Web search failed for '{query}': {str(e)}")
            self.consecutive_failures += 1
            return [], []
    
    async def _search_industry_context(self, task: ResearchTask, task_key: str) -> Tuple[Dict[str, Any], List[Dict]]:
        """Search for real industry context and trends - returns (analysis, raw_results)"""
        
        # Generate search queries for industry analysis
        queries = [
            f"{task.topic} industry trends 2024 2025",
            f"{task.topic} market analysis challenges opportunities",
            f"{task.topic} industry report statistics data"
        ]
        
        all_results = []
        all_raw_results = []
        
        for query in queries:
            results, raw_results = await self._web_search(query, num_results=5)
            all_results.extend(results)
            all_raw_results.extend(raw_results)
            
            # Add sources to tracker
            self.source_tracker.add_sources(task_key, results, search_query=query, relevance_score=1.0)
        
        if not all_results:
            return self._fallback_industry_context(task), []
        
        # Use Claude to analyze and extract insights from real search results
        analysis_prompt = f"""Analyze these real search results about {task.topic} and extract key industry insights:

Search Results:
{self._format_search_results_for_analysis(all_results[:10])}

Extract and summarize:
1. Current market conditions and key trends
2. Major challenges facing the industry
3. Emerging opportunities and innovations  
4. Key statistics and data points mentioned
5. Notable companies or thought leaders mentioned

Focus on factual information from the search results. Don't add speculation."""

        try:
            response = await self.claude_engine._call_claude_api(analysis_prompt, max_tokens=800)
            analysis = self._parse_analysis_response(response.content)
            
            result = {
                'market_conditions': analysis.get('market_conditions', ''),
                'key_challenges': analysis.get('key_challenges', ''),
                'opportunities': analysis.get('opportunities', ''),
                'key_statistics': analysis.get('key_statistics', ''),
                'industry_leaders': analysis.get('industry_leaders', ''),
                'source_count': len(all_results),
                'research_method': 'web_search_analysis',
                'embedding_provider': 'OpenAI'
            }
            
            return result, all_raw_results
            
        except Exception as e:
            print(f"Industry analysis failed: {e}")
            return self._fallback_industry_context(task), all_raw_results
    
    async def _search_audience_context(self, task: ResearchTask, task_key: str) -> Tuple[Dict[str, Any], List[Dict]]:
        """Search for real audience insights and preferences - returns (analysis, raw_results)"""
        
        queries = [
            f"{task.audience} content preferences behavior 2024",
            f"{task.audience} {task.topic} challenges pain points",
            f"content marketing {task.audience} effective strategies"
        ]
        
        all_results = []
        all_raw_results = []
        
        for query in queries:
            results, raw_results = await self._web_search(query, num_results=5)
            all_results.extend(results)
            all_raw_results.extend(raw_results)
            
            # Add sources to tracker
            self.source_tracker.add_sources(task_key, results, search_query=query, relevance_score=1.0)
        
        if not all_results:
            return self._fallback_audience_context(task), []
        
        analysis_prompt = f"""Analyze these search results about {task.audience} and {task.topic} to extract audience insights:

Search Results:
{self._format_search_results_for_analysis(all_results[:10])}

Extract information about:
1. Demographics and characteristics of {task.audience}
2. Content consumption preferences and behaviors
3. Common challenges and pain points related to {task.topic}
4. Communication preferences and effective messaging approaches
5. Decision-making factors and influences

Base your analysis only on information found in the search results."""

        try:
            response = await self.claude_engine._call_claude_api(analysis_prompt, max_tokens=600)
            analysis = self._parse_analysis_response(response.content)
            
            result = {
                'demographics': analysis.get('demographics', ''),
                'content_preferences': analysis.get('content_preferences', ''),
                'pain_points': analysis.get('pain_points', ''),
                'communication_preferences': analysis.get('communication_preferences', ''),
                'decision_factors': analysis.get('decision_factors', ''),
                'source_count': len(all_results),
                'research_method': 'web_search_analysis',
                'embedding_provider': 'OpenAI'
            }
            
            return result, all_raw_results
            
        except Exception as e:
            print(f"Audience analysis failed: {e}")
            return self._fallback_audience_context(task), all_raw_results
    
    async def _search_content_trends(self, task: ResearchTask, task_key: str) -> Tuple[Dict[str, Any], List[Dict]]:
        """Search for current content trends and formats - returns (analysis, raw_results)"""
        
        queries = [
            f"{task.topic} content marketing trends 2024 2025",
            f"effective content formats {task.audience} engagement",
            f"{task.topic} social media content strategies that work"
        ]
        
        all_results = []
        all_raw_results = []
        
        for query in queries:
            results, raw_results = await self._web_search(query, num_results=4)
            all_results.extend(results)
            all_raw_results.extend(raw_results)
            
            # Add sources to tracker
            self.source_tracker.add_sources(task_key, results, search_query=query, relevance_score=1.0)
        
        if not all_results:
            return self._fallback_content_trends(task), []
        
        analysis_prompt = f"""Analyze these search results to identify current content trends for {task.topic}:

Search Results:
{self._format_search_results_for_analysis(all_results[:8])}

Extract insights about:
1. Trending content formats and types
2. Effective content strategies mentioned
3. Platform-specific recommendations  
4. Timing and frequency suggestions
5. Engagement tactics that are working

Focus on actionable trends and strategies mentioned in the results."""

        try:
            response = await self.claude_engine._call_claude_api(analysis_prompt, max_tokens=600)
            analysis = self._parse_analysis_response(response.content)
            
            result = {
                'trending_formats': analysis.get('trending_formats', ''),
                'effective_strategies': analysis.get('effective_strategies', ''),
                'platform_recommendations': analysis.get('platform_recommendations', ''),
                'timing_insights': analysis.get('timing_insights', ''),
                'engagement_tactics': analysis.get('engagement_tactics', ''),
                'source_count': len(all_results),
                'research_method': 'web_search_analysis',
                'embedding_provider': 'OpenAI'
            }
            
            return result, all_raw_results
            
        except Exception as e:
            print(f"Content trends analysis failed: {e}")
            return self._fallback_content_trends(task), all_raw_results
    
    async def _search_best_practices(self, task: ResearchTask, task_key: str) -> Tuple[Dict[str, Any], List[Dict]]:
        """Search for best practices in the topic area - returns (analysis, raw_results)"""
        
        if task.task_type == 'strategy':
            queries = [
                f"{task.topic} content strategy best practices 2024",
                f"successful {task.topic} marketing strategies case studies"
            ]
        else:
            queries = [
                f"how to write effective {task.topic} content",
                f"{task.topic} writing best practices professional"
            ]
        
        all_results = []
        all_raw_results = []
        
        for query in queries:
            results, raw_results = await self._web_search(query, num_results=5)
            all_results.extend(results)
            all_raw_results.extend(raw_results)
            
            # Add sources to tracker
            self.source_tracker.add_sources(task_key, results, search_query=query, relevance_score=1.0)
        
        if not all_results:
            return {'research_method': 'fallback', 'error': 'No search results available'}, []
        
        analysis_prompt = f"""Analyze these search results for best practices in {task.topic} {task.task_type}:

Search Results:
{self._format_search_results_for_analysis(all_results[:8])}

Extract:
1. Proven methodologies and frameworks mentioned
2. Success factors and key recommendations
3. Common mistakes to avoid
4. Tools and resources recommended
5. Measurement and optimization approaches

Focus on actionable best practices from the search results."""

        try:
            response = await self.claude_engine._call_claude_api(analysis_prompt, max_tokens=600)
            analysis = self._parse_analysis_response(response.content)
            
            result = {
                'proven_methodologies': analysis.get('proven_methodologies', ''),
                'success_factors': analysis.get('success_factors', ''),
                'common_mistakes': analysis.get('common_mistakes', ''),
                'recommended_tools': analysis.get('recommended_tools', ''),
                'measurement_approaches': analysis.get('measurement_approaches', ''),
                'source_count': len(all_results),
                'research_method': 'web_search_analysis',
                'embedding_provider': 'OpenAI'
            }
            
            return result, all_raw_results
            
        except Exception as e:
            print(f"Best practices analysis failed: {e}")
            return {'research_method': 'fallback', 'error': str(e)}, all_raw_results
    
    async def _search_recent_developments(self, task: ResearchTask, task_key: str) -> Tuple[Dict[str, Any], List[Dict]]:
        """Search for recent news and developments - returns (analysis, raw_results)"""
        
        queries = [
            f"{task.topic} news developments 2024 2025",
            f"latest {task.topic} innovations updates"
        ]
        
        all_results = []
        all_raw_results = []
        
        for query in queries:
            results, raw_results = await self._web_search(query, num_results=4)
            all_results.extend(results)
            all_raw_results.extend(raw_results)
            
            # Add sources to tracker
            self.source_tracker.add_sources(task_key, results, search_query=query, relevance_score=1.0)
        
        if not all_results:
            return {'recent_news': 'No recent developments found', 'research_method': 'web_search'}, []
        
        # Extract recent developments
        recent_items = []
        for result in all_results[:6]:
            if result.get('date') or 'recent' in result.get('title', '').lower():
                recent_items.append({
                    'title': result.get('title', ''),
                    'summary': result.get('snippet', ''),
                    'date': result.get('date', 'Recent')
                })
        
        result = {
            'recent_developments': recent_items,
            'source_count': len(all_results),
            'research_method': 'web_search',
            'embedding_provider': 'OpenAI'
        }
        
        return result, all_raw_results
    
    def _format_search_results_for_analysis(self, results: List[Dict]) -> str:
        """Format search results for Claude analysis"""
        formatted = []
        
        for i, result in enumerate(results, 1):
            title = result.get('title', 'No title')
            snippet = result.get('snippet', 'No description')
            
            formatted.append(f"{i}. {title}\n   {snippet}\n")
        
        return "\n".join(formatted)
    
    def _parse_analysis_response(self, response_text: str) -> Dict[str, str]:
        """Parse Claude's analysis into structured data"""
        sections = {}
        current_section = None
        current_content = []
        
        lines = response_text.split('\n')
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            # Check if line is a section header
            if (re.match(r'^\d+\.', line) or line.endswith(':') or 
                any(keyword in line.lower() for keyword in ['conditions', 'challenges', 'opportunities', 
                                                           'statistics', 'demographics', 'preferences',
                                                           'formats', 'strategies', 'methodologies'])):
                
                # Save previous section
                if current_section and current_content:
                    sections[current_section] = ' '.join(current_content)
                
                # Start new section
                section_name = re.sub(r'^\d+\.\s*', '', line.replace(':', '')).lower()
                section_name = re.sub(r'[^\w\s]', '', section_name).replace(' ', '_')
                current_section = section_name
                current_content = []
            else:
                # Clean bullet points
                if line.startswith('-') or line.startswith('•'):
                    current_content.append(line[1:].strip())
                else:
                    current_content.append(line)
        
        # Save last section
        if current_section and current_content:
            sections[current_section] = ' '.join(current_content)
        
        return sections
    
    async def _update_rag_with_research(self, context: Dict[str, Any], task: ResearchTask):
        """Update RAG databases with web search findings (now using OpenAI embeddings)"""
        try:
            # Add industry knowledge from real search data
            if 'industry_analysis' in context:
                industry = context['industry_analysis']
                if isinstance(industry, dict):
                    industry_data = {
                        f"{task.topic}_current_trends": industry.get('market_conditions', ''),
                        f"{task.topic}_key_challenges": industry.get('key_challenges', ''),
                        f"{task.topic}_opportunities": industry.get('opportunities', ''),
                        f"{task.topic}_key_stats": industry.get('key_statistics', '')
                    }
                    self.rag_manager.add_industry_knowledge(industry_data)
            
            # Add audience insights
            if 'audience_insights' in context:
                audience = context['audience_insights']
                if isinstance(audience, dict):
                    audience_data = {
                        'target_audience_profile': f"Research shows {task.audience}: {audience.get('demographics', '')}",
                        'communication_style': f"Effective approach for {task.audience}: {audience.get('communication_preferences', '')}",
                        'key_pain_points': f"Main challenges: {audience.get('pain_points', '')}"
                    }
                    self.rag_manager.add_agent_personality('writer', audience_data)
            
            # Add content trends as brand guidelines
            if 'content_trends' in context:
                trends = context['content_trends']
                if isinstance(trends, dict):
                    trends_data = {
                        'current_effective_formats': trends.get('trending_formats', ''),
                        'proven_strategies': trends.get('effective_strategies', ''),
                        'engagement_approaches': trends.get('engagement_tactics', '')
                    }
                    self.rag_manager.add_brand_guidelines(trends_data)
            
            print(f"Updated RAG with real search data for {task.topic} (OpenAI embeddings)")
            
        except Exception as e:
            print(f"Failed to update RAG with search results: {e}")
    
    def _generate_cache_key(self, task: ResearchTask) -> str:
        """Generate cache key for research task"""
        key_data = f"{task.topic}_{task.task_type}_{task.audience}_{task.specific_focus or ''}"
        return hashlib.md5(key_data.encode()).hexdigest()
    
    def _is_cache_valid(self, cache_key: str) -> bool:
        """Check if cached research is still valid"""
        if cache_key not in self.research_cache:
            return False
        
        cache_entry = self.research_cache[cache_key]
        age = datetime.now() - cache_entry['timestamp']
        
        return age < self.cache_duration
    
    def _cleanup_cache(self):
        """Clean up expired or excess cache entries"""
        current_time = datetime.now()
        
        # Remove expired entries
        expired_keys = [
            key for key, entry in self.research_cache.items()
            if current_time - entry['timestamp'] > self.cache_duration
        ]
        
        for key in expired_keys:
            del self.research_cache[key]
        
        # If still over limit, remove oldest entries
        if len(self.research_cache) > self.max_cache_size:
            # Sort by timestamp and remove oldest
            sorted_entries = sorted(
                self.research_cache.items(),
                key=lambda x: x[1]['timestamp']
            )
            
            entries_to_remove = len(self.research_cache) - self.max_cache_size
            for i in range(entries_to_remove):
                key_to_remove = sorted_entries[i][0]
                del self.research_cache[key_to_remove]
        
        # Clean up source tracker as well
        self.source_tracker.clear_old_sources(max_age_hours=24)
        
        if expired_keys:
            print(f"Cleaned up {len(expired_keys)} expired cache entries")
    
    # Fallback methods for when web search is unavailable
    def _fallback_research_context(self, task: ResearchTask) -> Dict[str, Any]:
        """Fallback when web search is not available"""
        return {
            'industry_analysis': self._fallback_industry_context(task),
            'audience_insights': self._fallback_audience_context(task),
            'content_trends': self._fallback_content_trends(task),
            'research_metadata': {
                'research_method': 'fallback_mode',
                'note': 'Add SERPER_API_KEY for real web search',
                'embedding_provider': 'OpenAI'
            }
        }
    
    def _fallback_industry_context(self, task: ResearchTask) -> Dict[str, Any]:
        return {
            'market_conditions': f"{task.topic} is an evolving field with growing opportunities",
            'key_challenges': f"{task.audience} face adoption and implementation challenges",
            'opportunities': f"Increasing demand for {task.topic} expertise and solutions",
            'research_method': 'fallback',
            'embedding_provider': 'OpenAI'
        }
    
    def _fallback_audience_context(self, task: ResearchTask) -> Dict[str, Any]:
        return {
            'demographics': f"{task.audience} seeking practical, actionable insights",
            'content_preferences': "Professional content with clear value and implementation guidance",
            'communication_preferences': "Direct, credible, results-oriented communication",
            'research_method': 'fallback',
            'embedding_provider': 'OpenAI'
        }
    
    def _fallback_content_trends(self, task: ResearchTask) -> Dict[str, Any]:
        return {
            'trending_formats': "Educational articles, how-to guides, case studies, thought leadership",
            'effective_strategies': "Value-first content, practical implementation guides, expert insights",
            'timing_insights': "Tuesday-Thursday optimal, 9-11 AM posting times",
            'research_method': 'fallback',
            'embedding_provider': 'OpenAI'
        }

class IntelligentRAGManager:
    """Main intelligent RAG system using real web search with OpenAI embeddings"""
    
    def __init__(self, claude_engine):
        # Initialize base RAG system (now with OpenAI embeddings)
        self.base_rag = DynamicRAGManager()
        
        # Initialize web researcher with enhanced source tracking
        self.researcher = WebResearcher(claude_engine, self.base_rag)
        
        # Initialize with baseline context
        self._initialize_baseline_context()
    
    def _initialize_baseline_context(self):
        """Initialize with baseline expert context"""
        # Core expert personalities
        expert_personalities = {
            'strategist': {
                'expertise': 'Content strategy with data-driven market analysis',
                'approach': 'Research-backed planning, measurable frameworks, current trends',
                'style': 'Strategic thinking grounded in market reality'
            },
            'writer': {
                'expertise': 'Professional content writing informed by audience research',
                'approach': 'Audience-focused communication with current best practices',
                'style': 'Clear, engaging, evidence-based writing'
            },
            'optimizer': {
                'expertise': 'Content flow optimization based on readability research',
                'approach': 'Data-driven flow improvements, logical progression',
                'style': 'Seamless transitions optimized for reader engagement'
            },
            'researcher': {
                'expertise': 'Web research and source verification specialist',
                'approach': 'Comprehensive source gathering with credibility assessment',
                'style': 'Thorough, accurate, citation-focused research'
            }
        }
        
        for role, data in expert_personalities.items():
            self.base_rag.add_agent_personality(role, data)
        
        # Universal brand guidelines
        brand_guidelines = {
            'research_backed': 'All content should reflect current market research and trends',
            'audience_focused': 'Write specifically for researched audience preferences and needs',
            'data_driven': 'Support claims with current data and industry insights',
            'practical_value': 'Provide actionable insights based on current best practices',
            'source_transparency': 'Track and provide verifiable sources for all research claims',
            'citation_ready': 'Maintain source links and references for verification',
            'embedding_system': 'Uses OpenAI embeddings for improved semantic understanding'
        }
        
        self.base_rag.add_brand_guidelines(brand_guidelines)
    
    async def get_intelligent_context(self, task_description: str, task_type: str, 
                                    topic: str, audience: str, agent_role: str,
                                    specific_focus: str = None) -> str:
        """Get web-search researched context for a task with source tracking (OpenAI embeddings)"""
        
        # Create research task
        research_task = ResearchTask(
            topic=topic,
            task_type=task_type,
            audience=audience,
            specific_focus=specific_focus
        )
        
        # Build dynamic context through web research (includes source tracking with OpenAI embeddings)
        research_context = await self.researcher.build_dynamic_context(research_task)
        
        # Get relevant context from RAG (now enhanced with web search results and OpenAI embeddings)
        rag_context = self.base_rag.get_relevant_context(
            task_description=task_description,
            agent_role=agent_role,
            max_tokens=200
        )
        
        # Combine web research with RAG context
        combined_context = self._combine_contexts(rag_context, research_context, agent_role, task_type)
        
        return combined_context
    
    def _combine_contexts(self, rag_context: str, research_context: Dict, 
                         agent_role: str, task_type: str) -> str:
        """Combine RAG context with web search findings"""
        context_parts = []
        
        # Add RAG context (expert guidance)
        if rag_context:
            context_parts.append(f"Expert approach: {rag_context}")
        
        # Add relevant web search findings based on role and task
        if agent_role == 'strategist' and 'industry_analysis' in research_context:
            industry = research_context['industry_analysis']
            if isinstance(industry, dict):
                if 'market_conditions' in industry and industry['market_conditions']:
                    context_parts.append(f"Current market: {industry['market_conditions'][:200]}")
                if 'opportunities' in industry and industry['opportunities']:
                    context_parts.append(f"Key opportunities: {industry['opportunities'][:150]}")
        
        elif agent_role == 'writer' and 'audience_insights' in research_context:
            audience = research_context['audience_insights']
            if isinstance(audience, dict):
                if 'communication_preferences' in audience and audience['communication_preferences']:
                    context_parts.append(f"Audience prefers: {audience['communication_preferences'][:150]}")
                if 'pain_points' in audience and audience['pain_points']:
                    context_parts.append(f"Key challenges to address: {audience['pain_points'][:150]}")
        
        elif agent_role == 'researcher':
            # Provide research methodology context
            metadata = research_context.get('research_metadata', {})
            if metadata.get('total_sources', 0) > 0:
                context_parts.append(f"Research data available: {metadata['total_sources']} sources collected (OpenAI embeddings)")
        
        # Add content trends for any role
        if 'content_trends' in research_context:
            trends = research_context['content_trends']
            if isinstance(trends, dict) and 'effective_strategies' in trends:
                if trends['effective_strategies']:
                    context_parts.append(f"Current effective approaches: {trends['effective_strategies'][:150]}")
        
        return " | ".join(context_parts) if context_parts else rag_context
    
    def get_context_stats(self) -> Dict[str, Any]:
        """Get statistics about the research system including source tracking and OpenAI usage"""
        base_stats = self.base_rag.get_context_stats()
        
        # Add web search cache stats
        search_stats = {
            'cached_search_topics': len(self.researcher.research_cache),
            'web_search_available': bool(self.researcher.serper_api_key),
            'cache_duration_hours': self.researcher.cache_duration.total_seconds() / 3600,
            'total_sources_tracked': self.researcher.source_tracker.get_total_source_count(),
            'source_tracking_enabled': True,
            'embedding_provider': 'OpenAI',
            'last_search': max([entry['timestamp'] for entry in self.researcher.research_cache.values()]).isoformat() if self.researcher.research_cache else 'No searches yet'
        }
        
        base_stats['web_search_research'] = search_stats
        return base_stats
    
    def get_recent_sources(self, limit: int = 15) -> List[Dict[str, str]]:
        """Get recent sources for verification - wrapper for source tracker"""
        source_items = self.researcher.source_tracker.get_recent_sources(limit=limit)
        
        # Convert SourceItem objects to dict format expected by claude_engine
        return [
            {
                'title': source.title,
                'link': source.link,
                'snippet': source.snippet,
                'date': source.date,
                'domain': source.domain,
                'search_query': source.search_query,
                'relevance_score': source.relevance_score,
                'timestamp': source.timestamp.isoformat()
            }
            for source in source_items
        ]