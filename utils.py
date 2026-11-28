import subprocess


class AgyCommandError(RuntimeError):
    """Raised when the `agy` CLI exits with a non-zero status."""


def run_command(command, input_data=None, timeout=None):
    """
    Run a shell command and return stdout.

    Raises:
        TimeoutError: If the command exceeds `timeout` seconds.
        AgyCommandError: If the command exits with a non-zero status.
    """
    encoded_input = input_data.encode("utf-8") if input_data is not None else None
    try:
        result = subprocess.run(
            command,
            shell=True,
            check=True,
            input=encoded_input,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
        )
        return result.stdout.decode("utf-8")
    except subprocess.TimeoutExpired as e:
        raise TimeoutError(f"Command '{command}' timed out") from e
    except subprocess.CalledProcessError as e:
        stderr = e.stderr.decode("utf-8", errors="replace").strip()
        raise AgyCommandError(stderr or f"Command '{command}' failed with code {e.returncode}") from e
