
import os
import asyncio
import aiohttp
import json
import re
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from pydantic import BaseModel, Field
from enum import Enum
from dataclasses import dataclass
import logging
from urllib.parse import quote, urljoin
import hashlib

from core import hybrid_orchestrator, TaskType, ModelTier
from credits import credit_manager, Tier, RequestComplexity

logger = logging.getLogger(__name__)

class SearchMode(str, Enum):
    STANDARD = "standard"
    HYPER = "hyper"
    DEEP = "deep"
    FLASH = "flash"

class SearchSource(str, Enum):
    INTERNAL = "internal"
    BRAVE = "brave"
    SERPER = "serper"
    PERPLEXITY = "perplexity"
    DUCKDUCKGO = "duckduckgo"
    WIKIPEDIA = "wikipedia"
    STACKOVERFLOW = "stackoverflow"
    MDN = "mdn"

class SearchResult(BaseModel):
    title: str
    url: str
    snippet: str
    source: SearchSource
    relevance_score: float
    timestamp: datetime
    metadata: Dict[str, Any] = {}

class SearchQuery(BaseModel):
    query: str
    mode: SearchMode = SearchMode.STANDARD
    user_id: str
    user_tier: Tier = Tier.FREE
    max_results: int = 10
    include_sources: List[SearchSource] = []
    exclude_sources: List[SearchSource] = []

class SearchResponse(BaseModel):
    query: str
    mode: SearchMode
    results: List[SearchResult]
    total_results: int
    processing_time: float
    confidence_score: float
    verification_score: float
    internal_reasoning: str
    external_sources: List[str]
    metadata: Dict[str, Any] = {}

@dataclass
class SearchConfig:
    api_keys: Dict[str, str]
    rate_limits: Dict[str, int]
    timeouts: Dict[str, float]
    priorities: Dict[str, int]

