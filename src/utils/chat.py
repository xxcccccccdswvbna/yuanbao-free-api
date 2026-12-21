"""聊天相关工具函数模块"""

import json
import time
from typing import Any, AsyncGenerator, Dict, List, Optional

import httpx

from src.const import MODEL_MAPPING
from src.schemas.chat import ChatCompletionChunk, Choice, ChoiceDelta, Message


def get_model_info(model_name: str) -> Optional[Dict]:
    """获取模型映射信息。"""
    return MODEL_MAPPING.get(model_name.lower(), None)


def _message_text(content: Any) -> str:
    """Normalize OpenAI string or content-part array into plain text.

    Image/audio parts are intentionally not converted into fabricated text. Image
    payloads must use this project's explicit multimedia field.
    """
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict):
                part_type = part.get("type")
                if part_type in ("text", "input_text"):
                    text = part.get("text")
                    if isinstance(text, str):
                        parts.append(text)
        return "\n".join(part for part in parts if part)
    if isinstance(content, (int, float, bool)):
        return str(content)
    raise ValueError("message content must be a string or an array of text parts")


def parse_messages(messages: List[Message]) -> str:
    """Convert the complete OpenAI message history into a role-labelled prompt.

    YuanBao accepts a prompt rather than OpenAI's structured messages, so roles
    are preserved explicitly in the prompt instead of being silently discarded.
    """
    lines = []
    for message in messages:
        role = (message.role or "user").strip().lower()
        if role not in {"system", "developer", "user", "assistant", "tool"}:
            role = "user"
        content = _message_text(message.content).strip()
        if not content:
            continue
        lines.append(f"[{role}]\n{content}")
    if not lines:
        raise ValueError("messages contain no usable text")
    return "\n\n".join(lines)


async def process_response_stream(response: httpx.Response, model_id: str) -> AsyncGenerator[str, None]:
    """将腾讯元宝响应流转换为 OpenAI SSE 格式。"""

    def _create_chunk(content: str, finish_reason: Optional[str] = None) -> str:
        choice_delta = ChoiceDelta(content=content)
        choice = Choice(delta=choice_delta, finish_reason=finish_reason)
        chunk = ChatCompletionChunk(created=int(time.time()), model=model_id, choices=[choice])
        return chunk.model_dump_json(exclude_unset=True)

    start_word = "data: "
    finish_reason = "stop"
    async for line in response.aiter_lines():
        if not line or not line.startswith(start_word):
            continue
        data: str = line[len(start_word) :]
        if data == "[DONE]":
            yield _create_chunk("", finish_reason)
            yield "[DONE]"
            break
        if not data.startswith("{"):
            continue
        chunk_data: Dict = json.loads(data)
        if chunk_data.get("stopReason"):
            finish_reason = chunk_data["stopReason"]
        yield _create_chunk(json.dumps(chunk_data, ensure_ascii=False))
