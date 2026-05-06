import shutil

from tools.terminal_tool import run_command


class GitAgent:
    def commit(self, plan, message: str = "auto commit"):
        project_root = plan.get("project_root")
        if not project_root or not shutil.which("git"):
            return {"ok": False, "reason": "git not available"}

        run_command(["git", "init"], cwd=project_root)
        self._ensure_identity(project_root)

        run_command(["git", "add", "."], cwd=project_root)
        status = run_command(["git", "status", "--porcelain"], cwd=project_root)
        if not status["stdout"].strip():
            return {"ok": True, "message": "no changes"}

        result = run_command(["git", "commit", "-m", message], cwd=project_root)
        return {
            "ok": result["returncode"] == 0,
            "stdout": result["stdout"],
            "stderr": result["stderr"],
        }

    def _ensure_identity(self, project_root: str):
        name = run_command(["git", "config", "user.name"], cwd=project_root)
        email = run_command(["git", "config", "user.email"], cwd=project_root)
        if not name["stdout"].strip():
            run_command(["git", "config", "user.name", "auto-agent"], cwd=project_root)
        if not email["stdout"].strip():
            run_command(["git", "config", "user.email", "auto-agent@local"], cwd=project_root)