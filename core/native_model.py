"""
Native Model - LLaMA 3.3 Lemotron (Primary Intelligence)
Self-hosted, open-source, primary reasoning and synthesis engine
"""
import os
import asyncio
import json
import logging
from typing import Dict, List, Optional, Any, Union
from datetime import datetime
from pydantic import BaseModel, Field
from enum import Enum
import httpx

logger = logging.getLogger(__name__)

class NativeModelConfig(BaseModel):
    model_name: str = "llama-3.3-lemotron"
    context_length: int = 128000
    max_tokens: int = 4096
    temperature: float = 0.7
    top_p: float = 0.9
    endpoint_url: str = "http://localhost:8080/completion"
    api_key: Optional[str] = None
    timeout: float = 30.0

class NativeMessage(BaseModel):
    role: str
    content: str
    timestamp: Optional[datetime] = None

class NativeRequest(BaseModel):
    messages: List[NativeMessage]
    max_tokens: Optional[int] = None
    temperature: Optional[float] = None
    top_p: Optional[float] = None
    stream: bool = False
    response_format: Optional[Dict[str, Any]] = None

class NativeResponse(BaseModel):
    content: str
    model: str
    usage: Dict[str, int]
    finish_reason: str
    processing_time: float
    confidence: Optional[float] = None

class NativeSynthesisMode(str, Enum):
    STANDARD = "standard"
    STRUCTURED = "structured"
    CANVAS = "canvas"
    ANALYSIS = "analysis"
    REASONING = "reasoning"

