# Configurations

Client configuration examples for connecting to `agy-to-api` (`http://localhost:8000`).

## VS Code (`vscode-config.json`)

Copy the contents of `vscode-config.json` into your VS Code custom endpoint settings.

- Uses the OpenAI-compatible endpoint: `http://localhost:8000/v1/chat/completions`
- Supports `toolCalling` and `vision` (`base64` images)

## Claude Code (`claude-code-settings.json`)

Copy `claude-code-settings.json` to `~/.claude/settings.json`:

```bash
cp configs/claude-code-settings.json ~/.claude/settings.json
```

- Uses the Anthropic-compatible endpoint: `http://localhost:8000/v1/messages`
- Maps Opus, Sonnet, and Haiku to Google Gemini 4 models (`gemini-4-neon-high`, `gemini-4-hydrogen-medium`, `gemini-4-hydrogen-low`)