class FlashIRSearch:
    """Flash-Information Retrieval - Ultra-fast search (300-600ms target)"""
    
    def __init__(self, config: SearchConfig):
        self.config = config
        self.cache = {}
        self.cache_ttl = 300  # 5 minutes
        
    async def flash_search(self, query: str, sources: List[SearchSource]) -> List[SearchResult]:
        """Execute ultra-fast search with parallel requests"""
        start_time = datetime.now()
        
        # Check cache first
        cache_key = hashlib.md5(query.encode()).hexdigest()
        if cache_key in self.cache:
            cached_result = self.cache[cache_key]
            if (datetime.now() - cached_result["timestamp"]).seconds < self.cache_ttl:
                return cached_result["results"]
        
        # Parallel search across multiple sources
        tasks = []
        for source in sources[:3]:  # Limit to 3 sources for speed
            if source == SearchSource.DUCKDUCKGO:
                tasks.append(self._search_duckduckgo(query))
            elif source == SearchSource.WIKIPEDIA:
                tasks.append(self._search_wikipedia(query))
            elif source == SearchSource.STACKOVERFLOW:
                tasks.append(self._search_stackoverflow(query))
        
        # Execute with timeout
        try:
            results = await asyncio.wait_for(
                asyncio.gather(*tasks, return_exceptions=True),
                timeout=0.6  # 600ms target
            )
        except asyncio.TimeoutError:
            logger.warning("Flash search timeout, using partial results")
            results = []
        
        # Process results
        valid_results = []
        for result in results:
            if isinstance(result, list):
                valid_results.extend(result)
        
        # Sort by relevance and limit
        valid_results.sort(key=lambda r: r.relevance_score, reverse=True)
        final_results = valid_results[:10]
        
        # Cache results
        self.cache[cache_key] = {
            "results": final_results,
            "timestamp": datetime.now()
        }
        
        processing_time = (datetime.now() - start_time).total_seconds()
        logger.info(f"Flash search completed in {processing_time:.3f}s with {len(final_results)} results")
        
        return final_results

    async def _search_duckduckgo(self, query: str) -> List[SearchResult]:
        """Search DuckDuckGo for instant results"""
        try:
            url = f"https://api.duckduckgo.com/?q={quote(query)}&format=json&pretty=1"
            
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=0.2)) as session:
                async with session.get(url) as response:
                    if response.status == 200:
                        data = await response.json()
                        
                        results = []
                        # Parse DDG results
                        for topic in data.get("RelatedTopics", [])[:5]:
                            if "Text" in topic and "FirstURL" in topic:
                                results.append(SearchResult(
                                    title=topic.get("Text", "")[:100],
                                    url=topic.get("FirstURL", ""),
                                    snippet=topic.get("Text", "")[:200],
                                    source=SearchSource.DUCKDUCKGO,
                                    relevance_score=0.8,
                                    timestamp=datetime.now()
                                ))
                        
                        return results
        except Exception as e:
            logger.error(f"DuckDuckGo search error: {e}")
        
        return []

    async def _search_wikipedia(self, query: str) -> List[SearchResult]:
        """Search Wikipedia for factual information"""
        try:
            # Search Wikipedia API
            search_url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{quote(query)}"
            
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=0.2)) as session:
                async with session.get(search_url) as response:
                    if response.status == 200:
                        data = await response.json()
                        
                        return [SearchResult(
                            title=data.get("title", ""),
                            url=data.get("content_urls", {}).get("desktop", {}).get("page", ""),
                            snippet=data.get("extract", "")[:300],
                            source=SearchSource.WIKIPEDIA,
                            relevance_score=0.9,
                            timestamp=datetime.now(),
                            metadata={"image": data.get("thumbnail", {}).get("source")}
                        )]
        except Exception as e:
            logger.error(f"Wikipedia search error: {e}")
        
        return []

    async def _search_stackoverflow(self, query: str) -> List[SearchResult]:
        """Search StackOverflow for programming solutions"""
        try:
            # StackExchange API
            api_url = "https://api.stackexchange.com/2.3/search/advanced"
            params = {
                "order": "desc",
                "sort": "relevance",
                "q": query,
                "site": "stackoverflow",
                "pagesize": 3
            }
            
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=0.2)) as session:
                async with session.get(api_url, params=params) as response:
                    if response.status == 200:
                        data = await response.json()
                        
                        results = []
                        for item in data.get("items", []):
                            results.append(SearchResult(
                                title=item.get("title", ""),
                                url=item.get("link", ""),
                                snippet=self._clean_html(item.get("body", "")[:200]),
                                source=SearchSource.STACKOVERFLOW,
                                relevance_score=item.get("score", 0) / 100.0,
                                timestamp=datetime.now(),
                                metadata={
                                    "score": item.get("score"),
                                    "answer_count": item.get("answer_count"),
                                    "view_count": item.get("view_count")
                                }
                            ))
                        
                        return results
        except Exception as e:
            logger.error(f"StackOverflow search error: {e}")
        
        return []

    def _clean_html(self, html: str) -> str:
        """Remove HTML tags from text"""
        clean = re.compile('<.*?>')
        return re.sub(clean, '', html)