class NativeModel:
    """Native LLaMA 3.3 Lemotron - Primary Intelligence Engine"""
    
    def __init__(self):
        self.config = NativeModelConfig()
        self.endpoint_url = os.getenv("NATIVE_MODEL_ENDPOINT", self.config.endpoint_url)
        self.api_key = os.getenv("NATIVE_MODEL_API_KEY")
        self.is_available = False
        self.last_health_check = None
        self.usage_stats = {
            "total_requests": 0,
            "successful_requests": 0,
            "failed_requests": 0,
            "average_response_time": 0.0,
            "total_tokens": 0
        }
        
        # Initialize health check
        self._health_check_scheduled = False

    async def _health_check(self):
        """Check if native model is available"""
        try:
            if self.endpoint_url.startswith("http"):
                async with httpx.AsyncClient(timeout=5.0) as client:
                    response = await client.get(f"{self.endpoint_url}/health")
                    self.is_available = response.status_code == 200
            else:
                # For local/ollama, check differently
                self.is_available = True
        except Exception as e:
            logger.warning(f"Native model health check failed: {e}")
            self.is_available = False
        
        self.last_health_check = datetime.now()
        logger.info(f"Native model availability: {self.is_available}")

    async def generate(
        self,
        messages: List[Dict[str, str]],
        synthesis_mode: NativeSynthesisMode = NativeSynthesisMode.STANDARD,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
        **kwargs
    ) -> NativeResponse:
        """Generate response using native model"""
        if not self.is_available:
            # Fallback response
            return NativeResponse(
                content=self._fallback_response(messages, synthesis_mode),
                model=self.config.model_name,
                usage={"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
                finish_reason="fallback",
                processing_time=0.1,
                confidence=0.5
            )
        
        start_time = datetime.now()
        
        try:
            # Prepare request
            native_messages = [NativeMessage(**msg) for msg in messages]
            
            request = NativeRequest(
                messages=native_messages,
                max_tokens=max_tokens or self.config.max_tokens,
                temperature=temperature or self.config.temperature,
                top_p=self.config.top_p,
                **kwargs
            )
            
            # Add synthesis mode instructions
            synthesis_instructions = self._get_synthesis_instructions(synthesis_mode)
            if synthesis_instructions:
                request.messages.insert(0, NativeMessage(
                    role="system",
                    content=synthesis_instructions
                ))
            
            # Call native model
            response = await self._call_native_model(request)
            
            processing_time = (datetime.now() - start_time).total_seconds()
            
            # Update stats
            self.usage_stats["total_requests"] += 1
            self.usage_stats["successful_requests"] += 1
            self.usage_stats["total_tokens"] += response.usage.get("total_tokens", 0)
            
            # Update average response time
            total_time = self.usage_stats["average_response_time"] * (self.usage_stats["successful_requests"] - 1)
            self.usage_stats["average_response_time"] = (total_time + processing_time) / self.usage_stats["successful_requests"]
            
            response.processing_time = processing_time
            return response
            
        except Exception as e:
            logger.error(f"Native model generation failed: {e}")
            self.usage_stats["failed_requests"] += 1
            
            # Fallback response
            return NativeResponse(
                content=self._fallback_response(messages, synthesis_mode),
                model=self.config.model_name,
                usage={"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
                finish_reason="error",
                processing_time=(datetime.now() - start_time).total_seconds(),
                confidence=0.3
            )

    async def _call_native_model(self, request: NativeRequest) -> NativeResponse:
        """Call the native model endpoint"""
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        
        payload = {
            "model": self.config.model_name,
            "messages": [{"role": msg.role, "content": msg.content} for msg in request.messages],
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
            "top_p": request.top_p,
            "stream": request.stream
        }
        
        if self.endpoint_url.startswith("http"):
            # HTTP endpoint
            async with httpx.AsyncClient(timeout=self.config.timeout) as client:
                response = await client.post(
                    self.endpoint_url,
                    headers=headers,
                    json=payload
                )
                
                if response.status_code == 200:
                    data = response.json()
                    return NativeResponse(
                        content=data.get("choices", [{}])[0].get("message", {}).get("content", ""),
                        model=data.get("model", self.config.model_name),
                        usage=data.get("usage", {}),
                        finish_reason=data.get("choices", [{}])[0].get("finish_reason", "stop"),
                        processing_time=0.0
                    )
                else:
                    raise Exception(f"HTTP error {response.status_code}: {response.text}")
        else:
            # Ollama or local endpoint
            async with httpx.AsyncClient(timeout=self.config.timeout) as client:
                response = await client.post(
                    f"{self.endpoint_url}/api/generate",
                    headers=headers,
                    json=payload
                )
                
                if response.status_code == 200:
                    data = response.json()
                    return NativeResponse(
                        content=data.get("response", ""),
                        model=data.get("model", self.config.model_name),
                        usage={"prompt_tokens": 0, "completion_tokens": len(data.get("response", "")), "total_tokens": len(data.get("response", ""))},
                        finish_reason="stop",
                        processing_time=0.0
                    )
                else:
                    raise Exception(f"Ollama error {response.status_code}: {response.text}")

    def _get_synthesis_instructions(self, mode: NativeSynthesisMode) -> str:
        """Get synthesis instructions based on mode"""
        instructions = {
            NativeSynthesisMode.STANDARD: """
            You are the NATIVE intelligence engine for SarkarGPT. 
            Provide clear, accurate, and helpful responses.
            Structure your answers logically with proper formatting.
            """,
            
            NativeSynthesisMode.STRUCTURED: """
            You are the NATIVE intelligence engine for SarkarGPT.
            Provide highly structured responses with:
            - Clear headings (##, ###)
            - Bullet points and numbered lists
            - Tables when appropriate
            - Code blocks for technical content
            - Emojis for visual clarity
            """,
            
            NativeSynthesisMode.CANVAS: """
            You are the NATIVE intelligence engine for SarkarGPT Canvas Renderer.
            Format your response as structured blocks for canvas rendering:
            
            Use these block types:
            HEADING: ## Title
            PARAGRAPH: Regular text content
            TABLE: | Header1 | Header2 |
            CODE: ```language
            CHART: [CHART] type:bar data:[1,2,3]
            MEDIA: [MEDIA] type:image url:...
            
            Ensure proper block separation and formatting.
            """,
            
            NativeSynthesisMode.ANALYSIS: """
            You are the NATIVE intelligence engine for SarkarGPT Analysis.
            Provide in-depth analytical responses with:
            - Detailed explanations
            - Evidence-based reasoning
            - Multiple perspectives
            - Confidence indicators
            - Source attribution when relevant
            """,
            
            NativeSynthesisMode.REASONING: """
            You are the NATIVE intelligence engine for SarkarGPT Reasoning.
            Show your reasoning process:
            - Break down complex problems
            - Explain logical steps
            - Consider alternatives
            - Provide justification for conclusions
            - Include confidence levels
            """
        }
        
        return instructions.get(mode, instructions[NativeSynthesisMode.STANDARD])

    def _fallback_response(self, messages: List[Dict[str, str]], mode: NativeSynthesisMode) -> str:
        """Generate fallback response when native model is unavailable"""
        last_message = messages[-1].get("content", "") if messages else ""
        
        fallback_responses = {
            NativeSynthesisMode.STANDARD: f"I'm processing your request about: {last_message[:100]}... The native intelligence engine is currently unavailable, but I'm working to provide you with the best possible response.",
            
            NativeSynthesisMode.STRUCTURED: f"""
            ## Response Processing
            
            **Query:** {last_message[:100]}...
            
            **Status:** Native model temporarily unavailable
            
            **Action:** Using fallback response system
            
            ---
            
            I'm working to process your request with alternative methods.
            """,
            
            NativeSynthesisMode.CANVAS: f"""
            HEADING: System Processing
            
            PARAGRAPH: Processing query: {last_message[:100]}...
            
            TABLE: | Status | Native Model | Fallback |
            |---|---|---|
            | Active | ❌ | ✅ |
            
            PARAGRAPH: Using alternative processing methods.
            """,
            
            NativeSynthesisMode.ANALYSIS: f"""
            ## Analysis Request Received
            
            **Input:** {last_message[:100]}...
            
            **Current System Status:**
            - Native Model: Offline
            - Processing Mode: Fallback
            - Confidence: Reduced
            
            **Analysis:** The system is operating in degraded mode but will attempt to provide useful information.
            """,
            
            NativeSynthesisMode.REASONING: f"""
            ## Reasoning Process
            
            **Input Analysis:** {last_message[:100]}...
            
            **System State:**
            1. Native model unavailable
            2. Engaging fallback protocols
            3. Maintaining response capability
            
            **Conclusion:** System will provide best-effort response under current constraints.
            """
        }
        
        return fallback_responses.get(mode, fallback_responses[NativeSynthesisMode.STANDARD])

    async def synthesize_multi_model(
        self,
        model_responses: List[Dict[str, Any]],
        original_query: str,
        synthesis_mode: NativeSynthesisMode = NativeSynthesisMode.STRUCTURED
    ) -> NativeResponse:
        """Synthesize responses from multiple external models"""
        if not model_responses:
            return await self.generate(
                [{"role": "user", "content": original_query}],
                synthesis_mode
            )
        
        # Prepare synthesis prompt
        synthesis_prompt = f"""
        Synthesize the following model responses to the user query: "{original_query}"
        
        Model Responses:
        {json.dumps(model_responses, indent=2)}
        
        Provide a comprehensive, accurate synthesis that:
        1. Resolves conflicts between models
        2. Highlights consensus points
        3. Presents the most reliable information
        4. Maintains clarity and structure
        5. Includes confidence assessment
        """
        
        synthesis_messages = [
            {"role": "system", "content": self._get_synthesis_instructions(synthesis_mode)},
            {"role": "user", "content": synthesis_prompt}
        ]
        
        return await self.generate(synthesis_messages, synthesis_mode)

    def get_usage_stats(self) -> Dict[str, Any]:
        """Get usage statistics"""
        return self.usage_stats.copy()

    def is_healthy(self) -> bool:
        """Check if model is healthy"""
        return self.is_available

    async def force_health_check(self):
        """Force a health check"""
        if not self._health_check_scheduled:
            self._health_check_scheduled = True
            await self._health_check()

# Global native model instance
native_model = NativeModel()
