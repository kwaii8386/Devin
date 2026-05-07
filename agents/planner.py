import os
import re
import unicodedata
from typing import Dict, List, Optional, Tuple

from core.state import Plan
from tools.llm_tool import call_ollama, load_json_from_text
from tools.history_tool import search_history


class PlannerAgent:
    def __init__(
        self,
        workspace_root: str = "workspace",
        use_llm: bool = False,
        llm_model: str = "gemma4:latest",
        llm_host: str = "http://localhost:11434",
        scaffold_mode: str = "auto",
        history_root: str = "",
        memory_top_k: int = 3,
    ):
        self.workspace_root = workspace_root
        self.use_llm = use_llm
        self.llm_model = llm_model
        self.llm_host = llm_host
        self.scaffold_mode = scaffold_mode
        self.history_root = history_root
        self.memory_top_k = memory_top_k

    def run(self, user_input: str, conversation_context: str = "") -> Dict[str, object]:
        text = user_input.lower()
        text_norm = self._normalize_text(text)
        memory_context, memory_ids = self._memory_context(user_input)
        llm_plan = (
            self._plan_with_llm(user_input, memory_context, conversation_context)
            if self.use_llm
            else None
        )
        intent = self._extract_llm_intent(llm_plan)
        llm_response = self._extract_llm_response(llm_plan)
        llm_unavailable = self.use_llm and not llm_plan

        if not intent:
            if llm_unavailable:
                response = (
                    "Khong nhan duoc phan loai intent tu LLM. "
                    "Hay kiem tra Ollama/--llm-host (vi du: --llm on --llm-host http://localhost:11434)."
                )
            else:
                response = llm_response or "Yeu cau chua ro. Hay noi ro muon chat/build/run."
            plan = self._plan_chat_response(
                user_input,
                response,
                memory_context,
                memory_ids,
            )
            return plan.to_dict()

        if intent in ("chat", "clarify"):
            response = llm_response or self._default_help_response()
            plan = self._plan_chat_response(
                user_input,
                response,
                memory_context,
                memory_ids,
            )
            return plan.to_dict()

        if intent == "run":
            target_project = self._extract_target_project(llm_plan)
            if not target_project:
                response = llm_response or "Ban muon chay project nao? Vi du: run project <ten>."
                plan = self._plan_chat_response(
                    user_input,
                    response,
                    memory_context,
                    memory_ids,
                )
                return plan.to_dict()
            plan = self._plan_existing_project(
                target_project,
                memory_context,
                memory_ids,
            )
            run_args = self._extract_run_args(llm_plan)
            if run_args:
                plan.run_args = run_args
            if llm_response:
                plan.response = llm_response
            plan.intent = "run"
            return plan.to_dict()

        project_type = self._pick_project_type(text_norm, llm_plan)
        if not project_type:
            response = llm_response or "Ban muon tao project loai gi? Hay cho biet ngon ngu/nen tang."
            plan = self._plan_chat_response(
                user_input,
                response,
                memory_context,
                memory_ids,
            )
            plan.intent = "clarify"
            return plan.to_dict()
        project_name = self._pick_project_name(text_norm, project_type, llm_plan)
        project_root = os.path.join(self.workspace_root, project_name)
        project_root = self._ensure_unique_root(project_root)
        project_name = os.path.basename(project_root)

        run_command, run_mode, entrypoint = self._infer_run(project_type)
        dependencies = self._infer_dependencies(project_type)
        install_commands = self._infer_install_commands(project_type)
        use_scaffold = self._infer_scaffold(text_norm, project_type, llm_plan)

        plan = Plan(
            user_request=user_input,
            project_name=project_name,
            project_root=project_root,
            project_type=project_type,
            run_command=run_command,
            run_mode=run_mode,
            use_scaffold=use_scaffold,
            install_commands=install_commands,
            ignore_install_errors=(project_type == "python_game"),
            memory_context=memory_context,
            memory_ids=memory_ids,
            use_existing=False,
            run_error="",
            intent="build",
            response=llm_response,
            dependencies=dependencies,
            entrypoint=entrypoint,
            description=self._describe(project_type),
        )
        return plan.to_dict()

    def _pick_project_type(self, text: str, llm_plan: Optional[Dict[str, object]]) -> str:
        allowed = {
            "python_cli",
            "python_game",
            "fastapi_api",
            "fastapi_react",
            "nextjs_app",
            "dotnet_console",
            "dotnet_webapi",
        }
        if llm_plan:
            value = str(llm_plan.get("project_type", "")).strip()
            if value in allowed:
                return value
        return ""

    def _pick_project_name(
        self,
        text: str,
        project_type: str,
        llm_plan: Optional[Dict[str, object]],
    ) -> str:
        if llm_plan:
            value = str(llm_plan.get("project_name", "")).strip()
            if value:
                return self._slugify(value)
        return "generated_project"

    def _infer_run(self, project_type: str):
        if project_type in ("fastapi_react", "fastapi_api"):
            return ["python", "backend/main.py"], "server", "backend/main.py"
        if project_type == "python_game":
            return ["python", "main.py"], "server", "main.py"
        if project_type == "nextjs_app":
            return ["npm", "run", "dev"], "server", "app/page.js"
        if project_type in ("dotnet_console", "dotnet_webapi"):
            return ["dotnet", "run"], "server" if project_type == "dotnet_webapi" else "oneshot", "Program.cs"
        return ["python", "main.py"], "oneshot", "main.py"

    def _infer_dependencies(self, project_type: str) -> List[str]:
        if project_type in ("fastapi_react", "fastapi_api"):
            return ["fastapi", "uvicorn"]
        if project_type == "python_game":
            return ["pygame"]
        return []

    def _infer_install_commands(self, project_type: str) -> List[List[str]]:
        if project_type in ("fastapi_react", "fastapi_api"):
            return [["python", "-m", "pip", "install", "-r", "requirements.txt"]]
        if project_type == "python_game":
            return []
        if project_type == "nextjs_app":
            return [["npm", "install"]]
        if project_type in ("dotnet_console", "dotnet_webapi"):
            return [["dotnet", "restore"]]
        return []

    def _infer_scaffold(
        self,
        text: str,
        project_type: str,
        llm_plan: Optional[Dict[str, object]],
    ) -> bool:
        if "manual" in text or "tu sinh" in text:
            return False
        if "scaffold" in text or "template" in text:
            return True

        if llm_plan:
            value = str(llm_plan.get("use_scaffold", "")).strip().lower()
            if value in ("on", "true", "yes"):
                return True
            if value in ("off", "false", "no"):
                return False

        if self.scaffold_mode == "on":
            return True
        if self.scaffold_mode == "off":
            return False
        return project_type in ("nextjs_app", "dotnet_console", "dotnet_webapi")

    def _describe(self, project_type: str) -> str:
        if project_type == "fastapi_react":
            return "FastAPI backend with a React CDN frontend"
        if project_type == "fastapi_api":
            return "FastAPI backend API"
        if project_type == "python_game":
            return "Python game with pygame fallback"
        if project_type == "nextjs_app":
            return "Next.js application"
        if project_type == "dotnet_console":
            return "C# console application"
        if project_type == "dotnet_webapi":
            return "ASP.NET Core minimal API"
        return "Python CLI application"

    def _slugify(self, value: str) -> str:
        value = re.sub(r"[^a-z0-9]+", "_", value.strip().lower())
        return value.strip("_") or "project"

    def _ensure_unique_root(self, project_root: str) -> str:
        if not os.path.exists(project_root):
            return project_root
        index = 2
        while True:
            candidate = f"{project_root}_{index}"
            if not os.path.exists(candidate):
                return candidate
            index += 1

    def _plan_with_llm(
        self,
        user_input: str,
        memory_context: str,
        conversation_context: str,
    ) -> Optional[Dict[str, object]]:
        memory_text = ""
        if memory_context:
            memory_text = f"\nRelated history:\n{memory_context}\n"
        conversation_text = ""
        if conversation_context.strip():
            conversation_text = f"\nRecent conversation context:\n{conversation_context}\n"
        prompt = (
            "Return JSON only. Keys: intent, response, project_type, project_name, use_scaffold, "
            "target_project, run_args. intent must be one of: chat, build, run, clarify. "
            "Use intent=build when the user asks to write/build/create/implement a program, app, "
            "script, API, or game (including: viet, tao, xay dung, lap trinh, chuong trinh). "
            "If intent=run, set target_project to the project name mentioned by the user. "
            "If the user provides a path, extract just the last folder name. "
            "If intent=run and the user provides parameters, put them in run_args as strings. "
            "If user greets or asks what you can do, intent=chat. "
            "If unclear, intent=clarify and ask for the missing info in response. "
            "If the user uses references like 'project tren', 'noi tren', 'do', 'nó', "
            "resolve them from the recent conversation context before asking clarification. "
            "Response must be non-empty. "
            "Allowed project_type: python_cli, python_game, fastapi_api, fastapi_react, nextjs_app, "
            "dotnet_console, dotnet_webapi. use_scaffold must be one of: on, off, auto. "
            f"User request: {user_input}"
            f"{memory_text}"
            f"{conversation_text}"
        )
        response = call_ollama(prompt, model=self.llm_model, host=self.llm_host)
        return load_json_from_text(response)

    def _extract_llm_response(self, llm_plan: Optional[Dict[str, object]]) -> str:
        if not llm_plan:
            return ""
        value = llm_plan.get("response")
        if isinstance(value, str):
            return value.strip()
        return ""

    def _extract_llm_intent(self, llm_plan: Optional[Dict[str, object]]) -> str:
        if not llm_plan:
            return ""
        value = llm_plan.get("intent")
        if isinstance(value, str):
            intent = value.strip().lower()
            if intent in ("chat", "build", "run", "clarify"):
                return intent
        return ""

    def _extract_target_project(self, llm_plan: Optional[Dict[str, object]]) -> str:
        if not llm_plan:
            return ""
        raw = llm_plan.get("target_project") or llm_plan.get("project_name")
        if isinstance(raw, str) and raw.strip():
            text = raw.strip()
            if "/" in text or "\\" in text:
                text = os.path.basename(text.replace("\\", "/"))
            return self._slugify(text)
        return ""

    def _extract_run_args(self, llm_plan: Optional[Dict[str, object]]) -> List[str]:
        if not llm_plan:
            return []
        value = llm_plan.get("run_args")
        if isinstance(value, list):
            return [str(item) for item in value if str(item).strip()]
        return []

    def _default_help_response(self) -> str:
        return "Toi co the tao project (vd: build a todo app) hoac chay project (run project <name>)."

    def _plan_chat_response(
        self,
        user_input: str,
        response: str,
        memory_context: str,
        memory_ids: List[str],
    ) -> Plan:
        return Plan(
            user_request=user_input,
            project_name="",
            project_root=self.workspace_root,
            project_type="chat",
            run_command=[],
            run_mode="oneshot",
            use_scaffold=False,
            install_commands=[],
            ignore_install_errors=False,
            memory_context=memory_context,
            memory_ids=memory_ids,
            use_existing=True,
            run_error="",
            intent="chat",
            response=response,
            dependencies=[],
            entrypoint="",
            description="Chat response",
        )

    def _plan_existing_project(
        self,
        project_name: str,
        memory_context: str,
        memory_ids: List[str],
    ) -> Plan:
        project_root = os.path.join(self.workspace_root, project_name)
        if not os.path.exists(project_root):
            return Plan(
                user_request=f"run project {project_name}",
                project_name=project_name,
                project_root=project_root,
                project_type="existing_project",
                run_command=[],
                run_mode="oneshot",
                use_scaffold=False,
                install_commands=[],
                ignore_install_errors=False,
                memory_context=memory_context,
                memory_ids=memory_ids,
                use_existing=True,
                run_error=f"Project not found: {project_root}",
                dependencies=[],
                entrypoint="",
                description="Existing project run",
            )

        run_command, run_mode, entrypoint, install_commands, project_type = self._infer_existing_project(
            project_root
        )
        return Plan(
            user_request=f"run project {project_name}",
            project_name=project_name,
            project_root=project_root,
            project_type=project_type,
            run_command=run_command,
            run_mode=run_mode,
            use_scaffold=False,
            install_commands=install_commands,
            ignore_install_errors=False,
            memory_context=memory_context,
            memory_ids=memory_ids,
            use_existing=True,
            run_error="",
            dependencies=[],
            entrypoint=entrypoint,
            description="Existing project run",
        )

    def _infer_existing_project(
        self,
        project_root: str,
    ) -> Tuple[List[str], str, str, List[List[str]], str]:
        package_json = os.path.join(project_root, "package.json")
        backend_main = os.path.join(project_root, "backend", "main.py")
        main_py = os.path.join(project_root, "main.py")
        requirements = os.path.join(project_root, "requirements.txt")

        csproj = ""
        for name in os.listdir(project_root):
            if name.lower().endswith(".csproj"):
                csproj = os.path.join(project_root, name)
                break

        if os.path.exists(package_json):
            return ["npm", "run", "dev"], "server", "package.json", [["npm", "install"]], "nextjs_app"

        if csproj:
            mode = "server" if "web" in os.path.basename(csproj).lower() else "oneshot"
            project_type = "dotnet_webapi" if mode == "server" else "dotnet_console"
            return ["dotnet", "run"], mode, os.path.basename(csproj), [["dotnet", "restore"]], project_type

        if os.path.exists(backend_main):
            install = [["python", "-m", "pip", "install", "-r", "requirements.txt"]] if os.path.exists(requirements) else []
            return ["python", "backend/main.py"], "server", "backend/main.py", install, "fastapi_api"

        if os.path.exists(main_py):
            install = [["python", "-m", "pip", "install", "-r", "requirements.txt"]] if os.path.exists(requirements) else []
            return ["python", "main.py"], "oneshot", "main.py", install, "python_cli"

        return ["python", "main.py"], "oneshot", "main.py", [], "python_cli"

    def _normalize_text(self, text: str) -> str:
        return (
            unicodedata.normalize("NFKD", text)
            .encode("ascii", "ignore")
            .decode("ascii")
        )

    def _memory_context(self, user_input: str) -> Tuple[str, List[str]]:
        if not self.history_root:
            return "", []
        entries = search_history(self.history_root, user_input, limit=self.memory_top_k)
        if not entries:
            return "", []
        lines = []
        ids = []
        for entry in entries:
            entry_id = entry.get("id")
            summary = entry.get("summary") or ""
            project_type = entry.get("project_type") or ""
            status = entry.get("status") or ""
            if entry_id:
                ids.append(entry_id)
            line = f"- {entry_id} | {project_type} | {status} | {summary}"
            lines.append(line)
        return "\n".join(lines), ids