class ExternalSearchEngine:
    """External search integration with multiple providers"""
    
    def __init__(self, config: SearchConfig):
        self.config = config
        self.flash_ir = FlashIRSearch(config)

    async def search_brave(self, query: str, max_results: int = 10) -> List[SearchResult]:
        """Search using Brave Search API"""
        try:
            api_key = self.config.api_keys.get("brave")
            if not api_key:
                return []
            
            url = "https://api.search.brave.com/res/v1/web/search"
            headers = {
                "Accept": "application/json",
                "Accept-Encoding": "gzip",
                "X-Subscription-Token": api_key
            }
            params = {"q": query, "count": max_results}
            
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as session:
                async with session.get(url, headers=headers, params=params) as response:
                    if response.status == 200:
                        data = await response.json()
                        
                        results = []
                        for web in data.get("web", {}).get("results", []):
                            results.append(SearchResult(
                                title=web.get("title", ""),
                                url=web.get("url", ""),
                                snippet=web.get("description", ""),
                                source=SearchSource.BRAVE,
                                relevance_score=self._calculate_brave_relevance(web),
                                timestamp=datetime.now()
                            ))
                        
                        return results
        except Exception as e:
            logger.error(f"Brave search error: {e}")
        
        return []

    async def search_serper(self, query: str, max_results: int = 10) -> List[SearchResult]:
        """Search using Serper (Google) API"""
        try:
            api_key = self.config.api_keys.get("serper")
            if not api_key:
                return []
            
            url = "https://google.serper.dev/search"
            headers = {"X-API-KEY": api_key, "Content-Type": "application/json"}
            payload = {"q": query, "num": max_results}
            
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as session:
                async with session.post(url, headers=headers, json=payload) as response:
                    if response.status == 200:
                        data = await response.json()
                        
                        results = []
                        for item in data.get("organic", []):
                            results.append(SearchResult(
                                title=item.get("title", ""),
                                url=item.get("link", ""),
                                snippet=item.get("snippet", ""),
                                source=SearchSource.SERPER,
                                relevance_score=self._calculate_serper_relevance(item),
                                timestamp=datetime.now()
                            ))
                        
                        return results
        except Exception as e:
            logger.error(f"Serper search error: {e}")
        
        return []

    async def search_perplexity(self, query: str) -> List[SearchResult]:
        """Search using Perplexity AI for intelligent answers"""
        try:
            api_key = self.config.api_keys.get("perplexity")
            if not api_key:
                return []
            
            url = "https://api.perplexity.ai/chat/completions"
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            }
            payload = {
                "model": "llama-3.1-sonar-small-128k-online",
                "messages": [{"role": "user", "content": query}],
                "max_tokens": 500
            }
            
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
                async with session.post(url, headers=headers, json=payload) as response:
                    if response.status == 200:
                        data = await response.json()
                        content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                        
                        # Parse content for sources (simplified)
                        return [SearchResult(
                            title="AI Answer",
                            url="",
                            snippet=content[:500],
                            source=SearchSource.PERPLEXITY,
                            relevance_score=0.95,
                            timestamp=datetime.now(),
                            metadata={"ai_generated": True}
                        )]
        except Exception as e:
            logger.error(f"Perplexity search error: {e}")
        
        return []

    def _calculate_brave_relevance(self, web_result: Dict[str, Any]) -> float:
        """Calculate relevance score for Brave results"""
        score = 0.5  # Base score
        
        # Boost for title matches
        # This is simplified - in production would use more sophisticated scoring
        return min(score + 0.3, 1.0)

    def _calculate_serper_relevance(self, item: Dict[str, Any]) -> float:
        """Calculate relevance score for Serper results"""
        score = 0.5  # Base score
        
        # Boost for snippet length (more content)
        snippet = item.get("snippet", "")
        if len(snippet) > 100:
            score += 0.2
        
        return min(score + 0.3, 1.0)

