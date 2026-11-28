import json
import os
import shlex
import tempfile
from typing import Any, Optional, Union

from utils import run_command

"""
bfarrobinha@DESKTOP-1FKAQVV:~/projects/personal/agy-to-api$ agy --help
Usage of agy:
  --add-dir                       Add a directory to the workspace (repeatable) (default [])
  --agent                         Agent for the current CLI session
  -c                              Short alias for --continue
  --continue                      Continue the most recent conversation
  --conversation                  Resume a previous conversation by ID
  --dangerously-skip-permissions  Auto-approve all tool permission requests without prompting
  --disable-slash-commands        Disable slash command and skill expansion in print mode
  --effort                        Reasoning effort for the current CLI session (low|medium|high|xhigh|max)
  -i                              Short alias for --prompt-interactive
  --input-format                  Input format for print mode (text, stream-json). stream-json reads one NDJSON message per line from stdin and runs a turn for each; it requires --output-format stream-json (default text)
  --json-schema                   Optional JSON schema string or path to a schema file to enforce structured output (for stream-json, only applicable to the final result)
  --log-file                      Override CLI log file path
  --mode                          Set the agent execution mode for this session (accept-edits, auto, plan)
  --model                         Model for the current CLI session
  --new-project                   Create a new project for this session
  --output-format                 Output format for print mode (text, json, stream-json) (default text)
  -p                              Short alias for --print
  --print                         Run a single prompt non-interactively and print the response
  --print-timeout                 Optional time limit for print mode; 0 waits until the turn completes (default 0s)
  --project                       Project ID or project name for the current CLI session
  --prompt                        Alias for --print
  --prompt-interactive            Run an initial prompt interactively and continue the session
  -r                              Short alias for --conversation
  --remote-agent                  Run this session's conversations using remote agents; --project then names a remote project by ID or name, otherwise they open in this machine's default remote project
  --remote-control                Create a remote connection for the CLI session on start up
  --resume                        Alias for --conversation
  --sandbox                       Run in a sandbox with terminal restrictions enabled
  --settings                      Settings for this session only, never saved: a JSON object of settings.json keys, inline or as a file path

Available subcommands:
  acp             Start the Agent Client Protocol (ACP) stdio server
  agent           List available agents
  agents          List available agents
  changelog       Show changelog and release notes
  help            Show help for subcommands
  install         Configure environment paths and shell settings
  mcp             Manage MCP servers (add, remove, list, enable, disable)
  mic-serve       Serve this machine's microphone to a CLI on another host
  models          List available models
  plugin          Manage plugins (install, uninstall, list, enable, disable)
  plugins         Alias for plugin
  remote-control  Manage the remote-control background daemon (start, status, stop)
  update          Update CLI
"""


