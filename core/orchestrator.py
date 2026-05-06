from typing import Any, Dict, List, Optional

from tools.history_tool import append_history


class Orchestrator:
    def __init__(self, agents, auto_approve: bool = False, history_path: Optional[str] = None):
        self.agents = agents
        self.auto_approve = auto_approve
        self.history_path = history_path

    def run(self, user_input: str, resumed_from: Optional[str] = None) -> Dict[str, Any]:
        plan = self.agents["planner"].run(user_input)
        return self._execute_plan(plan, rebuild=True, resumed_from=resumed_from)

    def run_from_plan(
        self,
        plan: Dict[str, Any],
        rebuild: bool = False,
        resumed_from: Optional[str] = None,
    ) -> Dict[str, Any]:
        return self._execute_plan(plan, rebuild=rebuild, resumed_from=resumed_from)

    def _execute_plan(
        self,
        plan: Dict[str, Any],
        rebuild: bool,
        resumed_from: Optional[str] = None,
    ) -> Dict[str, Any]:
        build = None
        if rebuild:
            build = self.agents["builder"].run(plan)
            if isinstance(build, dict):
                plan_updates = build.get("plan_updates") if "plan_updates" in build else None
                if isinstance(plan_updates, dict):
                    plan.update(plan_updates)

            normalized = self._normalize_build(build)
            if not self._confirm_write(plan, normalized):
                result = {
                    "error": False,
                    "stdout": "",
                    "stderr": "User declined file write",
                    "skipped": True,
                }
                self._record_history(plan, result, resumed_from, 0)
                return {
                    "plan": plan,
                    "result": result,
                    "self_heal_attempts": 0,
                }

            write_result = self.agents["file"].apply(plan, build)
            if not write_result.get("ok", True):
                result = {
                    "error": True,
                    "stdout": "",
                    "stderr": "File/scaffold step failed",
                    "details": write_result,
                }
                self._record_history(plan, result, resumed_from, 0)
                return {
                    "plan": plan,
                    "result": result,
                    "self_heal_attempts": 0,
                }

        if not self._confirm_run(plan, is_retry=False):
            result = {
                "error": False,
                "stdout": "",
                "stderr": "User declined run",
                "skipped": True,
            }
            self._record_history(plan, result, resumed_from, 0)
            return {
                "plan": plan,
                "result": result,
                "self_heal_attempts": 0,
            }

        result = self.agents["runner"].run(plan)

        loop_count = 0
        while result.get("error") and loop_count < 3:
            fixes = self.agents["debugger"].fix(plan, result)
            if not fixes:
                break
            if not self._confirm_fix(plan, fixes, loop_count + 1):
                break
            self.agents["file"].apply(plan, {"files": fixes})
            result = self.agents["runner"].run(plan)
            loop_count += 1

        if self._confirm_git(plan):
            self.agents["git"].commit(plan, "auto generated project")

        self._record_history(plan, result, resumed_from, loop_count)

        return {
            "plan": plan,
            "result": result,
            "self_heal_attempts": loop_count,
        }

    def _normalize_build(self, build: Any) -> Dict[str, Any]:
        if isinstance(build, dict) and "files" in build:
            return {
                "files": build.get("files", {}),
                "scaffold": build.get("scaffold", []),
            }
        return {
            "files": build if isinstance(build, dict) else {},
            "scaffold": [],
        }

    def _confirm_write(self, plan: Dict[str, Any], normalized: Dict[str, Any]) -> bool:
        if self.auto_approve:
            return True

        files = normalized.get("files", {})
        scaffold_cmds = normalized.get("scaffold", [])
        project_root = plan.get("project_root", "workspace")

        print("About to write files in:", project_root)
        if scaffold_cmds:
            print("Scaffold commands:")
            for cmd in scaffold_cmds:
                print("  -", " ".join(cmd))

        if files:
            preview = list(files.keys())[:10]
            print(f"Files to write: {len(files)}")
            for name in preview:
                print("  -", name)
            if len(files) > len(preview):
                print("  ...")

        return self._confirm("Proceed with writing files? (y/n): ")

    def _confirm_run(self, plan: Dict[str, Any], is_retry: bool) -> bool:
        if self.auto_approve:
            return True

        install_cmds = plan.get("install_commands", [])
        run_cmd = plan.get("run_command", [])
        if is_retry:
            print("Retry run requested.")
        if install_cmds:
            print("Install commands:")
            for cmd in install_cmds:
                print("  -", " ".join(cmd))
        else:
            print("Install commands: none")

        if run_cmd:
            print("Run command:")
            print("  -", " ".join(run_cmd))

        return self._confirm("Proceed with run? (y/n): ")

    def _confirm_fix(self, plan: Dict[str, Any], fixes: Dict[str, str], attempt: int) -> bool:
        if self.auto_approve:
            return True
        print(f"Fix attempt {attempt}: {len(fixes)} files")
        for name in list(fixes.keys())[:10]:
            print("  -", name)
        if len(fixes) > 10:
            print("  ...")
        return self._confirm("Apply fixes and rerun? (y/n): ")

    def _confirm_git(self, plan: Dict[str, Any]) -> bool:
        if self.auto_approve:
            return True
        project_root = plan.get("project_root", "workspace")
        print("Git commit target:", project_root)
        return self._confirm("Commit changes to git? (y/n): ")

    def _confirm(self, prompt: str) -> bool:
        try:
            answer = input(prompt).strip().lower()
        except (EOFError, KeyboardInterrupt):
            return False
        return answer in ("y", "yes")

    def _record_history(
        self,
        plan: Dict[str, Any],
        result: Dict[str, Any],
        resumed_from: Optional[str],
        attempts: int,
    ) -> None:
        if not self.history_path:
            return
        status = "error" if result.get("error") else "ok"
        if result.get("skipped"):
            status = "skipped"
        entry = {
            "plan": plan,
            "result": result,
            "status": status,
            "self_heal_attempts": attempts,
        }
        if resumed_from:
            entry["resumed_from"] = resumed_from
        append_history(self.history_path, entry)