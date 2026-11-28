import base64
import os
import tempfile
from typing import Any, Optional, Union


def extract_text(
    content: Optional[Union[str, list[Any]]],
    temp_files: Optional[list[str]] = None,
) -> str:
    """Extract text from string or multimodal content blocks, saving base64 images to temp files."""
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


def cleanup_temp_files(temp_files: list[str]) -> None:
    """Delete temporary image files created during request processing."""
    for path in temp_files:
        try:
            os.unlink(path)
        except OSError:
            pass
