import subprocess
import os

def run_command(command, input_data=None):
    """
    Run a shell command and return the output.

    Args:
        command (str): The command to run.
        input_data (str | None): Optional stdin input for the command.
    """
    try:
        encoded_input = input_data.encode('utf-8') if input_data is not None else None
        result = subprocess.run(
            command,
            shell=True,
            check=True,
            input=encoded_input,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        return result.stdout.decode('utf-8')
    except subprocess.CalledProcessError as e:
        print(f"Command '{command}' failed with error: {e.stderr.decode('utf-8')}")
        return None