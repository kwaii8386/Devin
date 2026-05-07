import subprocess
from typing import Dict, List, Optional, Union


def run_command(
    cmd: Union[List[str], str],
    cwd: Optional[str] = None,
    timeout: Optional[int] = None,
    shell: bool = False,
    input_text: Optional[str] = None,
) -> Dict[str, object]:
    try:
        result = subprocess.run(
            cmd,
            cwd=cwd,
            timeout=timeout,
            shell=shell,
            input=input_text,
            capture_output=True,
            text=True,
        )
        return {
            "returncode": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "timed_out": False,
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "returncode": None,
            "stdout": exc.stdout or "",
            "stderr": exc.stderr or "",
            "timed_out": True,
        }