import base64
import json
import os
import tempfile
import time
import uuid
from typing import Any, Literal, Optional, Union

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from agy import Agy

app = FastAPI(title="Agy OpenAI-Compatible API")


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


def _extract_text(
    content: Optional[Union[str, list[Any]]],
    temp_files: Optional[list[str]] = None,
) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content

    parts: list[str] = []
    for p in content:
        if not isinstance(p, dict):
            continue
        ptype = p.get("type")
        if ptype == "text":
            parts.append(p.get("text", ""))
        elif ptype == "image_url" and temp_files is not None:
            url = (p.get("image_url") or {}).get("url", "")
            if url.startswith("data:image/") and ";base64," in url:
                header, b64_data = url.split(";base64,", 1)
                ext = header.split("/")[-1].split("+")[0] or "png"
                with tempfile.NamedTemporaryFile(delete=False, suffix=f".{ext}") as tmp:
                    tmp.write(base64.b64decode(b64_data))
                    temp_files.append(tmp.name)
                parts.append(f"[Read image file at: {tmp.name}]")
    return "\n".join(parts)


def _format_messages(
    messages: list[ChatMessage],
    tools: Optional[list[dict[str, Any]]] = None,
    temp_files: Optional[list[str]] = None,
) -> str:
    lines: list[str] = []
    if tools:
        lines.append(
            "You have access to the following tools. If you need to call one or more tools, "
            'reply ONLY with valid JSON in this exact format: '
            '{"tool_calls": [{"name": "<tool_name>", "arguments": {<args>}}]}.\n'
            f"Tools:\n{json.dumps(tools, ensure_ascii=False)}"
        )

    if len(messages) == 1 and messages[0].role == "user" and not tools:
        return _extract_text(messages[0].content, temp_files)

    for m in messages:
        text = _extract_text(m.content, temp_files)
        if m.tool_calls:
            text = f"{text} [tool_calls: {json.dumps(m.tool_calls, ensure_ascii=False)}]".strip()
        if m.tool_call_id:
            lines.append(f"tool ({m.tool_call_id}): {text}")
        else:
            lines.append(f"{m.role}: {text}")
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

    parsed: list[dict[str, Any]] = []
    for tc in data["tool_calls"]:
        if not isinstance(tc, dict) or "name" not in tc:
            continue
        args = tc.get("arguments", {})
        parsed.append(
            {
                "id": f"call_{uuid.uuid4().hex[:20]}",
                "type": "function",
                "function": {
                    "name": tc["name"],
                    "arguments": args if isinstance(args, str) else json.dumps(args, ensure_ascii=False),
                },
            }
        )
    return parsed or None


@app.get("/v1/models")
def list_models() -> dict[str, Any]:
    models = Agy().list_models()
    now = int(time.time())
    return {
        "object": "list",
        "data": [
            {
                "id": m,
                "object": "model",
                "created": now,
                "owned_by": "agy",
            }
            for m in models
        ],
    }


@app.post("/v1/chat/completions")
def chat_completions(req: ChatCompletionRequest) -> Any:
    temp_files: list[str] = []
    try:
        prompt = _format_messages(req.messages, req.tools, temp_files)
        agy = Agy(model=req.model)
        if req.conversation_id:
            output = agy.continue_conversation(prompt, conversation_id=req.conversation_id)
        else:
            output = agy.print(prompt)
    finally:
        for path in temp_files:
            try:
                os.unlink(path)
            except OSError:
                pass

    if output is None:
        raise HTTPException(status_code=500, detail="agy command failed")

    content = output.strip() if isinstance(output, str) else json.dumps(output)
    tool_calls = _try_parse_tool_calls(content) if req.tools else None
    completion_id = f"chatcmpl-{uuid.uuid4().hex[:24]}"
    created = int(time.time())

    if req.stream:
        def event_stream():
            if tool_calls:
                delta: dict[str, Any] = {"role": "assistant", "content": None, "tool_calls": [
                    {"index": i, **tc} for i, tc in enumerate(tool_calls)
                ]}
                finish_reason = "tool_calls"
            else:
                delta = {"role": "assistant", "content": content}
                finish_reason = "stop"

            chunk = {
                "id": completion_id,
                "object": "chat.completion.chunk",
                "created": created,
                "model": req.model,
                "choices": [{"index": 0, "delta": delta, "finish_reason": None}],
            }
            yield f"data: {json.dumps(chunk)}\n\n"

            done_chunk = {
                "id": completion_id,
                "object": "chat.completion.chunk",
                "created": created,
                "model": req.model,
                "choices": [{"index": 0, "delta": {}, "finish_reason": finish_reason}],
            }
            yield f"data: {json.dumps(done_chunk)}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    if tool_calls:
        message: dict[str, Any] = {"role": "assistant", "content": None, "tool_calls": tool_calls}
        finish_reason = "tool_calls"
    else:
        message = {"role": "assistant", "content": content}
        finish_reason = "stop"

    return {
        "id": completion_id,
        "object": "chat.completion",
        "created": created,
        "model": req.model,
        "choices": [
            {
                "index": 0,
                "message": message,
                "finish_reason": finish_reason,
            }
        ],
        "usage": {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
        },
    }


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


@app.post("/v1/messages")
def anthropic_messages(req: AnthropicMessagesRequest) -> Any:
    temp_files: list[str] = []
    try:
        lines: list[str] = []
        if req.system:
            lines.append(f"system: {_extract_text(req.system, temp_files)}")
        for m in req.messages:
            lines.append(f"{m.role}: {_extract_text(m.content, temp_files)}")
        prompt = "\n".join(lines)

        output = Agy(model=req.model).print(prompt)
    finally:
        for path in temp_files:
            try:
                os.unlink(path)
            except OSError:
                pass

    if output is None:
        raise HTTPException(status_code=500, detail="agy command failed")

    content = output.strip() if isinstance(output, str) else json.dumps(output)
    msg_id = f"msg_{uuid.uuid4().hex[:24]}"

    if req.stream:
        def anthropic_stream():
            yield f"event: message_start\ndata: {json.dumps({'type': 'message_start', 'message': {'id': msg_id, 'type': 'message', 'role': 'assistant', 'model': req.model, 'content': [], 'stop_reason': None, 'usage': {'input_tokens': 0, 'output_tokens': 0}}})}\n\n"
            yield f"event: content_block_start\ndata: {json.dumps({'type': 'content_block_start', 'index': 0, 'content_block': {'type': 'text', 'text': ''}})}\n\n"
            yield f"event: content_block_delta\ndata: {json.dumps({'type': 'content_block_delta', 'index': 0, 'delta': {'type': 'text_delta', 'text': content}})}\n\n"
            yield f"event: content_block_stop\ndata: {json.dumps({'type': 'content_block_stop', 'index': 0})}\n\n"
            yield f"event: message_delta\ndata: {json.dumps({'type': 'message_delta', 'delta': {'stop_reason': 'end_turn', 'stop_sequence': None}, 'usage': {'output_tokens': 0}})}\n\n"
            yield f"event: message_stop\ndata: {json.dumps({'type': 'message_stop'})}\n\n"

        return StreamingResponse(anthropic_stream(), media_type="text/event-stream")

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


@app.api_route("/api/hello", methods=["GET", "HEAD"])
def healthcheck() -> dict[str, bool]:
    return {"ok": True}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
