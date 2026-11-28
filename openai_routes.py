import json
import time
import uuid
from typing import Any, Literal, Optional, Union

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from agy import Agy
from shared import cleanup_temp_files, extract_text
from utils import AgyCommandError

router = APIRouter()


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant", "developer", "tool"]
    content: Optional[Union[str, list[Any]]] = None
    tool_calls: Optional[list[dict[str, Any]]] = None
    tool_call_id: Optional[str] = None


class ChatCompletionRequest(BaseModel):
    model: str
    messages: list[ChatMessage]
    stream: bool = False
    conversation_id: Optional[str] = None
    tools: Optional[list[dict[str, Any]]] = None
    tool_choice: Optional[Any] = None
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None


def _format_messages(
    messages: list[ChatMessage],
    tools: Optional[list[dict[str, Any]]] = None,
    temp_files: Optional[list[str]] = None,
) -> str:
    if len(messages) == 1 and messages[0].role == "user" and not tools:
        return extract_text(messages[0].content, temp_files)

    lines: list[str] = []
    if tools:
        lines.append(
            "You have access to the following tools. If you need to call one or more tools, "
            'reply ONLY with valid JSON: {"tool_calls": [{"name": "<tool_name>", "arguments": {<args>}}]}.\n'
            f"Tools:\n{json.dumps(tools, ensure_ascii=False)}"
        )

    for m in messages:
        text = extract_text(m.content, temp_files)
        if m.tool_calls:
            text = f"{text} [tool_calls: {json.dumps(m.tool_calls, ensure_ascii=False)}]".strip()
        prefix = f"tool ({m.tool_call_id})" if m.tool_call_id else m.role
        lines.append(f"{prefix}: {text}")

    return "\n".join(lines)


def _try_parse_tool_calls(content: str) -> Optional[list[dict[str, Any]]]:
    cleaned = content.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`").removeprefix("json").strip()

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        return None

    if not isinstance(data, dict) or not isinstance(data.get("tool_calls"), list):
        return None

    calls = []
    for tc in data["tool_calls"]:
        if not isinstance(tc, dict) or "name" not in tc:
            continue
        args = tc.get("arguments", {})
        calls.append(
            {
                "id": f"call_{uuid.uuid4().hex[:20]}",
                "type": "function",
                "function": {
                    "name": tc["name"],
                    "arguments": args if isinstance(args, str) else json.dumps(args, ensure_ascii=False),
                },
            }
        )
    return calls or None


def _stream_response(
    completion_id: str,
    created: int,
    model: str,
    content: str,
    tool_calls: Optional[list[dict[str, Any]]],
) -> StreamingResponse:
    if tool_calls:
        delta: dict[str, Any] = {
            "role": "assistant",
            "content": None,
            "tool_calls": [{"index": i, **tc} for i, tc in enumerate(tool_calls)],
        }
        finish_reason = "tool_calls"
    else:
        delta = {"role": "assistant", "content": content}
        finish_reason = "stop"

    def event_stream():
        first_chunk = {
            "id": completion_id,
            "object": "chat.completion.chunk",
            "created": created,
            "model": model,
            "choices": [{"index": 0, "delta": delta, "finish_reason": None}],
        }
        done_chunk = {
            "id": completion_id,
            "object": "chat.completion.chunk",
            "created": created,
            "model": model,
            "choices": [{"index": 0, "delta": {}, "finish_reason": finish_reason}],
        }
        yield f"data: {json.dumps(first_chunk)}\n\n"
        yield f"data: {json.dumps(done_chunk)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get("/v1/models")
def list_models() -> dict[str, Any]:
    now = int(time.time())
    return {
        "object": "list",
        "data": [
            {"id": m, "object": "model", "created": now, "owned_by": "agy"}
            for m in Agy().list_models()
        ],
    }


@router.post("/v1/chat/completions")
def chat_completions(req: ChatCompletionRequest) -> Any:
    temp_files: list[str] = []
    try:
        prompt = _format_messages(req.messages, req.tools, temp_files)
        agy = Agy(model=req.model)
        output = (
            agy.continue_conversation(prompt, conversation_id=req.conversation_id)
            if req.conversation_id
            else agy.print(prompt)
        )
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
    tool_calls = _try_parse_tool_calls(content) if req.tools else None
    completion_id = f"chatcmpl-{uuid.uuid4().hex[:24]}"
    created = int(time.time())

    if req.stream:
        return _stream_response(completion_id, created, req.model, content, tool_calls)

    message: dict[str, Any] = (
        {"role": "assistant", "content": None, "tool_calls": tool_calls}
        if tool_calls
        else {"role": "assistant", "content": content}
    )
    return {
        "id": completion_id,
        "object": "chat.completion",
        "created": created,
        "model": req.model,
        "choices": [
            {
                "index": 0,
                "message": message,
                "finish_reason": "tool_calls" if tool_calls else "stop",
            }
        ],
        "usage": {
            "prompt_tokens": max(1, len(prompt) // 4),
            "completion_tokens": max(1, len(content) // 4),
            "total_tokens": max(1, len(prompt) // 4) + max(1, len(content) // 4),
        },
    }
