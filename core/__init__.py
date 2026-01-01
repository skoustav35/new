"""
Core Intelligence Layer - SarkarGPT Phase-2
Contains OpenRouter client, Native model, IR engine, memory, and canvas renderer
"""

from .openrouter_client import (
    OpenRouterClient,
    OpenRouterModel,
    ModelConfig,
    openrouter_client
)

from .native_model import (
    NativeModel,
    NativeSynthesisMode,
    NativeResponse,
    native_model
)

from .ir_engine import (
    IREngine,
    IRMode,
    IRRequest,
    IRResponse,
    ConfidenceScore,
    ir_engine
)

from .memory_engine import (
    MemoryEngine,
    MemoryType,
    MemoryItem,
    MemoryQuery,
    MemoryResponse,
    memory_engine
)

from .canvas_renderer import (
    CanvasRenderer,
    CanvasPage,
    CanvasBlock,
    BlockType,
    AnimationType,
    canvas_renderer
)

from .model_registry_v2 import (
    smart_model_registry,
    ModelEntry,
    LogicalAlias,
    APIKeyEntry,
    ModelCapability,
    ProviderType,
    LatencyClass,
    ModelStatus
)

# Legacy imports for compatibility
from .model_registry import (
    ModelRegistry,
    ModelProvider, 
    TaskType, 
    ModelTier, 
    ModelConfig,
    model_registry
)

from .hybrid_orchestrator import (
    HybridOrchestrator,
    FieldDetector,
    ConflictResolver,
    FieldType,
    ModelResponse,
    VerificationResult,
    hybrid_orchestrator
)

__all__ = [
    # Phase-2 Core Components
    "OpenRouterClient",
    "OpenRouterModel",
    "ModelConfig",
    "openrouter_client",
    "NativeModel",
    "NativeSynthesisMode",
    "NativeResponse",
    "native_model",
    "IREngine",
    "IRMode",
    "IRRequest",
    "IRResponse",
    "ConfidenceScore",
    "ir_engine",
    "MemoryEngine",
    "MemoryType",
    "MemoryItem",
    "MemoryQuery",
    "MemoryResponse",
    "memory_engine",
    "CanvasRenderer",
    "CanvasPage",
    "CanvasBlock",
    "BlockType",
    "AnimationType",
    "canvas_renderer",
    # Legacy Components
    "ModelRegistry",
    "ModelProvider", 
    "TaskType",
    "ModelTier",
    "model_registry",
    "HybridOrchestrator",
    "FieldDetector",
    "ConflictResolver", 
    "FieldType",
    "ModelResponse",
    "VerificationResult",
    "hybrid_orchestrator"
]
