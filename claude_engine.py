# claude_engine.py - Enhanced Claude Content Engine with Complete Writing Style Analysis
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
class WritingStyleProfile:
    """Comprehensive writing style analysis extracted from reference text"""
    # Core voice and tone
    voice_characteristics: str  # first/third person, authoritative/conversational
    tone_spectrum: str  # formal/casual, serious/playful, technical/accessible
    personality_elements: str  # humor, warmth, directness, etc.
    
    # Sentence and structure patterns
    sentence_structure: str  # length, complexity, variety patterns
    paragraph_style: str  # length, organization, flow patterns
    transition_patterns: str  # how ideas connect, flow techniques
    
    # Language and vocabulary
    vocabulary_level: str  # technical/accessible, industry jargon usage
    language_patterns: str  # active/passive voice, specific word choices
    punctuation_style: str  # em dashes, semicolons, ellipses usage
    
    # Content approach
    content_organization: str  # how information is structured
    example_usage: str  # types of examples, analogies, metaphors
    engagement_techniques: str  # questions, calls-to-action, reader involvement
    
    # Professional characteristics
    expertise_level: str  # how technical depth is handled
    formality_level: str  # business formal, professional casual, etc.
    authority_markers: str  # credibility indicators used
    
    # Key phrases and patterns
    signature_phrases: List[str]  # unique expressions frequently used
    opening_patterns: str  # how content typically begins
    closing_patterns: str  # how content typically ends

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

@dataclass
class SocialPost:
    """Individual social media post extracted from article"""
    post_number: int
    content: str
    hook: str
    length: str
    section_source: str
    key_point: str
    style_notes: str

