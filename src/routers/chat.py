"""聊天接口模块"""

import json
import logging
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from sse_starlette.sse import EventSourceResponse

from src.config import settings\nfrom src.const import MODEL_MAPPING
from src.dependencies.auth import get_authorized_headers
from src.schemas.chat import ChatCompletionRequest, YuanBaoChatCompletionRequest
from src.services.chat.completion import create_completion_stream
from src.services.chat.conversation import create_conversation
from src.utils.chat import get_model_info, parse_messages

logger = logging.getLogger(__name__)
router = APIRouter()


def _extract_text(chunk_json: str) -> str:
    """Extract user-visible text from a converted YuanBao stream chunk."""
    try:
        chunk = json.loads(chunk_json)
        payload = chunk.get("choices", [{}])[0].get("delta", {}).get("content", "")
        if not payload:
            return ""
        try:
            event = json.loads(payload)
        except (TypeError, json.JSONDecodeError):
            return payload

        # YuanBao wraps generated text in deepSearchAgent.contents[].text.
        if event.get("type") == "deepSearchAgent":
            contents = event.get("contents") or []
            return "".join(
                item.get("text", "")
                for item in contents
                if isinstance(item, dict) and item.get("type") == "text"
            )
        # Protocol/control events (agentCapabilities, initial type markers, etc.)
        # are not assistant message text.
        return ""
    except (ValueError, TypeError, IndexError, AttributeError):
        logger.debug("Unable to parse completion chunk", exc_info=True)
        return ""



@router.get("/v1/models")
async def list_models(headers: dict = Depends(get_authorized_headers)):
    """Return the model IDs configured by this proxy in OpenAI list format."""
    return {
        "object": "list",
        "data": [
            {
                "id": model_id,
                "object": "model",
                "created": 0,
                "owned_by": "yuanbao-free-api",
            }
            for model_id in MODEL_MAPPING
        ],
    }

@router.post("/v1/chat/completions")
async def chat_completions(
    request: ChatCompletionRequest,
    headers: dict = Depends(get_authorized_headers),
):
    """OpenAI-compatible chat completion endpoint."""
    try:
        if not request.chat_id:
            request.chat_id = await create_conversation(settings.agent_id, headers)
            logger.info(f"Conversation created with chat_id: {request.chat_id}")

        prompt = parse_messages(request.messages)
        model_info = get_model_info(request.model)
        if not model_info:
            raise HTTPException(status_code=400, detail="invalid model")

        chat_request = YuanBaoChatCompletionRequest(
            agent_id=settings.agent_id,
            chat_id=request.chat_id,
            prompt=prompt,
            chat_model_id=model_info["model"],
            multimedia=request.multimedia,
            support_functions=model_info.get("support_functions"),
        )

        generator = create_completion_stream(
            chat_request, headers, request.should_remove_conversation
        )

        if request.stream:
            logger.info("Streaming chat completion for chat_id: %s", request.chat_id)
            return EventSourceResponse(generator, media_type="text/event-stream")

        logger.info("Collecting non-streaming chat completion for chat_id: %s", request.chat_id)
        text_parts = []
        async for chunk in generator:
            if chunk == "[DONE]":
                continue
            text_parts.append(_extract_text(chunk))

        content = "".join(text_parts)
        return JSONResponse(
            {
                "id": f"chatcmpl-{uuid.uuid4().hex}",
                "object": "chat.completion",
                "created": int(time.time()),
                "model": request.model,
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": content},
                        "finish_reason": "stop",
                    }
                ],
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in chat_completions: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))
