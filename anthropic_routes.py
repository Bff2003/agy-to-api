import json
import uuid
from typing import Any, Literal, Optional, Union

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from agy import Agy
from shared import cleanup_temp_files, extract_text, parse_tool_calls
from utils import AgyCommandError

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


def _build_content_blocks(content: str, tool_calls: Optional[list[dict[str, Any]]]) -> tuple[list[dict[str, Any]], str]:
    if tool_calls:
        blocks = [
            {"type": "tool_use", "id": tc["id"], "name": tc["name"], "input": tc["arguments"]}
            for tc in tool_calls
        ]
        return blocks, "tool_use"
    return [{"type": "text", "text": content}], "end_turn"


def _stream_anthropic(msg_id: str, model: str, blocks: list[dict[str, Any]], stop_reason: str) -> StreamingResponse:
    events: list[tuple[str, dict[str, Any]]] = [
        ("message_start", {"type": "message_start", "message": {"id": msg_id, "type": "message", "role": "assistant", "model": model, "content": [], "stop_reason": None, "usage": {"input_tokens": 0, "output_tokens": 0}}}),
    ]
    for i, block in enumerate(blocks):
        if block["type"] == "tool_use":
            events.append(("content_block_start", {"type": "content_block_start", "index": i, "content_block": {"type": "tool_use", "id": block["id"], "name": block["name"], "input": {}}}))
            events.append(("content_block_delta", {"type": "content_block_delta", "index": i, "delta": {"type": "input_json_delta", "partial_json": json.dumps(block["input"], ensure_ascii=False)}}))
        else:
            events.append(("content_block_start", {"type": "content_block_start", "index": i, "content_block": {"type": "text", "text": ""}}))
            events.append(("content_block_delta", {"type": "content_block_delta", "index": i, "delta": {"type": "text_delta", "text": block["text"]}}))
        events.append(("content_block_stop", {"type": "content_block_stop", "index": i}))

    events.append(("message_delta", {"type": "message_delta", "delta": {"stop_reason": stop_reason, "stop_sequence": None}, "usage": {"output_tokens": 0}}))
    events.append(("message_stop", {"type": "message_stop"}))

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
        lines: list[str] = []
        if req.tools:
            lines.append(
                'You have access to tools. If you need to call one, reply ONLY with valid JSON: '
                '{"tool_calls": [{"name": "<tool_name>", "arguments": {<args>}}]}.\n'
                f"Tools:\n{json.dumps(req.tools, ensure_ascii=False)}"
            )
        if req.system:
            lines.append(f"system: {extract_text(req.system, temp_files)}")
        lines.extend(f"{m.role}: {extract_text(m.content, temp_files)}" for m in req.messages)
        prompt = "\n".join(lines)
        output = Agy(model=req.model).print(prompt)
    except TimeoutError as e:
        raise HTTPException(status_code=504, detail=str(e)) from e
    except AgyCommandError as e:
        status = 400 if "invalid model" in str(e).lower() else 500
        raise HTTPException(status_code=status, detail=str(e)) from e
    finally:
        cleanup_temp_files(temp_files)

    if output is None:
        raise HTTPException(status_code=500, detail="agy returned empty output")

    content = output.strip() if isinstance(output, str) else json.dumps(output)
    tool_calls = parse_tool_calls(content) if req.tools else None
    blocks, stop_reason = _build_content_blocks(content, tool_calls)
    msg_id = f"msg_{uuid.uuid4().hex[:24]}"

    if req.stream:
        return _stream_anthropic(msg_id, req.model, blocks, stop_reason)

    return {
        "id": msg_id,
        "type": "message",
        "role": "assistant",
        "model": req.model,
        "content": blocks,
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {
            "input_tokens": max(1, len(prompt) // 4),
            "output_tokens": max(1, len(content) // 4),
        },
    }