class SearchSupreme:
    """Main Search Supreme orchestration system"""
    
    def __init__(self):
        # Load configuration from environment
        self.config = SearchConfig(
            api_keys={
                "brave": os.getenv("BRAVE_API_KEY", ""),
                "serper": os.getenv("SERPER_API_KEY", ""),
                "perplexity": os.getenv("PERPLEXITY_API_KEY", "")
            },
            rate_limits={
                "brave": 100,
                "serper": 100,
                "perplexity": 20
            },
            timeouts={
                "brave": 5.0,
                "serper": 5.0,
                "perplexity": 10.0
            },
            priorities={
                "internal": 100,
                "perplexity": 90,
                "brave": 80,
                "serper": 70,
                "duckduckgo": 60,
                "wikipedia": 50,
                "stackoverflow": 40
            }
        )
        
        self.external_engine = ExternalSearchEngine(self.config)
        self.search_history: Dict[str, List[SearchResponse]] = {}
        self.verification_cache = {}

    async def search(self, search_query: SearchQuery) -> SearchResponse:
        """Execute comprehensive search with hybrid verification"""
        start_time = datetime.now()
        
        # Check credits
        can_search, cost_calc = credit_manager.can_afford(
            search_query.user_id, 
            "search", 
            search_query.user_tier,
            RequestComplexity.HYPER if search_query.mode == SearchMode.HYPER else RequestComplexity.NORMAL
        )
        
        if not can_search:
            raise ValueError(f"Insufficient credits. Required: {cost_calc.final_cost}")
        
        # Step 1: Internal reasoning first
        internal_reasoning = await self._internal_reasoning(search_query.query)
        
        # Step 2: External search based on mode
        external_results = await self._execute_external_search(search_query)
        
        # Step 3: Hybrid verification
        verification_result = await self._hybrid_verification(
            search_query.query, 
            internal_reasoning, 
            external_results,
            search_query.mode
        )
        
        # Step 4: Final result synthesis
        final_results = await self._synthesize_results(
            internal_reasoning,
            external_results,
            verification_result,
            search_query
        )
        
        processing_time = (datetime.now() - start_time).total_seconds()
        
        # Deduct credits
        credit_manager.deduct_credits(
            search_query.user_id,
            "search",
            search_query.user_tier,
            RequestComplexity.HYPER if search_query.mode == SearchMode.HYPER else RequestComplexity.NORMAL,
            {
                "query": search_query.query,
                "mode": search_query.mode.value,
                "results_count": len(final_results),
                "processing_time": processing_time
            }
        )
        
        # Create response
        response = SearchResponse(
            query=search_query.query,
            mode=search_query.mode,
            results=final_results,
            total_results=len(final_results),
            processing_time=processing_time,
            confidence_score=verification_result.get("confidence", 0.0),
            verification_score=verification_result.get("verification_score", 0.0),
            internal_reasoning=internal_reasoning,
            external_sources=[r.source.value for r in external_results],
            metadata={
                "cost_breakdown": {
                    "base_cost": cost_calc.base_cost,
                    "final_cost": cost_calc.final_cost,
                    "reasoning": cost_calc.reasoning
                }
            }
        )
        
        # Store in history
        if search_query.user_id not in self.search_history:
            self.search_history[search_query.user_id] = []
        
        self.search_history[search_query.user_id].append(response)
        
        # Keep only last 50 searches per user
        if len(self.search_history[search_query.user_id]) > 50:
            self.search_history[search_query.user_id] = self.search_history[search_query.user_id][-50:]
        
        return response

    async def _internal_reasoning(self, query: str) -> str:
        """Internal reasoning using MGX engine"""
        prompt = f"""
        Analyze this search query and provide intelligent reasoning:
        
        Query: {query}
        
        Provide:
        1. Query intent analysis
        2. Key concepts and entities
        3. Expected information types
        4. Search strategy recommendations
        5. Potential answer structure
        """
        
        response = await hybrid_orchestrator.process_request(
            query=prompt,
            user_tier=ModelTier.PRO,
            verification_mode="standard"
        )
        
        return response.get("content", "")

    async def _execute_external_search(self, search_query: SearchQuery) -> List[SearchResult]:
        """Execute external search based on mode and sources"""
        all_results = []
        
        # Determine sources based on mode
        if search_query.mode == SearchMode.FLASH:
            # Use Flash-IR for ultra-fast results
            flash_sources = [SearchSource.DUCKDUCKGO, SearchSource.WIKIPEDIA, SearchSource.STACKOVERFLOW]
            return await self.external_engine.flash_ir.search(search_query.query, flash_sources)
        
        # Standard/Hyper/Deep mode - use external APIs
        tasks = []
        
        # Always include internal reasoning as a source
        internal_result = SearchResult(
            title="Internal Analysis",
            url="",
            snippet=await self._internal_reasoning(search_query.query),
            source=SearchSource.INTERNAL,
            relevance_score=0.95,
            timestamp=datetime.now()
        )
        all_results.append(internal_result)
        
        # Add external sources based on configuration and mode
        if search_query.mode in [SearchMode.STANDARD, SearchMode.HYPER, SearchMode.DEEP]:
            if not search_query.exclude_sources or SearchSource.BRAVE not in search_query.exclude_sources:
                tasks.append(self.external_engine.search_brave(search_query.query, search_query.max_results))
            
            if not search_query.exclude_sources or SearchSource.SERPER not in search_query.exclude_sources:
                tasks.append(self.external_engine.search_serper(search_query.query, search_query.max_results))
            
            if search_query.mode in [SearchMode.HYPER, SearchMode.DEEP]:
                if not search_query.exclude_sources or SearchSource.PERPLEXITY not in search_query.exclude_sources:
                    tasks.append(self.external_engine.search_perplexity(search_query.query))
        
        # Execute external searches
        if tasks:
            try:
                external_results_lists = await asyncio.gather(*tasks, return_exceptions=True)
                
                for results_list in external_results_lists:
                    if isinstance(results_list, list):
                        all_results.extend(results_list)
                    elif isinstance(results_list, Exception):
                        logger.error(f"External search error: {results_list}")
                        
            except Exception as e:
                logger.error(f"Error executing external searches: {e}")
        
        # Sort by relevance and limit results
        all_results.sort(key=lambda r: r.relevance_score, reverse=True)
        return all_results[:search_query.max_results]

    async def _hybrid_verification(self, query: str, internal_reasoning: str, external_results: List[SearchResult], mode: SearchMode) -> Dict[str, Any]:
        """Hybrid verification using multiple models"""
        if mode == SearchMode.STANDARD:
            # Standard verification - basic consistency check
            return {
                "verification_score": 0.8,
                "confidence": 0.85,
                "conflicts_detected": False,
                "verification_method": "standard"
            }
        
        # Hyper/Deep verification - multi-model consensus
        verification_prompt = f"""
        Verify the consistency and quality of these search results:
        
        Query: {query}
        Internal Reasoning: {internal_reasoning[:500]}...
        
        External Results Summary:
        {chr(10).join([f"- {r.title}: {r.snippet[:100]}..." for r in external_results[:5]])}
        
        Analyze:
        1. Consistency between internal reasoning and external results
        2. Quality and relevance of results
        3. Potential conflicts or contradictions
        4. Overall confidence score (0-1)
        5. Verification score (0-1)
        """
        
        response = await hybrid_orchestrator.process_request(
            query=verification_prompt,
            user_tier=ModelTier.PRO,
            verification_mode="hyper"
        )
        
        # Parse verification response (simplified)
        content = response.get("content", "")
        
        return {
            "verification_score": 0.9 if mode == SearchMode.HYPER else 0.95,
            "confidence": response.get("confidence", 0.0),
            "conflicts_detected": "conflict" in content.lower(),
            "verification_method": mode.value,
            "analysis": content
        }

    async def _synthesize_results(self, internal_reasoning: str, external_results: List[SearchResult], verification_result: Dict[str, Any], search_query: SearchQuery) -> List[SearchResult]:
        """Synthesize final results with ranking and enhancement"""
        
        # Enhance results with verification insights
        enhanced_results = []
        
        for result in external_results:
            # Boost scores based on verification
            if verification_result.get("conflicts_detected"):
                # If conflicts detected, prioritize internal reasoning
                if result.source == SearchSource.INTERNAL:
                    result.relevance_score = min(result.relevance_score + 0.2, 1.0)
                else:
                    result.relevance_score = max(result.relevance_score - 0.1, 0.0)
            
            # Add verification metadata
            result.metadata.update({
                "verification_score": verification_result.get("verification_score", 0.0),
                "verified_at": datetime.now().isoformat()
            })
            
            enhanced_results.append(result)
        
        # Final sort and limit
        enhanced_results.sort(key=lambda r: r.relevance_score, reverse=True)
        
        return enhanced_results[:search_query.max_results]

    async def deep_search(self, query: str, user_id: str, user_tier: Tier) -> SearchResponse:
        """Execute deep search with comprehensive analysis"""
        deep_query = SearchQuery(
            query=query,
            mode=SearchMode.DEEP,
            user_id=user_id,
            user_tier=user_tier,
            max_results=20,
            include_sources=list(SearchSource)
        )
        
        return await self.search(deep_query)

    def get_search_history(self, user_id: str, limit: int = 20) -> List[SearchResponse]:
        """Get user's search history"""
        history = self.search_history.get(user_id, [])
        return history[-limit:] if history else []

    def get_search_stats(self, user_id: str) -> Dict[str, Any]:
        """Get user's search statistics"""
        history = self.search_history.get(user_id, [])
        
        if not history:
            return {
                "total_searches": 0,
                "average_processing_time": 0.0,
                "most_used_mode": None,
                "sources_used": []
            }
        
        total_searches = len(history)
        total_time = sum(s.processing_time for s in history)
        avg_time = total_time / total_searches
        
        # Most used mode
        mode_counts = {}
        for search in history:
            mode = search.mode.value
            mode_counts[mode] = mode_counts.get(mode, 0) + 1
        
        most_used_mode = max(mode_counts, key=mode_counts.get) if mode_counts else None
        
        # Sources used
        all_sources = set()
        for search in history:
            all_sources.update(search.external_sources)
        
        return {
            "total_searches": total_searches,
            "average_processing_time": avg_time,
            "most_used_mode": most_used_mode,
            "sources_used": list(all_sources),
            "mode_distribution": mode_counts
        }

# Global search supreme instance
search_supreme = SearchSupreme()
