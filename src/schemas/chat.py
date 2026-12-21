"""聊天相关数据模型模块"""

from typing import Any, List, Optional

from pydantic import BaseModel, Field, field_validator

from src.const import MODEL_MAPPING
from src.schemas.common import Media


class Message(BaseModel):
    """OpenAI-compatible message; content may be text or content-part arrays."""

    role: str
    content: Any = ""


class ChatCompletionRequest(BaseModel):
    """聊天完成请求模型"""

    messages: List[Message]
    model: str
    chat_id: Optional[str] = None
    should_remove_conversation: bool = False
    multimedia: List[Media] = Field(default_factory=list)
    stream: bool = False

    @field_validator("messages")
    @classmethod
    def check_messages_not_empty(cls, value):
        if not value:
            raise ValueError("messages cannot be an empty list")
        return value

    @field_validator("model")
    @classmethod
    def validate_model(cls, value):
        normalized = value.lower()
        if normalized not in MODEL_MAPPING:
            raise ValueError(f"model must be one of {list(MODEL_MAPPING.keys())}")
        return normalized


class YuanBaoChatCompletionRequest(BaseModel):
    """腾讯元宝聊天完成请求模型"""

    agent_id: str
    chat_id: str
    prompt: str
    chat_model_id: str
    multimedia: List[Media] = Field(default_factory=list)
    support_functions: Optional[List[str]] = None


class ChoiceDelta(BaseModel):
    """选择增量模型"""

    role: str = "assistant"
    content: str = ""


class Choice(BaseModel):
    """选择模型"""

    index: int = 0
    delta: ChoiceDelta
    finish_reason: Optional[str] = None


class ChatCompletionChunk(BaseModel):
    """聊天数据块模型"""

    id: str = ""
    object: str = "chat.completion.chunk"
    created: int
    model: str
    choices: list[Choice]
