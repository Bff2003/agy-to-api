# agy-to-api

> *Note: This project was built with AI assistance.*

Python wrapper for the `agy` CLI with a local OpenAI & Anthropic compatible API (works with VS Code, Claude Code, and any OpenAI/Anthropic client).

## Files

- `agy.py` — `Agy` class (Python wrapper around the `agy` CLI).
- `api.py` — FastAPI entry point combining OpenAI and Anthropic routes.
- `openai_routes.py` — OpenAI-compatible endpoints (`/v1/models`, `/v1/chat/completions`).
- `anthropic_routes.py` — Anthropic-compatible endpoints (`/v1/messages`, `/api/hello`).
- `shared.py` — Shared helpers for multimodal text/image extraction and temp file cleanup.
- `utils.py` — `run_command` helper for running CLI commands.
- `example.py` — Examples of using the `Agy` class directly in Python.
- `tests.http` — Sample HTTP requests to test the API.
- `configs/` — Sample client configurations (`vscode-config.json` for VS Code and `claude-code-settings.json` for Claude Code).
- `requirements.txt` — Python dependencies (`fastapi`, `uvicorn`).

## Installation

```bash
pip install -r requirements.txt
```

## Run the API

```bash
python api.py
```

The server will be available at `http://localhost:8000`.

### Endpoints

- **OpenAI**:
  - `GET /v1/models` — Lists available model IDs via `agy models`.
  - `POST /v1/chat/completions` — Supports `stream`, `conversation_id`, `tools`/`tool_calls`, and `image_url` (`data:image/...;base64,...`).
- **Anthropic (Claude Code)**:
  - `GET/HEAD /api/hello` — Healthcheck endpoint.
  - `POST /v1/messages` — Anthropic Messages API with `stream: true/false`.

## Direct Python Usage

```python
from agy import Agy

agy = Agy(model="gemini-4-hydrogen-low", sandbox=True)
print(agy.print("Hello!"))
print(agy.list_models())
```

## Client Configuration

- **VS Code**: Copy `configs/vscode-config.json` into your VS Code custom endpoint settings.
- **Claude Code**: Copy `configs/claude-code-settings.json` to `~/.claude/settings.json`.