class ClaudeContentEngine:
    """Enhanced content engine with complete writing style analysis and social post generation"""
    
    def __init__(self):
        self.api_key = os.getenv("ANTHROPIC_API_KEY")
        if not self.api_key:
            raise ValueError("ANTHROPIC_API_KEY required in .env file")
        
        self.model = "claude-sonnet-4-20250514"
        self.api_base = "https://api.anthropic.com/v1/messages"
        
        # Enhanced retry configuration
        self.max_retries = 3
        self.base_delay = 2
        self.max_delay = 60
        self.backoff_multiplier = 2
        self.jitter = True
        
        # Rate limiting tracking
        self.request_timestamps = []
        self.requests_per_minute_limit = 50
        
        # Initialize Intelligent RAG
        if RAG_AVAILABLE:
            try:
                from intelligent_rag import IntelligentRAGManager
                self.rag_manager = IntelligentRAGManager(self)
                print("Intelligent RAG manager initialized with writing style analysis support")
            except Exception as e:
                print(f"Intelligent RAG initialization failed: {e}")
                self.rag_manager = None
        else:
            self.rag_manager = None
        
        # Article type configurations (keeping existing structure)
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
        if error_type == "overloaded":
            base = self.base_delay * 3
        elif error_type == "rate_limited":
            base = self.base_delay * 2
        else:
            base = self.base_delay
        
        delay = min(base * (self.backoff_multiplier ** attempt), self.max_delay)
        
        if self.jitter:
            jitter_range = delay * 0.1
            delay += random.uniform(-jitter_range, jitter_range)
        
        return max(delay, 1.0)
    
    def _check_rate_limit(self):
        """Simple rate limiting check"""
        now = time.time()
        
        self.request_timestamps = [
            ts for ts in self.request_timestamps 
            if now - ts < 60
        ]
        
        if len(self.request_timestamps) >= self.requests_per_minute_limit * 0.9:
            sleep_time = 60 - (now - self.request_timestamps[0])
            if sleep_time > 0:
                print(f"Rate limit protection: sleeping for {sleep_time:.1f} seconds")
                time.sleep(sleep_time)
        
        self.request_timestamps.append(now)
    
    def _initialize_context(self):
        """Initialize RAG with enhanced context including writing style analysis"""
        if not self.rag_manager:
            return
        
        # Enhanced expert personalities
        personalities = {
            'writer': {
                'role': 'Professional content writer with complete writing style adaptation',
                'approach': 'Analyze and replicate comprehensive writing patterns including structure, voice, vocabulary, and flow',
                'expertise': 'Writing style analysis, voice matching, sentence pattern replication, tone consistency',
                'style': 'Adaptable to match any writing style while maintaining content quality and verification standards'
            },
            'researcher': {
                'role': 'Research specialist and source validator',
                'approach': 'Comprehensive source gathering with verification focus',
                'expertise': 'Web research, source credibility, citation formatting, fact-checking',
                'style': 'Thorough, accurate, citation-focused research with verification protocols'
            },
            'style_analyst': {
                'role': 'Complete writing style analysis and pattern recognition specialist',
                'approach': 'Extract detailed writing patterns including sentence structure, vocabulary, voice, organization',
                'expertise': 'Voice analysis, sentence pattern recognition, vocabulary profiling, flow analysis',
                'style': 'Precise pattern recognition with comprehensive style documentation'
            }
        }
        
        for role, data in personalities.items():
            self.rag_manager.base_rag.add_agent_personality(role, data)
        
        # Enhanced brand guidelines
        brand_guidelines = {
            'verification_first': 'All claims must be based on verifiable sources or established knowledge',
            'style_consistency': 'Apply complete writing style from reference including structure, voice, vocabulary, and flow',
            'source_transparency': 'Track and provide verifiable sources for all research claims',
            'framework_structure': 'Generate 60-75% content with strategic placeholders for user insights',
            'audience_focused': 'Write specifically for researched audience preferences and needs',
            'practical_value': 'Provide actionable insights based on documented best practices'
        }
        
        self.rag_manager.base_rag.add_brand_guidelines(brand_guidelines)
    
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
                self._check_rate_limit()
                return await self._call_claude_api(prompt, max_tokens, system_prompt)
                
            except Exception as e:
                error_message = str(e)
                
                if "overloaded" in error_message.lower() or "529" in error_message:
                    error_type = "overloaded"
                elif "rate_limit" in error_message.lower() or "429" in error_message:
                    error_type = "rate_limited"
                elif "400" in error_message:
                    print(f"Bad request error (400): {error_message}")
                    raise e
                elif "401" in error_message or "403" in error_message:
                    print(f"Authentication error: {error_message}")
                    raise e
                else:
                    error_type = "unknown"
                
                if attempt == self.max_retries:
                    print(f"Final retry failed: {error_message}")
                    raise e
                
                delay = self._calculate_retry_delay(attempt, error_type)
                
                print(f"Attempt {attempt + 1}/{self.max_retries + 1} failed ({error_type}): {error_message}")
                print(f"Retrying in {delay:.1f} seconds...")
                
                await asyncio.sleep(delay)
        
        raise Exception("Max retries exceeded")
    
    async def analyze_tonal_reference(self, reference_text: str) -> Dict[str, Any]:
        """Analyze complete writing style from reference text"""
        
        system_prompt = """You are a professional writing style analyst specializing in comprehensive style pattern recognition.

Your task is to analyze writing samples and extract detailed style patterns including:
- Voice characteristics (person, authority level, conversational style)
- Sentence structure patterns (length, complexity, variety)
- Vocabulary and language choices
- Paragraph organization and flow
- Punctuation and formatting preferences
- Content organization approaches
- Engagement techniques and reader interaction patterns
- Professional tone and formality level

Provide specific, actionable insights that can be used to replicate the writing style."""

        prompt = f"""Analyze this writing sample and provide a comprehensive writing style profile:

WRITING SAMPLE:
{reference_text[:3000]}...

Extract and document:

1. VOICE CHARACTERISTICS:
   - Person used (first/third person patterns)
   - Authority level (authoritative/conversational/collaborative)
   - Personality elements (humor, warmth, directness, etc.)

2. SENTENCE STRUCTURE PATTERNS:
   - Average sentence length and variety
   - Complexity patterns (simple/compound/complex)
   - Rhythm and flow characteristics

3. VOCABULARY & LANGUAGE:
   - Technical vs accessible language balance
   - Industry jargon usage patterns
   - Active vs passive voice preferences
   - Specific word choice patterns

4. PARAGRAPH & ORGANIZATION:
   - Paragraph length preferences
   - Information flow patterns
   - Transition techniques between ideas
   - Content structure approach

5. PUNCTUATION STYLE:
   - Em dash, semicolon, ellipses usage
   - Question mark patterns
   - Exclamation point frequency
   - Parenthetical usage

6. ENGAGEMENT TECHNIQUES:
   - Reader involvement methods
   - Question usage patterns
   - Call-to-action style
   - Example and analogy patterns

7. PROFESSIONAL CHARACTERISTICS:
   - Formality level (business formal/professional casual/conversational)
   - Expertise demonstration methods
   - Credibility building techniques
   - Technical depth handling

8. SIGNATURE PATTERNS:
   - Frequently used phrases or expressions
   - Opening and closing patterns
   - Unique stylistic elements

Provide specific, actionable guidelines that can be used to replicate this writing style in new content while maintaining the author's authentic voice.

Output as structured JSON format for easy integration."""

        try:
            response = await self._call_claude_api_with_retry(prompt, max_tokens=1500, system_prompt=system_prompt)
            
            # Try to parse as JSON, fallback to structured text
            content = response.content.strip()
            if content.startswith('{') and content.endswith('}'):
                try:
                    return json.loads(content)
                except json.JSONDecodeError:
                    pass
            
            # Parse structured text response into organized format
            analysis = self._parse_style_analysis(content)
            return analysis
            
        except Exception as e:
            print(f"Writing style analysis failed: {e}")
            return {
                "error": "Analysis failed",
                "fallback_guidance": "Use professional, clear writing style with moderate formality",
                "analysis_attempted": True
            }
    
    def _parse_style_analysis(self, analysis_text: str) -> Dict[str, Any]:
        """Parse writing style analysis into structured format"""
        sections = {}
        current_section = None
        current_content = []
        
        lines = analysis_text.split('\n')
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            # Check if line is a section header
            if any(keyword in line.upper() for keyword in [
                'VOICE', 'SENTENCE', 'VOCABULARY', 'PARAGRAPH', 
                'PUNCTUATION', 'ENGAGEMENT', 'PROFESSIONAL', 'SIGNATURE'
            ]):
                # Save previous section
                if current_section and current_content:
                    sections[current_section] = ' '.join(current_content)
                
                # Start new section
                section_name = re.sub(r'^\d+\.\s*', '', line.replace(':', '')).lower()
                section_name = re.sub(r'[^\w\s]', '', section_name).replace(' ', '_')
                current_section = section_name
                current_content = []
            else:
                # Clean bullet points and add content
                if line.startswith('-') or line.startswith('•'):
                    current_content.append(line[1:].strip())
                else:
                    current_content.append(line)
        
        # Save last section
        if current_section and current_content:
            sections[current_section] = ' '.join(current_content)
        
        # Ensure we have key style elements
        if not sections:
            sections = {
                "voice_characteristics": "Professional, authoritative tone with clear communication style",
                "sentence_structure": "Moderate sentence length with good variety and clear flow",
                "vocabulary_language": "Professional vocabulary with accessible explanations",
                "paragraph_organization": "Well-structured paragraphs with logical flow",
                "engagement_techniques": "Clear examples and practical applications",
                "professional_characteristics": "Professional expertise balanced with approachability"
            }
        
        return {
            "style_profile": sections,
            "analysis_timestamp": datetime.now().isoformat(),
            "comprehensive_analysis": True
        }
    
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
    
    async def write_enhanced_article_with_tone(self, topic: str, article_type: str, audience: str, 
                                             length: str, angle: str, content_generation: str, 
                                             include_seo: bool = True, custom_word_count: Optional[int] = None,
                                             tonal_guidance: Optional[Dict] = None) -> Dict[str, Any]:
        """Write enhanced article with comprehensive writing style application"""
        
        # Generate enhanced outline
        print(f"Creating {article_type.replace('_', ' ')} outline for {topic}...")
        outline = await self.generate_enhanced_article_outline(
            topic, article_type, audience, length, angle, content_generation, custom_word_count
        )
        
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
            'sources': sources,
            'metadata': {
                'topic': topic,
                'audience': audience,
                'angle': angle,
                'approach': f'Writing style-matched framework generation for {article_type.replace("_", " ")} with placeholders',
                'placeholder_strategy': outline.placeholder_strategy,
                'custom_word_count': custom_word_count,
                'verification_system': 'active',
                'style_guidance_applied': bool(tonal_guidance)
            }
        }
        
        # Create style application guidance
        style_guidance = self._create_style_guidance(tonal_guidance, article_type)
        
        # Write introduction with style
        article['introduction'] = await self._write_section_with_style(
            "introduction", outline.introduction, style_guidance, topic, audience, article_type
        )
        intro_word_count = len(article['introduction'].split())
        
        # Write each section with style
        section_word_counts = []
        previous_content = article['introduction']
        
        for i, section in enumerate(outline.sections):
            print(f"Writing styled section {i+1}: {section['title']}")
            
            section_content = await self._write_section_with_style(
                section['title'], 
                f"Cover these points: {', '.join(section.get('ai_points', []))}",
                style_guidance,
                topic,
                audience, 
                article_type,
                previous_content,
                section.get('ai_target_words', 200)
            )
            
            # Add strategic placeholders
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
        
        # Write conclusion with style
        article['conclusion'] = await self._write_section_with_style(
            "conclusion", outline.conclusion_framework, style_guidance, topic, audience, article_type, previous_content
        )
        conclusion_word_count = len(article['conclusion'].split())
        
        # Calculate total word count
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
            'api_calls_used': len(outline.sections) + 3,
            'generated_timestamp': datetime.now().isoformat(),
            'framework_word_count': total_ai_words,
            'estimated_final_word_count': int(total_ai_words / self.article_type_configs.get(article_type, {}).get('word_reduction', 0.7)),
            'sources_collected': len(sources),
            'writing_style_applied': bool(tonal_guidance)
        })
        
        return article
    
    def _create_style_guidance(self, tonal_guidance: Optional[Dict], article_type: str) -> str:
        """Create comprehensive style guidance for content generation"""
        if not tonal_guidance or 'style_profile' not in tonal_guidance:
            return "Use professional, clear writing style appropriate for the article type."
        
        style_profile = tonal_guidance['style_profile']
        guidance_parts = []
        
        # Voice and tone guidance
        if 'voice_characteristics' in style_profile:
            guidance_parts.append(f"Voice: {style_profile['voice_characteristics']}")
        
        # Sentence structure guidance
        if 'sentence_structure' in style_profile:
            guidance_parts.append(f"Sentences: {style_profile['sentence_structure']}")
        
        # Vocabulary guidance
        if 'vocabulary_language' in style_profile:
            guidance_parts.append(f"Language: {style_profile['vocabulary_language']}")
        
        # Organization guidance
        if 'paragraph_organization' in style_profile:
            guidance_parts.append(f"Organization: {style_profile['paragraph_organization']}")
        
        # Engagement guidance
        if 'engagement_techniques' in style_profile:
            guidance_parts.append(f"Engagement: {style_profile['engagement_techniques']}")
        
        return " | ".join(guidance_parts) if guidance_parts else "Professional writing style"
    
    async def _write_section_with_style(self, section_title: str, section_guidance: str, 
                                      style_guidance: str, topic: str, audience: str, 
                                      article_type: str, previous_content: str = "", 
                                      target_words: int = 200) -> str:
        """Write section with comprehensive style application"""
        
        type_config = self.article_type_configs.get(article_type, self.article_type_configs['comprehensive_guide'])
        
        system_prompt = f"""You are a professional content writer specializing in writing style replication and adaptation.

CRITICAL WRITING STYLE REQUIREMENTS:
Apply this comprehensive writing style guidance throughout your content:
{style_guidance}

CONTENT VERIFICATION REQUIREMENTS:
1. NEVER use: {type_config['avoid_buzzwords']}
2. This section MUST be different from previous content - DO NOT repeat themes
3. BE SPECIFIC - but ONLY make claims you can verify from provided sources or general industry knowledge
4. NEVER fabricate statistics, percentages, timeframes, or performance metrics without verification
5. Use qualifying language: "industry practices suggest," "common approaches include," "established methods show"
6. Write like a practitioner working in the field, not a consultant
7. Focus on documented practices and verified principles rather than invented optimizations

WRITING STYLE APPLICATION:
- Match the sentence structure, vocabulary, and voice patterns from the style guidance
- Maintain the same level of formality and engagement techniques
- Use similar paragraph organization and flow patterns
- Apply the same punctuation and language preferences
- Keep the personality elements and professional characteristics consistent

ARTICLE TYPE: {article_type.replace('_', ' ').title()}
- Content Focus: {type_config.get('content_focus', 'Comprehensive coverage')}
- Required Tone: {type_config['tone']}

Write content that embodies both the specified writing style AND the article type requirements while avoiding all buzzwords and unverified claims."""
        
        context_note = f"\nPrevious content covered: {previous_content[-150:]}" if previous_content else ""
        
        prompt = f"""Write a {target_words}-word section for "{section_title}" applying the specified writing style.

SECTION GUIDANCE: {section_guidance}

WRITING STYLE TO MATCH: {style_guidance}

Article context: {topic} for {audience}{context_note}

CRITICAL REQUIREMENTS:
- Apply the complete writing style from the guidance (sentence structure, vocabulary, voice, flow)
- NO use of these words: {type_config['avoid_buzzwords']}
- This section must be DIFFERENT from previous content - no repetition of themes
- ONLY make claims you can verify from provided sources or established industry knowledge
- NEVER fabricate specific metrics, percentages, timeframes, or performance statistics
- Use qualifying language when making claims
- Write in the authentic voice and style specified in the guidance

STYLE CONSISTENCY REQUIREMENTS:
- Match sentence length and complexity patterns
- Use similar vocabulary choices and technical level
- Apply the same voice characteristics (person, authority level)
- Maintain consistent paragraph organization
- Use similar engagement techniques and flow patterns

Target: {target_words} words that perfectly match the writing style while providing valuable, verified content for this article type."""
        
        try:
            response = await self._call_claude_api_with_retry(prompt, max_tokens=800, system_prompt=system_prompt)
            return response.content.strip()
        except Exception as e:
            print(f"Styled section writing failed: {e}")
            return f"## {section_title}\n\n{section_guidance}\n\n[PLACEHOLDER: Add your insights about {section_title}]"
    
    async def generate_social_posts_from_article(self, article_result: Dict[str, Any], 
                                               tonal_guidance: Optional[Dict] = None) -> List[Dict[str, Any]]:
        """Generate 4 social media posts extracted from article content with style matching"""
        
        # Extract key content sections
        sections = article_result.get('sections', [])
        if len(sections) < 3:
            return []
        
        style_guidance = self._create_style_guidance(tonal_guidance, article_result.get('article_type', 'comprehensive_guide'))
        
        system_prompt = f"""You are a social media content specialist who extracts engaging posts from articles while maintaining the author's authentic writing style.

WRITING STYLE TO MAINTAIN:
{style_guidance}

Your task is to create 4 distinct social media posts that:
1. Extract different key points from the article
2. Maintain the author's authentic writing style and voice
3. Are slightly reworded to sound fresh but consistent
4. Follow LinkedIn best practices for engagement
5. Each post focuses on a different aspect/section of the article

Post requirements:
- Post 1: Short, punchy insight (150-200 characters)
- Post 2: Medium insight with context (300-400 characters) 
- Post 3: Detailed point with example (400-500 characters)
- Post 4: Call-to-action or conclusion (200-300 characters)

Apply the author's writing style consistently across all posts including sentence structure, vocabulary choices, voice characteristics, and engagement patterns."""
        
        # Prepare article content for analysis
        article_content = f"""
        Title: {article_result.get('title', '')}
        
        Introduction: {article_result.get('introduction', '')}
        
        Sections:
        {chr(10).join([f"Section: {section.get('title', '')}\nContent: {section.get('content', '')[:300]}..." for section in sections[:4]])}
        
        Conclusion: {article_result.get('conclusion', '')}
        """
        
        prompt = f"""Extract 4 social media posts from this article content, maintaining the author's writing style:

ARTICLE CONTENT:
{article_content}

AUTHOR'S WRITING STYLE TO MAINTAIN:
{style_guidance}

Create 4 posts that:
1. Extract different key insights from different sections
2. Maintain the author's authentic voice and style patterns
3. Are reworded to sound fresh while staying consistent with their style
4. Follow the specified length guidelines
5. Each targets a different aspect of the article

Output as JSON array with this structure:
[
  {{
    "post_number": 1,
    "content": "extracted and slightly reworded content maintaining author's style",
    "hook": "opening phrase/approach used",
    "length": "short",
    "section_source": "which section this came from",
    "key_point": "main insight extracted",
    "style_notes": "how author's style was applied"
  }}
]

Ensure each post sounds like it was written by the same person who wrote the article, using their sentence patterns, vocabulary choices, and voice characteristics."""
        
        try:
            response = await self._call_claude_api_with_retry(prompt, max_tokens=1200, system_prompt=system_prompt)
            
            # Parse JSON response
            content = response.content.strip()
            if content.startswith('```json'):
                content = content.replace('```json', '').replace('```', '').strip()
            
            try:
                posts = json.loads(content)
                return posts if isinstance(posts, list) else []
            except json.JSONDecodeError:
                # Fallback: create simple posts
                return self._create_fallback_social_posts(article_result)
                
        except Exception as e:
            print(f"Social post generation failed: {e}")
            return self._create_fallback_social_posts(article_result)
    
    def _create_fallback_social_posts(self, article_result: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Create fallback social posts when generation fails"""
        title = article_result.get('title', 'Article')
        topic = article_result.get('metadata', {}).get('topic', 'this topic')
        
        return [
            {
                "post_number": 1,
                "content": f"Key insight from my latest article: {title}. The data shows clear patterns worth exploring.",
                "hook": "Key insight",
                "length": "short",
                "section_source": "Introduction",
                "key_point": "Main article insight",
                "style_notes": "Professional, direct approach"
            },
            {
                "post_number": 2,
                "content": f"What I've learned about {topic}: Implementation approaches that actually work focus on documented methodologies with proven results.",
                "hook": "What I've learned",
                "length": "medium",
                "section_source": "Section 1",
                "key_point": "Implementation approaches",
                "style_notes": "Personal experience framing"
            },
            {
                "post_number": 3,
                "content": f"Solution methods I've tested for {topic}: The evidence shows specific patterns in successful implementations. Here's what the data reveals about effective approaches.",
                "hook": "Solution methods I've tested",
                "length": "medium",
                "section_source": "Section 2",
                "key_point": "Tested solutions",
                "style_notes": "Evidence-based perspective"
            },
            {
                "post_number": 4,
                "content": f"Bottom line on {topic}: Focus on verified methods that deliver measurable results. Skip the unproven approaches.",
                "hook": "Bottom line",
                "length": "short",
                "section_source": "Conclusion",
                "key_point": "Final recommendation",
                "style_notes": "Direct, actionable conclusion"
            }
        ]
    
    # Keep all existing methods from original claude_engine.py
    async def generate_enhanced_article_outline(self, topic: str, article_type: str, audience: str, 
                                              length: str, angle: str, content_generation: str,
                                              custom_word_count: Optional[int] = None) -> EnhancedArticleOutline:
        """Generate enhanced article outline with source verification system and custom word count"""
        
        type_config = self.article_type_configs.get(article_type, self.article_type_configs['comprehensive_guide'])
        
        context = await self._get_intelligent_context(
            task=f"Create {article_type.replace('_', ' ')} outline for {topic} with angle {angle}",
            role="writer",
            topic=topic,
            audience=audience,
            task_type="article",
            specific_focus=angle
        )
        
        if custom_word_count:
            target_words = custom_word_count
            framework_words = int(target_words * type_config['word_reduction'])
        else:
            word_counts = {'short': 1000, 'medium': 1500, 'long': 2200}
            target_words = word_counts.get(length, 1500)
            framework_words = int(target_words * type_config['word_reduction'])
        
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

Article Type Specifications:
- Tone: {type_config['tone']}
- Structure: {type_config['structure']}
- Writing Style: {type_config.get('writing_style', type_config['tone'])}
- Content Focus: {type_config.get('content_focus', 'Comprehensive coverage')}"""
        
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
- Use qualifying language when needed

Create an outline with:
1. Professional title (NO hype words, based on verifiable approach)
2. Practical introduction that fits the article type
3. 3-4 main sections with DISTINCT focuses
4. Conclusion framework with placeholder for user's final thoughts

Output as JSON with complete structure."""
        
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
    
    async def _conduct_research_and_collect_sources(self, topic: str, audience: str, 
                                                   angle: str, article_type: str) -> List[Dict[str, str]]:
        """Conduct research and collect sources for article"""
        sources = []
        
        if self.rag_manager and hasattr(self.rag_manager, 'researcher'):
            try:
                from intelligent_rag import ResearchTask
                
                research_task = ResearchTask(
                    topic=topic,
                    task_type="article",
                    audience=audience,
                    specific_focus=angle
                )
                
                research_context = await self.rag_manager.researcher.build_dynamic_context(research_task)
                sources = self._extract_sources_from_research(research_context)
                
                if hasattr(self.rag_manager.researcher, 'source_tracker'):
                    task_key = f"{topic}_{article_type}_{int(time.time())}"
                    tracker_sources = self.rag_manager.researcher.source_tracker.export_sources_for_task(task_key)
                    sources.extend(tracker_sources)
                
                seen_urls = set()
                unique_sources = []
                for source in sources:
                    url = source.get('link', '')
                    if url and url not in seen_urls:
                        seen_urls.add(url)
                        unique_sources.append(source)
                
                sources = unique_sources[:15]
                
            except Exception as e:
                print(f"Research and source collection failed: {e}")
                sources = []
        
        return sources
    
    def _extract_sources_from_research(self, research_context: Dict[str, Any]) -> List[Dict[str, str]]:
        """Extract sources from research context"""
        sources = []
        
        if not isinstance(research_context, dict):
            return sources
        
        if (self.rag_manager and hasattr(self.rag_manager, 'researcher') and 
            hasattr(self.rag_manager.researcher, 'source_tracker')):
            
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
        
        return sources[:12]
    
    def _extract_domain(self, url: str) -> str:
        """Extract domain from URL"""
        try:
            from urllib.parse import urlparse
            parsed = urlparse(url)
            return parsed.netloc
        except:
            return url.split('//')[1].split('/')[0] if '//' in url else url
    
    def _get_placeholder_text_for_type(self, article_type: str, section_title: str = "") -> str:
        """Generate appropriate placeholder text based on article type and section"""
        type_config = self.article_type_configs.get(article_type, self.article_type_configs['comprehensive_guide'])
        base_placeholder = type_config['placeholder_focus']
        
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
        """Generate enhanced SEO elements for specific article type"""
        
        type_config = self.article_type_configs.get(article_type, self.article_type_configs['comprehensive_guide'])
        
        system_prompt = f"""You are an SEO specialist creating elements for {article_type.replace('_', ' ')} articles."""
        
        prompt = f"""Create SEO elements for a {article_type.replace('_', ' ')} titled "{title}" about {topic} for {audience}.

Generate:
1. Primary keyword (2-3 words)
2. 5 related keywords
3. Meta description (150 chars)
4. 5 relevant hashtags
5. Social media title

Output as JSON."""
        
        try:
            response = await self._call_claude_api_with_retry(prompt, max_tokens=500, system_prompt=system_prompt)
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
    
    # Keep compatibility with existing methods
    async def write_enhanced_article(self, topic: str, article_type: str, audience: str, length: str, 
                                   angle: str, content_generation: str, include_seo: bool = True,
                                   custom_word_count: Optional[int] = None) -> Dict[str, Any]:
        """Original method for backward compatibility - calls the enhanced version without tonal guidance"""
        return await self.write_enhanced_article_with_tone(
            topic=topic,
            article_type=article_type,
            audience=audience,
            length=length,
            angle=angle,
            content_generation=content_generation,
            include_seo=include_seo,
            custom_word_count=custom_word_count,
            tonal_guidance=None
        )
    
    async def write_framework_section(self, section_title: str, ai_points: List[str], 
                                    article_type: str, context: str, previous_content: str = "", 
                                    target_words: int = 200, topic: str = "", audience: str = "") -> str:
        """Write framework section (compatibility method)"""
        return await self._write_section_with_style(
            section_title=section_title,
            section_guidance=f"Cover these points: {', '.join(ai_points)}",
            style_guidance="Professional writing style appropriate for the article type",
            topic=topic,
            audience=audience,
            article_type=article_type,
            previous_content=previous_content,
            target_words=target_words
        )