class Agy:
    """Python wrapper for the `agy` CLI."""

    def __init__(
        self,
        model: Optional[str] = None,
        agent: Optional[str] = None,
        mode: Optional[str] = None,
        effort: Optional[str] = None,
        project: Optional[str] = None,
        add_dir: Optional[list[str]] = None,
        sandbox: bool = False,
        dangerously_skip_permissions: bool = False,
        disable_slash_commands: bool = False,
        settings: Optional[Union[dict[str, Any], str]] = None,
        log_file: Optional[str] = None,
        remote_agent: bool = False,
        remote_control: bool = False,
    ) -> None:
        self.model = model
        self.agent = agent
        self.mode = mode
        self.effort = effort
        self.project = project
        self.add_dir = add_dir or []
        self.sandbox = sandbox
        self.dangerously_skip_permissions = dangerously_skip_permissions
        self.disable_slash_commands = disable_slash_commands
        self.settings = settings
        self.log_file = log_file
        self.remote_agent = remote_agent
        self.remote_control = remote_control

    def _build_flags(self, **overrides: Any) -> list[str]:
        """Build CLI flags from instance defaults and per-call overrides."""
        opts = {
            "model": self.model,
            "agent": self.agent,
            "mode": self.mode,
            "effort": self.effort,
            "project": self.project,
            "add_dir": self.add_dir,
            "sandbox": self.sandbox,
            "dangerously_skip_permissions": self.dangerously_skip_permissions,
            "disable_slash_commands": self.disable_slash_commands,
            "settings": self.settings,
            "log_file": self.log_file,
            "remote_agent": self.remote_agent,
            "remote_control": self.remote_control,
        }
        opts.update({k: v for k, v in overrides.items() if v is not None})

        flags: list[str] = []

        for d in opts.get("add_dir") or []:
            flags.extend(["--add-dir", shlex.quote(str(d))])

        str_flags = {
            "agent": "--agent",
            "conversation": "--conversation",
            "effort": "--effort",
            "input_format": "--input-format",
            "log_file": "--log-file",
            "mode": "--mode",
            "model": "--model",
            "output_format": "--output-format",
            "print_timeout": "--print-timeout",
            "project": "--project",
        }
        for key, flag in str_flags.items():
            val = opts.get(key)
            if val is not None:
                flags.extend([flag, shlex.quote(str(val))])

        bool_flags = {
            "continue_last": "--continue",
            "dangerously_skip_permissions": "--dangerously-skip-permissions",
            "disable_slash_commands": "--disable-slash-commands",
            "new_project": "--new-project",
            "remote_agent": "--remote-agent",
            "remote_control": "--remote-control",
            "sandbox": "--sandbox",
        }
        for key, flag in bool_flags.items():
            if opts.get(key):
                flags.append(flag)

        json_schema = opts.get("json_schema")
        if json_schema is not None:
            schema_val = (
                json.dumps(json_schema)
                if isinstance(json_schema, dict)
                else str(json_schema)
            )
            flags.extend(["--json-schema", shlex.quote(schema_val)])

        settings = opts.get("settings")
        if settings is not None:
            settings_val = (
                json.dumps(settings) if isinstance(settings, dict) else str(settings)
            )
            flags.extend(["--settings", shlex.quote(settings_val)])

        return flags

    def _exec(self, args: list[str], input_data: Optional[str] = None) -> Optional[str]:
        cmd = "agy " + " ".join(args)
        return run_command(cmd, input_data=input_data)

    def _exec_with_prompt(
        self, flags: list[str], prompt: Optional[str]
    ) -> Optional[str]:
        if prompt is None:
            return self._exec(flags)

        if len(prompt.encode("utf-8")) <= 60_000:
            return self._exec([*flags, "--print", shlex.quote(prompt)])

        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", delete=False, suffix=".txt"
        ) as tmp:
            tmp.write(prompt)
            tmp_path = tmp.name

        try:
            short_prompt = f"Read and respond to the full prompt in {tmp_path}"
            return self._exec([*flags, "--print", shlex.quote(short_prompt)])
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

    def print(
        self,
        prompt: str,
        output_format: str = "text",
        json_schema: Optional[Union[dict[str, Any], str]] = None,
        print_timeout: Optional[str] = None,
        **overrides: Any,
    ) -> Optional[Union[str, dict[str, Any]]]:
        """Run a single prompt non-interactively and return the response."""
        flags = self._build_flags(
            output_format=output_format,
            json_schema=json_schema,
            print_timeout=print_timeout,
            **overrides,
        )
        out = self._exec_with_prompt(flags, prompt)
        if out is not None and output_format == "json":
            try:
                return json.loads(out)
            except json.JSONDecodeError:
                return out
        return out

    def continue_conversation(
        self,
        prompt: Optional[str] = None,
        conversation_id: Optional[str] = None,
        output_format: str = "text",
        **overrides: Any,
    ) -> Optional[str]:
        """Continue the most recent conversation, or a specific one if conversation_id is provided."""
        if conversation_id is not None:
            flags = self._build_flags(
                conversation=conversation_id, output_format=output_format, **overrides
            )
        else:
            flags = self._build_flags(
                continue_last=True, output_format=output_format, **overrides
            )
        return self._exec_with_prompt(flags, prompt)

    def resume(
        self,
        conversation_id: str,
        prompt: Optional[str] = None,
        output_format: str = "text",
        **overrides: Any,
    ) -> Optional[str]:
        """Resume a previous conversation by ID."""
        flags = self._build_flags(
            conversation=conversation_id, output_format=output_format, **overrides
        )
        return self._exec_with_prompt(flags, prompt)

    def models(self) -> Optional[str]:
        """List available models (raw CLI output)."""
        return self._exec(["models"])

    def list_models(self) -> list[str]:
        """Return available model IDs as a list of strings."""
        out = self.models()
        if not out:
            return []
        return [
            line.strip().split("\t")[0].strip()
            for line in out.splitlines()
            if line.strip() and not line.strip().lower().startswith("available models")
        ]

    def agents(self) -> Optional[str]:
        """List available agents."""
        return self._exec(["agents"])

    def changelog(self) -> Optional[str]:
        """Show changelog and release notes."""
        return self._exec(["changelog"])

    def mcp(self, *args: str) -> Optional[str]:
        """Manage MCP servers (add, remove, list, enable, disable)."""
        return self._exec(["mcp", *(shlex.quote(a) for a in args)])

    def plugin(self, *args: str) -> Optional[str]:
        """Manage plugins (install, uninstall, list, enable, disable)."""
        return self._exec(["plugin", *(shlex.quote(a) for a in args)])

    def remote_control(self, action: str) -> Optional[str]:
        """Manage the remote-control background daemon (start, status, stop)."""
        return self._exec(["remote-control", shlex.quote(action)])

    def update(self) -> Optional[str]:
        """Update CLI."""
        return self._exec(["update"])


