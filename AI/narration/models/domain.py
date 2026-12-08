"""Provider-neutral request/response and encoder values."""
from dataclasses import dataclass
from typing import Any

@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    parameters: dict[str, Any]

@dataclass(frozen=True)
class ToolCall:
    call_id: str
    name: str
    arguments_json: str

@dataclass(frozen=True)
class ChatMessage:
    role: str
    content: str
    tool_call_id: str | None = None
    tool_calls: tuple[ToolCall, ...] = ()

@dataclass(frozen=True)
class ChatRequest:
    messages: tuple[ChatMessage, ...]
    tools: tuple[ToolDefinition, ...] = ()
    tool_choice: str = 'auto'

@dataclass(frozen=True)
class ChatResponse:
    content: str
    finish_reason: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    tool_calls: tuple[ToolCall, ...] = ()

@dataclass(frozen=True)
class Embedding:
    model_id: str
    values: tuple[float, ...]
