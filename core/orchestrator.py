from typing import Any, Dict, List, Optional

from tools.history_tool import append_history


class Orchestrator:
    def __init__(
        self,
        agents,
        auto_approve: bool = False,
        history_path: Optional[str] = None,
        history_max_entries: int = 200,
        history_max_age_days: int = 90,
        show_response: bool = True,
        response_prefix: str = "auto",
    ):
        self.agents = agents
        self.auto_approve = auto_approve
        self.history_path = history_path
        self.history_max_entries = history_max_entries
        self.history_max_age_days = history_max_age_days
        self.show_response = show_response
        self.response_prefix = response_prefix
        self._last_response = ""
        self._current_prefix = response_prefix
        self._conversation: List[Dict[str, str]] = []

    def run(self, user_input: str, resumed_from: Optional[str] = None) -> Dict[str, Any]:
        self._last_response = ""
        trace: List[Dict[str, str]] = []
        trace.append(
            {
                "stage": "Observe",
                "detail": f"Received request: {user_input.strip()[:200]}",
            }
        )
        self._conversation.append({"role": "user", "content": user_input})
        conversation_context = self._build_conversation_context()
        plan = self.agents["planner"].run(user_input, conversation_context=conversation_context)
        trace.append(
            {
                "stage": "Plan",
                "detail": f"Planned intent={plan.get('intent', '')}, project={plan.get('project_name', '')}",
            }
        )
        spec = self._maybe_build_spec(plan)
        if spec:
            plan["spec"] = spec
            self._apply_spec_to_plan(plan, spec)
            if spec.get("response"):
                plan["response"] = spec.get("response")
            if spec.get("needs_clarification"):
                plan["intent"] = "clarify"
                result = {
                    "error": False,
                    "stdout": plan.get("response", ""),
                    "stderr": "",
                    "skipped": True,
                    "needs_clarification": True,
                    "questions": spec.get("questions", []),
                }
                self._record_history(plan, result, resumed_from, 0)
                self._remember_assistant(plan.get("response", ""))
                return {
                    "plan": plan,
                    "result": result,
                    "self_heal_attempts": 0,
                    "trace": trace,
                }
        self._set_prefix(plan)
        if plan.get("intent") != "chat":
            self._emit_response(plan.get("response", ""))
        if plan.get("intent") == "chat":
            result = {
                "error": False,
                "stdout": plan.get("response", ""),
                "stderr": "",
                "skipped": True,
            }
            self._record_history(plan, result, resumed_from, 0)
            self._remember_assistant(plan.get("response", ""))
            return {
                "plan": plan,
                "result": result,
                "self_heal_attempts": 0,
                "trace": trace,
            }
        if plan.get("run_error"):
            result = {
                "error": True,
                "stdout": "",
                "stderr": plan.get("run_error"),
            }
            self._record_history(plan, result, resumed_from, 0)
            self._remember_assistant(plan.get("run_error", ""))
            return {
                "plan": plan,
                "result": result,
                "self_heal_attempts": 0,
                "trace": trace,
            }
        rebuild = not bool(plan.get("use_existing"))
        trace.append(
            {
                "stage": "Act",
                "detail": f"Execute plan with rebuild={rebuild}",
            }
        )
        output = self._execute_plan(plan, rebuild=rebuild, resumed_from=resumed_from)
        final_result = output.get("result", {})
        self._remember_assistant(str(final_result.get("stdout", "")).strip() or str(final_result.get("stderr", "")).strip())
        output["trace"] = trace + self._build_reflection(output)
        return output

    def _build_conversation_context(self, max_turns: int = 6) -> str:
        if not self._conversation:
            return ""
        recent = self._conversation[-max_turns:]
        lines = []
        for item in recent:
            role = item.get("role", "user")
            content = (item.get("content") or "").strip()
            if not content:
                continue
            lines.append(f"{role}: {content}")
        return "\n".join(lines)

    def _remember_assistant(self, message: str) -> None:
        text = (message or "").strip()
        if not text:
            return
        self._conversation.append({"role": "assistant", "content": text})
        if len(self._conversation) > 20:
            self._conversation = self._conversation[-20:]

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
            spec = plan.get("spec")
            if "spec" in self.agents and spec is not None:
                build = self.agents["builder"].run(plan, spec)
            else:
                build = self.agents["builder"].run(plan)
            if isinstance(build, dict):
                plan_updates = build.get("plan_updates") if "plan_updates" in build else None
                if isinstance(plan_updates, dict):
                    plan.update(plan_updates)
            self._set_prefix(plan)
            if plan.get("intent") != "chat":
                self._emit_response(plan.get("response", ""))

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

            verifier = self.agents.get("verifier")
            if verifier and isinstance(build, dict):
                spec = plan.get("spec") if isinstance(plan.get("spec"), dict) else {}
                verification = verifier.run(plan, spec, build)
                plan["verification"] = verification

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

    def _build_reflection(self, output: Dict[str, Any]) -> List[Dict[str, str]]:
        result = output.get("result", {})
        status = "success"
        if result.get("error"):
            status = "error"
        elif result.get("skipped"):
            status = "skipped"
        evaluate = {
            "stage": "Evaluate",
            "detail": f"Execution status={status}, self_heal_attempts={output.get('self_heal_attempts', 0)}",
        }
        if status == "error":
            reflect = {
                "stage": "Reflect",
                "detail": "Execution failed. Adjust strategy and rerun with debugger fixes.",
            }
        else:
            reflect = {
                "stage": "Reflect",
                "detail": "Execution completed. Continue iteration only when a new request arrives.",
            }
        return [evaluate, reflect]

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

    def _maybe_build_spec(self, plan: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if plan.get("intent") == "chat" or plan.get("use_existing"):
            return None
        spec_agent = self.agents.get("spec")
        if not spec_agent:
            return None
        return spec_agent.run(plan)

    def _apply_spec_to_plan(self, plan: Dict[str, Any], spec: Dict[str, Any]) -> None:
        if not isinstance(spec, dict):
            return
        if spec.get("project_type"):
            plan["project_type"] = spec.get("project_type")
        if spec.get("dependencies"):
            plan["dependencies"] = spec.get("dependencies")
        if spec.get("run_command"):
            plan["run_command"] = spec.get("run_command")
        if spec.get("entrypoint"):
            plan["entrypoint"] = spec.get("entrypoint")
        if spec.get("engine"):
            plan["engine"] = spec.get("engine")

        if not plan.get("install_commands") and plan.get("dependencies"):
            plan["install_commands"] = [["python", "-m", "pip", "install", "-r", "requirements.txt"]]
        if "ursina" in plan.get("dependencies", []):
            plan["ignore_install_errors"] = False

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

    def _emit_response(self, response: str) -> None:
        if not self.show_response:
            return
        if not response:
            return
        response = response.strip()
        if not response or response == self._last_response:
            return
        if self._current_prefix:
            print(f"{self._current_prefix} {response}")
        else:
            print(response)
        self._last_response = response

    def _set_prefix(self, plan: Dict[str, Any]) -> None:
        prefix = self.response_prefix
        if prefix == "auto":
            name = plan.get("project_name") or plan.get("project_type") or "Devin"
            prefix = f"{name}:"
        elif "{" in prefix:
            prefix = self._format_prefix(prefix, plan)
        self._current_prefix = prefix
        plan["response_prefix"] = prefix

    def _format_prefix(self, template: str, plan: Dict[str, Any]) -> str:
        values = _SafeFormatDict(
            project_name=plan.get("project_name", ""),
            project_type=plan.get("project_type", ""),
            intent=plan.get("intent", ""),
        )
        try:
            return template.format_map(values)
        except (KeyError, ValueError):
            return template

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
        append_history(
            self.history_path,
            entry,
            max_entries=self.history_max_entries,
            max_age_days=self.history_max_age_days,
        )


class _SafeFormatDict(dict):
    def __missing__(self, key):
        return ""
