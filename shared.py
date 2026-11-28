import base64
import json
import os
import tempfile
import uuid
from typing import Any, Optional, Union


def _save_base64_image(b64_data: str, media_type: str, temp_files: list[str]) -> str:
    ext = media_type.split("/")[-1].split("+")[0] or "png"
    with tempfile.NamedTemporaryFile(delete=False, suffix=f".{ext}") as tmp:
        tmp.write(base64.b64decode(b64_data))
        temp_files.append(tmp.name)
    return f"[Read image file at: {tmp.name}]"


def extract_text(
    content: Optional[Union[str, list[Any]]],
    temp_files: Optional[list[str]] = None,
) -> str:
    """Extract text from string or multimodal/tool content blocks (OpenAI & Anthropic)."""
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
                parts.append(_save_base64_image(b64_data, header, temp_files))
        elif ptype == "image" and temp_files is not None:
            src = p.get("source") or {}
            if src.get("type") == "base64" and src.get("data"):
                parts.append(_save_base64_image(src["data"], src.get("media_type", "image/png"), temp_files))
        elif ptype == "tool_use":
            parts.append(f"[tool_use {p.get('id', '')}: {p.get('name')}({json.dumps(p.get('input', {}), ensure_ascii=False)})]")
        elif ptype == "tool_result":
            inner = extract_text(p.get("content"), temp_files)
            parts.append(f"[tool_result {p.get('tool_use_id', '')}: {inner}]")
    return "\n".join(parts)


def parse_tool_calls(content: str) -> Optional[list[dict[str, Any]]]:
    """Parse {"tool_calls": [{"name": ..., "arguments": ...}]} from model output."""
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
                "name": tc["name"],
                "arguments": args if isinstance(args, dict) else json.loads(args) if isinstance(args, str) else {},
            }
        )
    return calls or None


def cleanup_temp_files(temp_files: list[str]) -> None:
    """Delete temporary image files created during request processing."""
    for path in temp_files:
        try:
            os.unlink(path)
        except OSError:
            pass
