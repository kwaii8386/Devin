from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ExecutionResult:
    error: bool
    stdout: str
    stderr: str
    returncode: Optional[int] = None
    timed_out: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "error": self.error,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "returncode": self.returncode,
            "timed_out": self.timed_out,
        }


@dataclass
class Plan:
    user_request: str
    project_name: str
    project_root: str
    project_type: str
    run_command: List[str]
    run_mode: str
    use_scaffold: bool = False
    install_commands: List[List[str]] = field(default_factory=list)
    build_commands: List[List[str]] = field(default_factory=list)
    run_args: List[str] = field(default_factory=list)
    ignore_install_errors: bool = False
    memory_context: str = ""
    memory_ids: List[str] = field(default_factory=list)
    use_existing: bool = False
    run_error: str = ""
    intent: str = "build"
    response: str = ""
    dependencies: List[str] = field(default_factory=list)
    entrypoint: str = ""
    description: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "user_request": self.user_request,
            "project_name": self.project_name,
            "project_root": self.project_root,
            "project_type": self.project_type,
            "run_command": self.run_command,
            "run_mode": self.run_mode,
            "use_scaffold": self.use_scaffold,
            "install_commands": self.install_commands,
            "build_commands": self.build_commands,
            "run_args": self.run_args,
            "ignore_install_errors": self.ignore_install_errors,
            "memory_context": self.memory_context,
            "memory_ids": self.memory_ids,
            "use_existing": self.use_existing,
            "run_error": self.run_error,
            "intent": self.intent,
            "response": self.response,
            "dependencies": self.dependencies,
            "entrypoint": self.entrypoint,
            "description": self.description,
        }


@dataclass
class State:
    memory: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    history: List[str] = field(default_factory=list)

    def add_error(self, error: str) -> None:
        self.errors.append(error)

    def add_history(self, item: str) -> None:
        self.history.append(item)