# claude_engine.py - Enhanced Claude Content Engine with Source Verification and Retry Logic
import os
import json
import asyncio
import random
from datetime import datetime
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass
import aiohttp
import time
import re

from dotenv import load_dotenv
load_dotenv()

# Import RAG system
try:
    from dynamic_rag import DynamicRAGManager
    RAG_AVAILABLE = True
except ImportError:
    print("Dynamic RAG manager not available")
    RAG_AVAILABLE = False

@dataclass
class ClaudeResponse:
    """Claude API response structure"""
    content: str
    usage: Dict[str, int]
    model: str
    timestamp: str

@dataclass
class EnhancedArticleOutline:
    """Enhanced article outline structure with type-specific elements"""
    title: str
    subtitle: str
    article_type: str
    introduction: str
    sections: List[Dict[str, Any]]
    conclusion_framework: str
    target_word_count: int
    content_generation_mode: str
    placeholder_strategy: str

class ClaudeContentEngine:
    """Enhanced content engine using Claude API with article type support + SOURCE VERIFICATION SYSTEM + RETRY LOGIC"""
    
    def __init__(self):
        self.api_key = os.getenv("ANTHROPIC_API_KEY")
        if not self.api_key:
            raise ValueError("ANTHROPIC_API_KEY required in .env file")
        
        self.model = "claude-sonnet-4-20250514"
        self.api_base = "https://api.anthropic.com/v1/messages"
        
        # Enhanced retry configuration
        self.max_retries = 3
        self.base_delay = 2  # Base delay in seconds
        self.max_delay = 60  # Maximum delay in seconds
        self.backoff_multiplier = 2
        self.jitter = True  # Add randomness to prevent thundering herd
        
        # Rate limiting tracking
        self.request_timestamps = []
        self.requests_per_minute_limit = 50  # Adjust based on your tier
        
        # Initialize Intelligent RAG
        if RAG_AVAILABLE:
            try:
                from intelligent_rag import IntelligentRAGManager
                self.rag_manager = IntelligentRAGManager(self)
                print("Intelligent RAG manager initialized - will research topics and track sources")
            except Exception as e:
                print(f"Intelligent RAG initialization failed: {e}")
                self.rag_manager = None
        else:
            self.rag_manager = None
        
        # UPDATED: Enhanced article type configurations with source verification system
        self.article_type_configs = {
            'comprehensive_guide': {
                'tone': 'Clear and instructional, focused on practical implementation',
                'structure': 'Sequential learning with concrete examples and actionable steps',
                'writing_style': 'Direct and practical - avoid hype, focus on verified guidance',
                'content_focus': 'Step-by-step implementation with documented applications',
                'placeholder_focus': 'Specific examples from your experience, concrete case studies',
                'word_reduction': 0.7,
                'avoid_buzzwords': 'Revolutionary, transformational, game-changing, strategic imperative, paradigm shift, cutting-edge, unprecedented'
            },
            'opinion_piece': {
                'tone': 'Conversational and personal, backed by specific observations',
                'structure': 'Clear position supported by concrete evidence and examples',
                'writing_style': 'Personal perspective with verified supporting details - avoid consultant-speak',
                'content_focus': 'Specific viewpoint with documented supporting evidence',
                'placeholder_focus': 'Your personal experiences, specific industry observations',
                'word_reduction': 0.6,
                'avoid_buzzwords': 'Generic industry transformation claims, vague future predictions, strategic imperatives'
            },
            'case_study_analysis': {
                'tone': 'Analytical and fact-based, focused on specific situations',
                'structure': 'Concrete situation, analysis, measurable results',
                'writing_style': 'Data-driven analysis with verified metrics - avoid transformation rhetoric',
                'content_focus': 'Detailed examination of specific real situations with documented outcomes',
                'placeholder_focus': 'Specific data points, detailed analysis, measured outcomes from your experience',
                'word_reduction': 0.65,
                'avoid_buzzwords': 'Broad industry generalizations, paradigm shifts, revolutionary changes'
            },
            'trend_analysis': {
                'tone': 'Research-based and specific, focused on observable patterns',
                'structure': 'Specific current state, concrete trends, measurable implications',
                'writing_style': 'Evidence-based analysis with verified data - avoid hype language',
                'content_focus': 'Observable patterns with specific supporting evidence and data',
                'placeholder_focus': 'Industry-specific data, personal observations with metrics',
                'word_reduction': 0.7,
                'avoid_buzzwords': 'Vague future predictions, transformation rhetoric, disruption language'
            },
            'how_to_guide': {
                'tone': 'Practical and step-by-step, focused on implementation',
                'structure': 'Sequential steps with clear outcomes and checkpoints',
                'writing_style': 'Action-oriented with specific tools - stay tactical, avoid strategic language',
                'content_focus': 'Concrete implementation steps with practical guidance',
                'placeholder_focus': 'Specific tools, troubleshooting tips, personal shortcuts',
                'word_reduction': 0.75,
                'avoid_buzzwords': 'Strategic vision language, transformation goals - stay purely tactical'
            },
            'thought_leadership': {
                'tone': 'Experienced and insightful, but grounded in specifics',
                'structure': 'Specific insights backed by concrete examples and evidence',
                'writing_style': 'Industry expertise through verified knowledge - avoid generic transformation talk',
                'content_focus': 'Deep industry insights with concrete supporting details',
                'placeholder_focus': 'Personal industry insights, specific predictions with reasoning',
                'word_reduction': 0.6,
                'avoid_buzzwords': 'Generic transformation rhetoric, paradigm shifts - focus on specific industry insights'
            },
            'industry_insights': {
                'tone': 'Knowledgeable insider perspective with specific details',
                'structure': 'Context with specific insights and concrete implications',
                'writing_style': 'Industry expertise with specific examples - avoid consultant language',
                'content_focus': 'Detailed industry knowledge with practical applications',
                'placeholder_focus': 'Insider perspectives, personal network insights, exclusive data',
                'word_reduction': 0.7,
                'avoid_buzzwords': 'Broad industry generalizations, strategic imperatives - get specific'
            },
            'comparison_review': {
                'tone': 'Objective and detailed, focused on specific differences',
                'structure': 'Point-by-point comparison with concrete criteria',
                'writing_style': 'Systematic evaluation with specific criteria - avoid marketing language',
                'content_focus': 'Detailed comparison with measurable differences',
                'placeholder_focus': 'Personal testing results, specific comparisons, detailed recommendations',
                'word_reduction': 0.7,
                'avoid_buzzwords': 'Vague quality assessments, revolutionary improvements - be specific and measurable'
            }
        }
        
        # Custom word count system
        self.word_count_options = {
            'short': {'min': 800, 'max': 1200, 'default': 1000},
            'medium': {'min': 1200, 'max': 1800, 'default': 1500}, 
            'long': {'min': 1800, 'max': 2500, 'default': 2200},
            'extended': {'min': 2500, 'max': 3500, 'default': 3000}
        }
        
        # Usage tracking
        self.api_calls_today = 0
        self.tokens_used_today = 0
        self.last_reset = datetime.now().date()
        
        # Initialize context
        self._initialize_context()
    
    def _calculate_retry_delay(self, attempt: int, error_type: str) -> float:
        """Calculate retry delay with exponential backoff and jitter"""
        
        # Different base delays for different error types
        if error_type == "overloaded":
            base = self.base_delay * 3  # Longer delay for overloaded
        elif error_type == "rate_limited":
            base = self.base_delay * 2  # Medium delay for rate limits
        else:
            base = self.base_delay  # Standard delay for other errors
        
        # Exponential backoff
        delay = min(base * (self.backoff_multiplier ** attempt), self.max_delay)
        
        # Add jitter to prevent thundering herd
        if self.jitter:
            jitter_range = delay * 0.1  # 10% jitter
            delay += random.uniform(-jitter_range, jitter_range)
        
        return max(delay, 1.0)  # Minimum 1 second delay
    
    def _check_rate_limit(self):
        """Simple rate limiting check"""
        now = time.time()
        
        # Remove timestamps older than 1 minute
        self.request_timestamps = [
            ts for ts in self.request_timestamps 
            if now - ts < 60
        ]
        
        # Check if we're approaching the limit
        if len(self.request_timestamps) >= self.requests_per_minute_limit * 0.9:  # 90% of limit
            sleep_time = 60 - (now - self.request_timestamps[0])
            if sleep_time > 0:
                print(f"Rate limit protection: sleeping for {sleep_time:.1f} seconds")
                time.sleep(sleep_time)
        
        # Record this request
        self.request_timestamps.append(now)
    
    def _initialize_context(self):
        """Initialize RAG with enhanced article writing context"""
        if not self.rag_manager:
            return
        
        # Enhanced expert personalities for article writing
        personalities = {
            'writer': {
                'role': 'Professional content writer with type specialization',
                'approach': 'Type-specific writing optimized for reader engagement with source verification',
                'expertise': 'Multiple article formats, framework generation, placeholder strategy, source validation',
                'style': 'Adaptable tone based on article type, clear value delivery, verified claims'
            },
            'researcher': {
                'role': 'Research specialist and source validator',
                'approach': 'Comprehensive source gathering with verification focus',
                'expertise': 'Web research, source credibility, citation formatting, fact-checking',
                'style': 'Thorough, accurate, citation-focused research with verification protocols'
            }
        }
        
        for role, data in personalities.items():
            self.rag_manager.base_rag.add_agent_personality(role, data)
        
        # Enhanced brand guidelines focused on verification
        brand_guidelines = {
            'verification_first': 'All claims must be based on verifiable sources or established knowledge',
            'source_transparency': 'Track and provide verifiable sources for all research claims',
            'framework_structure': 'Generate 60-75% content with strategic placeholders for user insights',
            'audience_focused': 'Write specifically for researched audience preferences and needs',
            'practical_value': 'Provide actionable insights based on documented best practices',
            'citation_ready': 'Maintain source links and references for verification'
        }
        
        self.rag_manager.base_rag.add_brand_guidelines(brand_guidelines)
        
        # Enhanced industry knowledge with verification focus
        industry_knowledge = {
            'article_type_best_practices': 'Each article type has optimal structure and verified tone patterns',
            'framework_generation': 'Leave 25-40% space for user insights depending on article type',
            'source_credibility': 'Priority: original sources, recent data, authoritative voices',
            'placeholder_strategy': 'Strategic gaps for personal examples, expert opinions, unique insights',
            'verification_protocols': 'All specific claims require source backing or qualification language'
        }
        
        self.rag_manager.base_rag.add_industry_knowledge(industry_knowledge)
    
    async def _call_claude_api(self, prompt: str, max_tokens: int = 2000, system_prompt: str = "") -> ClaudeResponse:
        """Call Claude API without retry logic (base method)"""
        headers = {
            "Content-Type": "application/json",
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01"
        }
        
        payload = {
            "model": self.model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}]
        }
        
        if system_prompt:
            payload["system"] = system_prompt
        
        async with aiohttp.ClientSession() as session:
            async with session.post(self.api_base, headers=headers, json=payload) as response:
                if response.status != 200:
                    error_text = await response.text()
                    raise Exception(f"Claude API error {response.status}: {error_text}")
                
                data = await response.json()
                
                self.api_calls_today += 1
                if 'usage' in data:
                    self.tokens_used_today += data['usage'].get('input_tokens', 0) + data['usage'].get('output_tokens', 0)
                
                return ClaudeResponse(
                    content=data['content'][0]['text'],
                    usage=data.get('usage', {}),
                    model=data.get('model', self.model),
                    timestamp=datetime.now().isoformat()
                )
    
    async def _call_claude_api_with_retry(self, prompt: str, max_tokens: int = 2000, system_prompt: str = "") -> ClaudeResponse:
        """Call Claude API with exponential backoff retry logic"""
        
        for attempt in range(self.max_retries + 1):
            try:
                # Check rate limiting before making request
                self._check_rate_limit()
                
                # Make the API call
                return await self._call_claude_api(prompt, max_tokens, system_prompt)
                
            except Exception as e:
                error_message = str(e)
                
                # Handle specific error types
                if "overloaded" in error_message.lower() or "529" in error_message:
                    error_type = "overloaded"
                elif "rate_limit" in error_message.lower() or "429" in error_message:
                    error_type = "rate_limited"
                elif "400" in error_message:
                    # Bad request - don't retry
                    print(f"Bad request error (400): {error_message}")
                    raise e
                elif "401" in error_message or "403" in error_message:
                    # Authentication error - don't retry
                    print(f"Authentication error: {error_message}")
                    raise e
                else:
                    error_type = "unknown"
                
                # Don't retry on last attempt
                if attempt == self.max_retries:
                    print(f"Final retry failed: {error_message}")
                    raise e
                
                # Calculate delay with exponential backoff
                delay = self._calculate_retry_delay(attempt, error_type)
                
                print(f"Attempt {attempt + 1}/{self.max_retries + 1} failed ({error_type}): {error_message}")
                print(f"Retrying in {delay:.1f} seconds...")
                
                await asyncio.sleep(delay)
        
        # This shouldn't be reached, but just in case
        raise Exception("Max retries exceeded")
    
    async def _get_intelligent_context(self, task: str, role: str, topic: str, audience: str, 
                                     task_type: str, specific_focus: str = None) -> str:
        """Get intelligently researched context for task"""
        if not self.rag_manager:
            return ""
        
        return await self.rag_manager.get_intelligent_context(
            task_description=task,
            task_type=task_type,
            topic=topic,
            audience=audience,
            agent_role=role,
            specific_focus=specific_focus
        )
    
    def _get_basic_context(self, task: str, role: str, max_tokens: int = 100) -> str:
        """Get basic context from RAG if available"""
        if not self.rag_manager or not hasattr(self.rag_manager, 'base_rag'):
            return ""
        
        return self.rag_manager.base_rag.get_relevant_context(
            task_description=task,
            agent_role=role,
            max_tokens=max_tokens
        )
    
    async def generate_enhanced_article_outline(self, topic: str, article_type: str, audience: str, 
                                              length: str, angle: str, content_generation: str,
                                              custom_word_count: Optional[int] = None) -> EnhancedArticleOutline:
        """Generate enhanced article outline with source verification system and custom word count"""
        
        # Get article type configuration
        type_config = self.article_type_configs.get(article_type, self.article_type_configs['comprehensive_guide'])
        
        # Get intelligent context through AI research
        context = await self._get_intelligent_context(
            task=f"Create {article_type.replace('_', ' ')} outline for {topic} with angle {angle}",
            role="writer",
            topic=topic,
            audience=audience,
            task_type="article",
            specific_focus=angle
        )
        
        # Handle custom word count or use defaults
        if custom_word_count:
            target_words = custom_word_count
            framework_words = int(target_words * type_config['word_reduction'])
        else:
            word_counts = {'short': 1000, 'medium': 1500, 'long': 2200}
            target_words = word_counts.get(length, 1500)
            framework_words = int(target_words * type_config['word_reduction'])
        
        # UPDATED: Enhanced system prompt with source verification system
        system_prompt = f"""You are a professional content writer specializing in {article_type.replace('_', ' ')} articles. 

{context}

CRITICAL SOURCE-VERIFICATION AND ANTI-BUZZWORD RULES:
1. NEVER use these words: {type_config['avoid_buzzwords']}
2. DO NOT repeat the same core message across sections - each section must be DISTINCT
3. BE SPECIFIC - but ONLY make claims you can verify from provided sources
4. NEVER fabricate statistics, percentages, or specific metrics without source verification
5. Use qualifying language like "research indicates," "studies suggest," "according to [source]" 
6. Write like a practitioner, not a management consultant
7. Focus on substance over style, verified information over unsupported superlatives
8. When unsure about specific claims, focus on general principles and documented best practices

CONTENT VERIFICATION REQUIREMENTS:
- Only reference specific metrics, percentages, or performance claims if directly supported by sources
- Use general principle-based language when specific data isn't available
- Focus on documented benefits rather than invented statistics
- Prioritize industry-accepted practices over unverified optimization claims

Article Type Specifications:
- Tone: {type_config['tone']}
- Structure: {type_config['structure']}
- Writing Style: {type_config.get('writing_style', type_config['tone'])}
- Content Focus: {type_config.get('content_focus', 'Comprehensive coverage')}
- Content Generation: Framework with strategic placeholders for user insights

Create detailed outlines that ensure the right structure while avoiding buzzwords, repetition, and unverified claims."""
        
        prompt = f"""Create a detailed outline for a {article_type.replace('_', ' ')} article about "{topic}" for {audience}.

Article Requirements:
- Target length: {custom_word_count or length} ({target_words} words total)
- Framework generation: ~{framework_words} words AI-generated content
- Key angle: {angle}
- Content generation mode: {content_generation.replace('_', ' ')}

SOURCE VERIFICATION REQUIREMENTS:
- NO use of: {type_config['avoid_buzzwords']}
- Each section must have DIFFERENT focus (no repetition)
- ONLY make claims you can verify from provided sources or established industry knowledge
- NEVER fabricate specific metrics, percentages, timeframes, or performance statistics
- Use qualifying language: "studies indicate," "research suggests," "industry practices show"
- When specific data unavailable, focus on documented principles and methodologies
- Write for practitioners, not executives

Article Type: {article_type.replace('_', ' ')}
- Tone: {type_config['tone']}
- Structure: {type_config['structure']}
- Writing Style: {type_config.get('writing_style', type_config['tone'])}
- Placeholder Strategy: {type_config['placeholder_focus']}

Create an outline with:
1. Professional title (NO hype words, based on verifiable approach)
2. Practical introduction that fits the article type
3. 3-4 main sections with DISTINCT focuses:
   - Section title
   - 2-3 specific points for AI to cover (based on verifiable information)
   - Placeholder descriptions for user insights
   - Target word count for AI-generated portion
4. Conclusion framework with placeholder for user's final thoughts

Output as JSON:
{{
  "title": "professional title for {article_type.replace('_', ' ')} (NO buzzwords, verification-based)",
  "subtitle": "clear explanatory subtitle based on documented approach", 
  "introduction": "practical hook description for this article type",
  "sections": [
    {{
      "title": "specific section title",
      "focus": "distinct section focus (different from other sections)",
      "ai_points": ["specific verifiable AI point 1", "documented AI point 2"],
      "placeholder_description": "User should add: {type_config['placeholder_focus']}",
      "ai_target_words": [calculate evenly]
    }}
  ],
  "conclusion_framework": "AI conclusion approach + placeholder for user's final thoughts",
  "target_word_count": {framework_words},
  "placeholder_strategy": "{type_config['placeholder_focus']}"
}}

Focus on {angle} throughout. Be specific and practical, avoid all buzzwords and unverified claims."""
        
        try:
            response = await self._call_claude_api_with_retry(prompt, max_tokens=1200, system_prompt=system_prompt)
            outline_data = json.loads(response.content)
            return EnhancedArticleOutline(
                title=outline_data.get('title', f'{article_type.replace("_", " ").title()}: {topic}'),
                subtitle=outline_data.get('subtitle', ''),
                article_type=article_type,
                introduction=outline_data.get('introduction', ''),
                sections=outline_data.get('sections', []),
                conclusion_framework=outline_data.get('conclusion_framework', ''),
                target_word_count=outline_data.get('target_word_count', framework_words),
                content_generation_mode=content_generation,
                placeholder_strategy=outline_data.get('placeholder_strategy', type_config['placeholder_focus'])
            )
        except Exception as e:
            print(f"Outline generation failed after retries: {e}")
            return self._create_fallback_enhanced_outline(topic, article_type, audience, angle, framework_words, type_config)
    
    async def write_framework_section(self, section_title: str, ai_points: List[str], 
                                    article_type: str, context: str, previous_content: str = "", 
                                    target_words: int = 200, topic: str = "", audience: str = "") -> str:
        """Write framework section with source verification system and anti-repetition measures"""
        
        # Get article type configuration
        type_config = self.article_type_configs.get(article_type, self.article_type_configs['comprehensive_guide'])
        
        # Get intelligent context if topic and audience provided
        rag_context = ""
        if topic and audience:
            rag_context = await self._get_intelligent_context(
                task=f"Write {article_type.replace('_', ' ')} section about {section_title}",
                role="writer",
                topic=topic,
                audience=audience,
                task_type="article"
            )
        
        # UPDATED: Enhanced system prompt with strong source verification and anti-repetition system
        system_prompt = f"""You are a professional content writer specializing in {article_type.replace('_', ' ')} articles.

{rag_context}

CRITICAL SOURCE-VERIFICATION, ANTI-BUZZWORD AND ANTI-REPETITION RULES:
1. NEVER use: {type_config['avoid_buzzwords']}
2. This section MUST be different from previous content - DO NOT repeat themes
3. BE SPECIFIC - but ONLY make claims you can verify from provided sources or general industry knowledge
4. NEVER fabricate statistics, percentages, timeframes, or performance metrics without verification
5. Use qualifying language: "industry practices suggest," "common approaches include," "established methods show"
6. Write like a practitioner working in the field, not a consultant
7. Focus on documented practices and verified principles rather than invented optimizations
8. When specific data isn't available, focus on conceptual frameworks and established methodologies

CONTENT VERIFICATION REQUIREMENTS:
- Avoid specific percentage improvements, exact timeframes, or precise metrics unless verified
- Use principle-based language: "can improve," "typically reduces," "often results in"
- Focus on documented industry practices rather than fabricated case studies
- Prioritize established methodologies over unverified optimization claims

ARTICLE TYPE: {article_type.replace('_', ' ').title()}
- Tone: {type_config['tone']}
- Writing Style: {type_config.get('writing_style', type_config['tone'])}
- Content Focus: {type_config.get('content_focus', 'Comprehensive coverage')}

Write content that embodies these specific characteristics and avoids all buzzword language and unverified claims."""
        
        context_note = f"\nPrevious content covered: {previous_content[-150:]}" if previous_content else ""
        
        prompt = f"""Write a {target_words}-word framework section for "{section_title}" in a {article_type.replace('_', ' ')}.

AI should cover these points:
{chr(10).join(f'• {point}' for point in ai_points)}

Article context: {context}{context_note}

CRITICAL REQUIREMENTS:
- NO use of these words: {type_config['avoid_buzzwords']}
- This section must be DIFFERENT from previous content - no repetition of themes
- ONLY make claims you can verify from provided sources or established industry knowledge
- NEVER fabricate specific metrics, percentages, timeframes, or performance statistics
- Use qualifying language: "studies indicate," "research suggests," "industry practices show"
- When specific data unavailable, focus on documented principles and methodologies
- Write like a practitioner, not a consultant

VERIFICATION REQUIREMENTS:
- Avoid invented statistics or precise performance claims
- Use principle-based language instead of fabricated metrics
- Focus on established practices rather than unverified optimizations
- Qualify statements appropriately when specific verification isn't available

ARTICLE TYPE REQUIREMENTS:
- Tone: {type_config['tone']}
- Writing Style: {type_config.get('writing_style', type_config['tone'])}
- Content Focus: {type_config.get('content_focus', 'Comprehensive coverage')}

Write framework content that:
- Covers the specified points thoroughly (~70% of section content)
- Uses the appropriate tone for {article_type.replace('_', ' ')} 
- Flows naturally from previous content but covers DIFFERENT aspects
- Provides strong foundation without being complete
- Leaves strategic gaps for user expertise and insights
- Is based on verified information and documented practices, not fabricated claims

Target: {target_words} words for framework content. Be specific and valuable but leave strategic gaps and avoid unverified claims."""
        
        try:
            response = await self._call_claude_api_with_retry(prompt, max_tokens=800, system_prompt=system_prompt)
            return response.content.strip()
        except Exception as e:
            print(f"Section writing failed after retries: {e}")
            # Return a basic fallback section
            return f"## {section_title}\n\nThis section covers: {', '.join(ai_points)}\n\n[PLACEHOLDER: Add your insights about {section_title}]"
    
    async def write_enhanced_article(self, topic: str, article_type: str, audience: str, length: str, 
                                   angle: str, content_generation: str, include_seo: bool = True,
                                   custom_word_count: Optional[int] = None) -> Dict[str, Any]:
        """Write enhanced article framework with source verification system, custom word count, and source tracking"""
        
        # Generate enhanced outline with custom word count support
        print(f"Creating {article_type.replace('_', ' ')} outline for {topic}...")
        outline = await self.generate_enhanced_article_outline(topic, article_type, audience, length, angle, content_generation, custom_word_count)
        
        # Conduct research and collect sources
        sources = await self._conduct_research_and_collect_sources(topic, audience, angle, article_type)
        print(f"Collected {len(sources)} research sources for verification")
        
        # Initialize article structure
        article = {
            'title': outline.title,
            'subtitle': outline.subtitle,
            'article_type': article_type,
            'content_generation_mode': content_generation,
            'introduction': '',
            'sections': [],
            'conclusion': '',
            'word_count': 0,
            'sources': sources,  # Include collected sources
            'metadata': {
                'topic': topic,
                'audience': audience,
                'angle': angle,
                'approach': f'Source verification framework generation for {article_type.replace("_", " ")} with placeholders',
                'placeholder_strategy': outline.placeholder_strategy,
                'custom_word_count': custom_word_count,
                'verification_system': 'active'
            }
        }
        
        # Write introduction framework
        type_config = self.article_type_configs.get(article_type, self.article_type_configs['comprehensive_guide'])
        intro_context = self._get_basic_context(f"Write {article_type.replace('_', ' ')} introduction for {topic}", "writer", 100)
        
        # UPDATED: Enhanced introduction generation with source verification focus
        intro_system_prompt = f"""You are a professional {article_type.replace('_', ' ')} writer.

CRITICAL SOURCE-VERIFICATION AND ANTI-BUZZWORD RULES:
1. NEVER use: {type_config['avoid_buzzwords']}
2. Write like a practitioner, not a consultant
3. Be specific to the topic and audience
4. Focus on verified principles and documented practices, not fabricated benefits
5. NEVER invent statistics, percentages, or specific performance metrics
6. Use qualifying language when making claims: "research indicates," "industry practices suggest"
7. Base claims on established knowledge rather than fabricated optimizations

CONTENT VERIFICATION REQUIREMENTS:
- Avoid specific unverified metrics or performance claims
- Focus on documented industry challenges and established solutions
- Use principle-based language rather than invented statistics
- Prioritize established methodologies over unverified breakthrough claims

ARTICLE TYPE: {article_type.replace('_', ' ').title()}
- Tone: {type_config['tone']}
- Writing Style: {type_config.get('writing_style', type_config['tone'])}
- Content Focus: {type_config.get('content_focus', 'Comprehensive coverage')}

Write an introduction that perfectly embodies {article_type.replace('_', ' ')} characteristics without buzzwords or unverified claims."""
        
        intro_prompt = f"""Write a framework introduction for a {article_type.replace('_', ' ')} titled "{outline.title}".

Context: {intro_context}
Hook idea: {outline.introduction}
Target audience: {audience}
Key angle: {angle}
Article tone: {type_config['tone']}

CRITICAL REQUIREMENTS:
- NO buzzwords: {type_config['avoid_buzzwords']}
- Write for {audience} as practitioners, not executives
- Focus on verified principles and documented challenges related to {angle}
- NEVER fabricate statistics, percentages, or specific metrics
- Use qualifying language: "manufacturers face," "systems typically require," "practices often involve"
- Base claims on established industry knowledge rather than invented optimizations

VERIFICATION REQUIREMENTS:
- Avoid specific unverified performance claims or metrics
- Focus on documented industry challenges and established solutions
- Use principle-based language rather than fabricated statistics
- Ground claims in verifiable industry practices and known methodologies

Write an introduction framework that:
- Hooks the reader with {article_type.replace('_', ' ')} approach
- Establishes appropriate tone and credibility
- Previews the specific value they'll get
- Sets up the main framework
- Provides ~70% complete introduction
- Uses professional language without hype or unverified claims

Be specific and engaging but avoid fabricated metrics. 120 words for framework content."""
        
        try:
            intro_response = await self._call_claude_api_with_retry(intro_prompt, max_tokens=300, system_prompt=intro_system_prompt)
            article['introduction'] = intro_response.content.strip()
        except Exception as e:
            print(f"Introduction generation failed: {e}")
            article['introduction'] = f"This {article_type.replace('_', ' ')} explores {topic} for {audience}, focusing on {angle}."
        
        previous_content = article['introduction']
        intro_word_count = len(article['introduction'].split())
        
        # Write each section as framework with placeholders
        section_word_counts = []
        for i, section in enumerate(outline.sections):
            print(f"Writing framework section {i+1}: {section['title']}")
            
            section_content = await self.write_framework_section(
                section_title=section['title'],
                ai_points=section.get('ai_points', []),
                article_type=article_type,
                context=f"{article_type.replace('_', ' ')} about {topic} for {audience}, focusing on {angle}",
                previous_content=previous_content,
                target_words=section.get('ai_target_words', 200),
                topic=topic,
                audience=audience
            )
            
            # Add strategic placeholders using the utility method
            placeholder_text = f"\n\n[PLACEHOLDER: {self._get_placeholder_text_for_type(article_type, section['title'])}]\n\n"
            section_content_with_placeholder = section_content + placeholder_text
            
            section_word_count = len(section_content.split())
            section_word_counts.append(section_word_count)
            
            # Add section to article
            article['sections'].append({
                'title': section['title'],
                'content': section_content_with_placeholder,
                'word_count': section_word_count,
                'placeholder_description': section.get('placeholder_description', 'Add your personal insights here')
            })
            
            previous_content = section_content
        
        # Write conclusion framework with enhanced placeholders and source verification system
        conclusion_system_prompt = f"""You are a professional {article_type.replace('_', ' ')} writer.

CRITICAL SOURCE-VERIFICATION AND ANTI-BUZZWORD RULES:
1. NEVER use: {type_config['avoid_buzzwords']}
2. DO NOT repeat themes from previous content
3. Focus on practical next steps based on documented practices, not inspirational language
4. NEVER fabricate statistics, percentages, or specific performance metrics
5. Use qualifying language: "practices suggest," "approaches typically," "methods often"
6. Be specific to the topic and audience based on established knowledge
7. Ground recommendations in verifiable industry practices rather than unverified optimizations

CONTENT VERIFICATION REQUIREMENTS:
- Avoid specific unverified metrics or performance promises
- Focus on documented implementation approaches and established methodologies
- Use principle-based language rather than fabricated success statistics
- Prioritize proven practices over unverified breakthrough claims

ARTICLE TYPE: {article_type.replace('_', ' ').title()}
- Tone: {type_config['tone']}
- Writing Style: {type_config.get('writing_style', type_config['tone'])}
- Content Focus: {type_config.get('content_focus', 'Comprehensive coverage')}

Write a conclusion that matches {article_type.replace('_', ' ')} style without buzzwords, repetition, or unverified claims."""
        
        conclusion_prompt = f"""Write a framework conclusion for the {article_type.replace('_', ' ')} "{outline.title}".

Framework approach: {outline.conclusion_framework}
Previous section ends with: ...{previous_content[-100:]}
Article type: {article_type.replace('_', ' ')}
Required tone: {type_config['tone']}

CRITICAL REQUIREMENTS:
- NO buzzwords: {type_config['avoid_buzzwords']}
- DO NOT repeat previous content themes
- Focus on practical next steps for {audience} based on documented practices
- NEVER fabricate statistics, percentages, or specific performance metrics
- Use qualifying language: "practices suggest," "approaches typically," "methods often"
- Be specific to {topic} and {angle} based on established knowledge
- Ground recommendations in verifiable industry practices rather than unverified claims

VERIFICATION REQUIREMENTS:
- Avoid specific unverified metrics or performance promises
- Focus on documented implementation approaches and established methodologies
- Use principle-based language rather than fabricated success statistics
- Prioritize proven practices over unverified breakthrough claims

Write a conclusion framework that:
- Summarizes key insights appropriately for {article_type.replace('_', ' ')}
- Reinforces the main angle: {angle}
- Uses appropriate tone for article type
- Provides framework for practical next steps based on established practices
- Sets up space for user's personalized closing thoughts
- Avoids all transformation language, buzzwords, and unverified performance claims

Target: 100 words framework content based on verified principles and documented practices."""
        
        try:
            conclusion_response = await self._call_claude_api_with_retry(conclusion_prompt, max_tokens=250, system_prompt=conclusion_system_prompt)
            conclusion_content = conclusion_response.content.strip()
        except Exception as e:
            print(f"Conclusion generation failed: {e}")
            conclusion_content = f"This {article_type.replace('_', ' ')} has covered key aspects of {topic}. The approaches outlined provide a foundation for implementation."
        
        conclusion_placeholder = self._get_placeholder_text_for_type(article_type, "conclusion")
        article['conclusion'] = conclusion_content + f"\n\n[PLACEHOLDER: {conclusion_placeholder}]\n\n"
        
        conclusion_word_count = len(conclusion_content.split())
        
        # Calculate total AI-generated word count (excluding placeholders)
        total_ai_words = intro_word_count + sum(section_word_counts) + conclusion_word_count
        article['word_count'] = total_ai_words
        
        # Add SEO if requested
        if include_seo:
            try:
                article['seo'] = await self._generate_enhanced_seo_elements(topic, audience, outline.title, article_type)
            except Exception as e:
                print(f"SEO generation failed: {e}")
                article['seo'] = self._fallback_seo(topic, article_type, audience)
        
        # Update metadata
        article['metadata'].update({
            'target_length': length,
            'sections_count': len(article['sections']),
            'api_calls_used': len(outline.sections) + 3,  # sections + intro + conclusion + seo
            'generated_timestamp': datetime.now().isoformat(),
            'framework_word_count': total_ai_words,
            'estimated_final_word_count': int(total_ai_words / type_config['word_reduction']),
            'sources_collected': len(sources),
            'source_verification_system': 'active'
        })
        
        return article
    
    def _extract_sources_from_research(self, research_context: Dict[str, Any]) -> List[Dict[str, str]]:
        """Extract sources from research context with enhanced tracking"""
        sources = []
        
        # Check if research context has source information
        if not isinstance(research_context, dict):
            return sources
        
        # Try to get sources from the researcher's source tracker
        if (self.rag_manager and hasattr(self.rag_manager, 'researcher') and 
            hasattr(self.rag_manager.researcher, 'source_tracker')):
            
            # Get recent sources from the source tracker
            recent_sources = self.rag_manager.researcher.source_tracker.get_recent_sources(limit=15)
            
            for source in recent_sources:
                sources.append({
                    'title': source.title,
                    'link': source.link,
                    'snippet': source.snippet,
                    'date': source.date or '',
                    'domain': self._extract_domain(source.link),
                    'search_query': source.search_query or '',
                    'relevance_score': source.relevance_score or 0.0,
                    'timestamp': source.timestamp.isoformat() if source.timestamp else ''
                })
        
        # Fallback: Look for sources in research cache if source tracker not available
        elif hasattr(self.rag_manager, 'researcher') and hasattr(self.rag_manager.researcher, 'research_cache'):
            for cache_key, cache_entry in self.rag_manager.researcher.research_cache.items():
                context_data = cache_entry.get('context', {})
                
                # Look through research sections for source information
                research_sections = ['industry_analysis', 'audience_insights', 'content_trends', 'best_practices', 'recent_developments']
                
                for section_name in research_sections:
                    section = context_data.get(section_name, {})
                    if isinstance(section, dict) and section.get('source_count', 0) > 0:
                        # Try to find stored search results
                        if 'search_results' in cache_entry:
                            for result in cache_entry['search_results'][:2]:  # Limit per section
                                if isinstance(result, dict) and result.get('title') and result.get('link'):
                                    sources.append({
                                        'title': result.get('title', 'No title'),
                                        'link': result.get('link', ''),
                                        'snippet': result.get('snippet', ''),
                                        'date': result.get('date', ''),
                                        'domain': self._extract_domain(result.get('link', '')),
                                        'search_query': cache_key,
                                        'source_section': section_name,
                                        'relevance_score': 1.0
                                    })
        
        # Remove duplicates based on URL
        seen_urls = set()
        unique_sources = []
        for source in sources:
            url = source.get('link', '')
            if url and url not in seen_urls:
                seen_urls.add(url)
                unique_sources.append(source)
        
        # Sort by relevance score if available
        unique_sources.sort(key=lambda x: x.get('relevance_score', 0), reverse=True)
        
        return unique_sources[:12]  # Limit to 12 sources total
    
    async def _conduct_research_and_collect_sources(self, topic: str, audience: str, 
                                                   angle: str, article_type: str) -> List[Dict[str, str]]:
        """Conduct research and collect sources for article"""
        sources = []
        
        if self.rag_manager and hasattr(self.rag_manager, 'researcher'):
            try:
                # Import here to avoid circular imports
                from intelligent_rag import ResearchTask
                
                # Create research task
                research_task = ResearchTask(
                    topic=topic,
                    task_type="article",
                    audience=audience,
                    specific_focus=angle
                )
                
                # Conduct research
                research_context = await self.rag_manager.researcher.build_dynamic_context(research_task)
                
                # Extract sources from research context
                sources = self._extract_sources_from_research(research_context)
                
                # If we have a source tracker, get sources from there too
                if hasattr(self.rag_manager.researcher, 'source_tracker'):
                    task_key = f"{topic}_{article_type}_{int(time.time())}"
                    tracker_sources = self.rag_manager.researcher.source_tracker.export_sources_for_task(task_key)
                    sources.extend(tracker_sources)
                
                # Remove duplicates and limit
                seen_urls = set()
                unique_sources = []
                for source in sources:
                    url = source.get('link', '')
                    if url and url not in seen_urls:
                        seen_urls.add(url)
                        unique_sources.append(source)
                
                sources = unique_sources[:15]  # Limit to 15 sources
                
            except ImportError:
                print("Intelligent RAG not available - using basic source collection")
                sources = []
            except Exception as e:
                print(f"Research and source collection failed: {e}")
                sources = []
        
        return sources
    
    def _get_placeholder_text_for_type(self, article_type: str, section_title: str = "") -> str:
        """Generate appropriate placeholder text based on article type and section"""
        type_config = self.article_type_configs.get(article_type, self.article_type_configs['comprehensive_guide'])
        base_placeholder = type_config['placeholder_focus']
        
        # Customize placeholder based on section if provided
        section_lower = section_title.lower()
        
        if 'introduction' in section_lower or 'intro' in section_lower:
            return f"Add your personal hook, experience, or unique perspective that connects you to {section_title.lower()}"
        elif 'conclusion' in section_lower or 'wrap' in section_lower:
            return f"Add your final thoughts, call-to-action, or future predictions based on your expertise"
        elif any(word in section_lower for word in ['example', 'case', 'study']):
            return f"Add your specific example, case study, or real-world application of {section_title.lower()}"
        elif any(word in section_lower for word in ['tip', 'advice', 'recommendation']):
            return f"Add your expert tips, personal recommendations, or insider advice for {section_title.lower()}"
        elif any(word in section_lower for word in ['trend', 'future', 'prediction']):
            return f"Add your industry insights, predictions, or analysis of future trends in {section_title.lower()}"
        else:
            return f"{base_placeholder} specifically related to {section_title}"
    
    async def _generate_enhanced_seo_elements(self, topic: str, audience: str, title: str, article_type: str) -> Dict[str, Any]:
        """Generate enhanced SEO elements for specific article type with error handling"""
        
        type_config = self.article_type_configs.get(article_type, self.article_type_configs['comprehensive_guide'])
        
        system_prompt = f"""You are an SEO specialist creating elements for {article_type.replace('_', ' ')} articles.

Focus on creating SEO elements that match the tone and approach of {article_type.replace('_', ' ')} content while optimizing for search visibility."""
        
        prompt = f"""Create SEO elements for a {article_type.replace('_', ' ')} titled "{title}" about {topic} for {audience}.

Article Type: {article_type.replace('_', ' ')}
Tone: {type_config['tone']}

Generate:
1. Primary keyword (2-3 words) appropriate for {article_type.replace('_', ' ')}
2. 5 related keywords that fit this article type
3. Meta description (150 chars) using {article_type.replace('_', ' ')} language
4. 5 relevant hashtags for this article type
5. Social media title optimized for {article_type.replace('_', ' ')}

Output as JSON:
{{
  "primary_keyword": "keyword for {article_type.replace('_', ' ')}",
  "related_keywords": ["keyword1", "keyword2", "keyword3", "keyword4", "keyword5"],
  "meta_description": "description under 150 characters for {article_type.replace('_', ' ')}",
  "hashtags": ["#hashtag1", "#hashtag2", "#hashtag3", "#hashtag4", "#hashtag5"],
  "social_title": "social media optimized title for {article_type.replace('_', ' ')}"
}}"""
        
        try:
            response = await self._call_claude_api_with_retry(prompt, max_tokens=500, system_prompt=system_prompt)
            
            # Clean response and parse JSON
            content = response.content.strip()
            if content.startswith('```json'):
                content = content.replace('```json', '').replace('```', '').strip()
            
            return json.loads(content)
        except Exception as e:
            print(f"SEO generation error: {e}")
            return self._fallback_seo(topic, article_type, audience)
    
    def _fallback_seo(self, topic: str, article_type: str, audience: str) -> Dict[str, Any]:
        """Fallback SEO when generation fails"""
        return {
            "primary_keyword": f"{article_type.replace('_', ' ')} {topic.lower()}",
            "related_keywords": [f"{topic} guide", f"{topic} tips", f"{article_type.replace('_', ' ')} {topic}"],
            "meta_description": f"Complete {article_type.replace('_', ' ')} about {topic} for {audience}",
            "hashtags": [f"#{topic.replace(' ', '')}", f"#{article_type.replace('_', '')}", "#Business"],
            "social_title": f"{article_type.replace('_', ' ').title()}: {topic}"
        }
    
    def _create_fallback_enhanced_outline(self, topic: str, article_type: str, audience: str, 
                                        angle: str, target_words: int, type_config: Dict) -> EnhancedArticleOutline:
        """Fallback enhanced outline"""
        return EnhancedArticleOutline(
            title=f"{article_type.replace('_', ' ').title()}: {topic}",
            subtitle=f"Essential insights for {audience}",
            article_type=article_type,
            introduction=f"Framework introduction focusing on {angle}",
            sections=[
                {
                    "title": f"Understanding {topic}",
                    "focus": "Current state and background",
                    "ai_points": ["Key concepts", "Current trends", "Common challenges"],
                    "placeholder_description": f"Add your {type_config['placeholder_focus']} here",
                    "ai_target_words": target_words // 3
                },
                {
                    "title": f"Strategic Approach to {topic}",
                    "focus": "Implementation and methodology",
                    "ai_points": ["Best practices", "Implementation steps", "Success metrics"],
                    "placeholder_description": f"Add your {type_config['placeholder_focus']} here",
                    "ai_target_words": target_words // 3
                },
                {
                    "title": f"Advanced {topic} Insights",
                    "focus": "Advanced strategies and future considerations",
                    "ai_points": ["Expert strategies", "Case studies", "Future trends"],
                    "placeholder_description": f"Add your {type_config['placeholder_focus']} here",
                    "ai_target_words": target_words // 3
                }
            ],
            conclusion_framework="Summarize key points and provide next steps framework",
            target_word_count=target_words,
            content_generation_mode="framework_with_placeholders",
            placeholder_strategy=type_config['placeholder_focus']
        )
    
    def _extract_domain(self, url: str) -> str:
        """Extract domain from URL"""
        try:
            from urllib.parse import urlparse
            parsed = urlparse(url)
            return parsed.netloc
        except:
            return url.split('//')[1].split('/')[0] if '//' in url else url
    
    def get_article_type_descriptions(self) -> Dict[str, str]:
        """Get descriptions of available article types for frontend"""
        return {
            'comprehensive_guide': 'Complete guide with step-by-step information and examples',
            'opinion_piece': 'Persuasive article expressing viewpoints and arguments',
            'case_study_analysis': 'Detailed analysis of specific examples or situations',
            'trend_analysis': 'Analysis of current and future trends in your industry',
            'how_to_guide': 'Practical step-by-step instructions and tutorials',
            'thought_leadership': 'Visionary content positioning you as an industry leader',
            'industry_insights': 'Expert commentary and insider knowledge sharing',
            'comparison_review': 'Side-by-side evaluation and recommendations'
        }
    
    def get_content_generation_descriptions(self) -> Dict[str, str]:
        """Get descriptions of content generation modes for frontend"""
        return {
            'framework_with_placeholders': '70% AI content with strategic placeholders for your insights',
            'partial_sections': '60% AI content with partially completed sections for your additions',
            'outline_with_starters': 'Detailed outline with section starters and guidance for completion'
        }
    
    def get_word_count_options(self) -> Dict[str, Dict[str, int]]:
        """Get available word count options"""
        return self.word_count_options