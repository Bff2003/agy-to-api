# agy-to-api

Python wrapper for the `agy` (Antigravity) CLI and an OpenAI-compatible HTTP API (`GET /v1/models` and `POST /v1/chat/completions`), supporting streaming, sessions (`conversation_id`), tool calling, and vision (`base64` images).

## Files

- `agy.py` — `Agy` class (Python wrapper around the `agy` CLI).
- `api.py` — OpenAI-compatible FastAPI server.
- `utils.py` — `run_command` helper for running CLI commands.
- `example.py` — Examples of using the `Agy` class directly in Python.
- `tests.http` — Sample HTTP requests to test the API.
- `vscode-config.json` — Sample `customendpoint` configuration for VS Code.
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

- `GET /v1/models` — Lists available model IDs via `agy models`.
- `POST /v1/chat/completions` — OpenAI-compatible chat completions:
  - `stream: true/false`
  - `conversation_id` (optional) to continue an existing session
  - `tools` / `tool_calls`
  - `image_url` (`data:image/...;base64,...`)

## Direct Python Usage

```python
from agy import Agy

agy = Agy(model="gemini-4-hydrogen-low", sandbox=True)
print(agy.print("Hello!"))
print(agy.list_models())
```

## VS Code Configuration

Copy the contents of `vscode-config.json` into your VS Code custom endpoint settings.
