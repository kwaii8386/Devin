from pathlib import Path

from tools.file_tool import write_file
from tools.terminal_tool import run_command


class FileAgent:
    def __init__(self, workspace_root: str = "workspace"):
        self.workspace_root = workspace_root

    def apply(self, plan, build: dict):
        build = self._normalize_build(build)
        project_root = Path(plan.get("project_root", self.workspace_root))
        if not project_root.is_absolute():
            project_root = (Path(".") / project_root).resolve()

        if build["scaffold"]:
            ok = self._run_scaffold(build["scaffold"], project_root)
            if not ok["ok"]:
                return ok

        self._write_files(project_root, build["files"])
        return {"ok": True}

    def _run_scaffold(self, commands, project_root: Path):
        workspace_root = project_root.parent
        workspace_root.mkdir(parents=True, exist_ok=True)

        if project_root.exists() and any(project_root.iterdir()):
            return {"ok": True, "skipped": True}

        for cmd in commands:
            result = run_command(cmd, cwd=str(workspace_root))
            if result.get("timed_out") or result["returncode"] != 0:
                return {
                    "ok": False,
                    "command": cmd,
                    "stdout": result["stdout"],
                    "stderr": result["stderr"],
                }
        return {"ok": True}

    def _write_files(self, project_root: Path, files: dict):
        for rel_path, content in files.items():
            target_path = (project_root / rel_path).resolve()
            if project_root not in target_path.parents and target_path != project_root:
                raise ValueError("Refusing to write outside project root")
            write_file(str(target_path), content)

    def _normalize_build(self, build):
        if isinstance(build, dict) and "files" in build:
            return {
                "files": build.get("files", {}),
                "scaffold": build.get("scaffold", []),
                "plan_updates": build.get("plan_updates", {}),
            }
        return {
            "files": build if isinstance(build, dict) else {},
            "scaffold": [],
            "plan_updates": {},
        }