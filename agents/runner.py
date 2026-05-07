import os
import sys
import subprocess

from tools.file_tool import write_file
from tools.terminal_tool import run_command


class RunnerAgent:
    def __init__(self):
        self.deps_marker = ".deps_installed"
        self._install_commands = []
        self._ignore_install_errors = False

    def run(self, plan):
        project_root = plan.get("project_root")
        if not project_root:
            return {
                "error": True,
                "stdout": "",
                "stderr": "Missing project root in plan",
                "returncode": 1,
                "timed_out": False,
            }

        self._install_commands = plan.get("install_commands", [])
        self._ignore_install_errors = bool(plan.get("ignore_install_errors", False))
        install_result = self._install_deps_if_needed(project_root)
        if install_result:
            return install_result

        run_mode = plan.get("run_mode", "oneshot")
        command = list(plan.get("run_command", []))
        run_args = plan.get("run_args", [])
        if not command:
            return {
                "error": True,
                "stdout": "",
                "stderr": "Missing run command in plan",
                "returncode": 1,
                "timed_out": False,
            }

        if command[0] == "python":
            command[0] = sys.executable

        if run_args:
            command.extend([str(arg) for arg in run_args])

        if run_mode == "server":
            return self._run_server(command, project_root)
        return self._run_oneshot(command, project_root)

    def _install_deps_if_needed(self, project_root: str):
        marker_path = os.path.join(project_root, self.deps_marker)
        install_commands = self._install_commands
        if not install_commands:
            req_path = os.path.join(project_root, "requirements.txt")
            if os.path.exists(req_path):
                try:
                    with open(req_path, "r", encoding="utf-8") as handle:
                        lines = [line.strip() for line in handle.readlines()]
                except OSError:
                    lines = []
                deps = [line for line in lines if line and not line.startswith("#")]
                if deps:
                    install_commands = [["python", "-m", "pip", "install", "-r", "requirements.txt"]]
        if not install_commands or os.path.exists(marker_path):
            return None

        for command in install_commands:
            cmd = list(command)
            if cmd and cmd[0] == "python":
                cmd[0] = sys.executable
            result = run_command(cmd, cwd=project_root)
            if result.get("timed_out") or result["returncode"] != 0:
                if self._ignore_install_errors:
                    return None
                return {
                    "error": True,
                    "stdout": result["stdout"],
                    "stderr": result["stderr"],
                    "returncode": result["returncode"],
                    "timed_out": result.get("timed_out", False),
                }

        write_file(marker_path, "installed\n")
        return None

    def _run_oneshot(self, command, project_root: str):
        result = run_command(command, cwd=project_root, timeout=30)
        timed_out = result.get("timed_out", False)
        return {
            "error": timed_out or result["returncode"] != 0,
            "stdout": result["stdout"],
            "stderr": result["stderr"],
            "returncode": result["returncode"],
            "timed_out": timed_out,
        }

    def _run_server(self, command, project_root: str):
        process = subprocess.Popen(
            command,
            cwd=project_root,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        try:
            stdout, stderr = process.communicate(timeout=6)
            error = process.returncode not in (0, None)
            return {
                "error": error,
                "stdout": stdout,
                "stderr": stderr,
                "returncode": process.returncode,
                "timed_out": False,
            }
        except subprocess.TimeoutExpired:
            process.terminate()
            try:
                stdout, stderr = process.communicate(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                stdout, stderr = process.communicate()
            stderr_text = stderr or ""
            error = bool(
                "Traceback" in stderr_text
                or "Error" in stderr_text
                or "Exception" in stderr_text
            )
            return {
                "error": error,
                "stdout": stdout,
                "stderr": stderr,
                "returncode": process.returncode,
                "timed_out": True,
            }