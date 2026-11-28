import json
import uuid
from typing import Any, Literal, Optional, Union

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from agy import Agy
from shared import cleanup_temp_files, extract_text

router = APIRouter()


class AnthropicMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: Union[str, list[Any]]


class AnthropicMessagesRequest(BaseModel):
    model: str
    messages: list[AnthropicMessage]
    max_tokens: Optional[int] = 4096
    system: Optional[Union[str, list[Any]]] = None
    stream: bool = False
    tools: Optional[list[dict[str, Any]]] = None


def _stream_anthropic(msg_id: str, model: str, content: str) -> StreamingResponse:
    events = [
        ("message_start", {"type": "message_start", "message": {"id": msg_id, "type": "message", "role": "assistant", "model": model, "content": [], "stop_reason": None, "usage": {"input_tokens": 0, "output_tokens": 0}}}),
        ("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}),
        ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": content}}),
        ("content_block_stop", {"type": "content_block_stop", "index": 0}),
        ("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None}, "usage": {"output_tokens": 0}}),
        ("message_stop", {"type": "message_stop"}),
    ]

    def event_stream():
        for name, payload in events:
            yield f"event: {name}\ndata: {json.dumps(payload)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.api_route("/api/hello", methods=["GET", "HEAD"])
def healthcheck() -> dict[str, bool]:
    return {"ok": True}


@router.post("/v1/messages")
def anthropic_messages(req: AnthropicMessagesRequest) -> Any:
    temp_files: list[str] = []
    try:
        lines = [f"system: {extract_text(req.system, temp_files)}"] if req.system else []
        lines.extend(f"{m.role}: {extract_text(m.content, temp_files)}" for m in req.messages)
        output = Agy(model=req.model).print("\n".join(lines))
    finally:
        cleanup_temp_files(temp_files)

    if output is None:
        raise HTTPException(status_code=500, detail="agy command failed")

    content = output.strip() if isinstance(output, str) else json.dumps(output)
    msg_id = f"msg_{uuid.uuid4().hex[:24]}"

    if req.stream:
        return _stream_anthropic(msg_id, req.model, content)

    return {
        "id": msg_id,
        "type": "message",
        "role": "assistant",
        "model": req.model,
        "content": [{"type": "text", "text": content}],
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {"input_tokens": 0, "output_tokens": 0},
    }
