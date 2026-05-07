import json
import re
from typing import Any, Dict, List, Optional

from tools.llm_tool import call_ollama, load_json_from_text


class SpecAgent:
    def __init__(
        self,
        use_llm: bool = False,
        llm_model: str = "gemma4:latest",
        llm_host: str = "http://localhost:11434",
        engine_pref: str = "auto",
        max_features: int = 8,
    ):
        self.use_llm = use_llm
        self.llm_model = llm_model
        self.llm_host = llm_host
        self.engine_pref = engine_pref
        self.max_features = max_features

    def run(self, plan: Dict[str, Any]) -> Dict[str, Any]:
        spec = None
        if self.use_llm:
            spec = self._spec_with_llm(plan)
        return self._normalize_spec(plan, spec or {})

    def _spec_with_llm(self, plan: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        request = plan.get("user_request", "")
        prompt = (
            "Return JSON only. Keys: summary, engine, features, requirements, file_structure, "
            "entrypoint, run_command, dependencies, needs_clarification, questions, response, "
            "complexity_score.\n"
            "engine must be one of: auto, ursina, pygame.\n"
            f"User request: {request}"
        )
        response = call_ollama(prompt, model=self.llm_model, host=self.llm_host)
        return load_json_from_text(response)

    def _normalize_spec(self, plan: Dict[str, Any], spec: Dict[str, Any]) -> Dict[str, Any]:
        request = plan.get("user_request", "")
        features = self._extract_features(request)
        engine = self._choose_engine(request, spec.get("engine"))

        file_structure = self._as_list(spec.get("file_structure"))
        project_type = self._as_text(spec.get("project_type")) or plan.get("project_type", "")
        if engine in ("ursina", "pygame"):
            project_type = "python_game"
        project_name = self._as_text(plan.get("project_name")) or "app"
        if not file_structure:
            if project_type == "python_game" and engine == "ursina":
                file_structure = [
                    "README.md",
                    "requirements.txt",
                    "main.py",
                    "game/__init__.py",
                    "game/config.py",
                    "game/blocks.py",
                    "game/player.py",
                    "game/world.py",
                    "game/save.py",
                    "game/ui.py",
                ]
            elif project_type == "python_game":
                file_structure = ["README.md", "requirements.txt", "main.py"]
            elif project_type in ("fastapi_api", "fastapi_react"):
                file_structure = ["README.md", "requirements.txt", "backend/main.py"]
            elif project_type in ("dotnet_console", "dotnet_webapi"):
                file_structure = [
                    "README.md",
                    f"{project_name}.csproj",
                    "Program.cs",
                ]
            elif project_type == "nextjs_app":
                file_structure = ["README.md"]
            else:
                file_structure = ["README.md", "requirements.txt", "main.py"]

        spec_out = {
            "summary": self._as_text(spec.get("summary")) or self._default_summary(request),
            "engine": engine,
            "features": self._as_list(spec.get("features")) or features,
            "requirements": self._as_list(spec.get("requirements")) or features,
            "file_structure": file_structure,
            "entrypoint": self._as_text(spec.get("entrypoint")) or plan.get("entrypoint", "main.py"),
            "run_command": spec.get("run_command") if isinstance(spec.get("run_command"), list) else plan.get("run_command", []),
            "dependencies": self._as_list(spec.get("dependencies"))
            or self._engine_dependencies(engine, plan.get("dependencies", [])),
            "needs_clarification": self._as_bool(spec.get("needs_clarification")),
            "questions": self._as_list(spec.get("questions")),
            "response": self._as_text(spec.get("response")),
            "complexity_score": self._as_int(spec.get("complexity_score")),
            "project_type": project_type,
        }

        spec_out["dependencies"] = self._filter_dependencies(spec_out.get("dependencies", []))

        if engine in ("ursina", "pygame"):
            spec_out["project_type"] = "python_game"
            spec_out["file_structure"] = self._game_structure(spec_out["file_structure"])

        spec_out = self._apply_complexity_rules(spec_out, request)
        return spec_out

    def _apply_complexity_rules(self, spec: Dict[str, Any], request: str) -> Dict[str, Any]:
        feature_count = len(spec.get("features", []))
        complexity = spec.get("complexity_score")
        if complexity is None:
            complexity = feature_count
        spec["complexity_score"] = complexity

        if not isinstance(spec.get("needs_clarification"), bool):
            length_score = len(request.split())
            comma_score = request.count(",")
            spec["needs_clarification"] = (
                complexity >= self.max_features
                or length_score >= 120
                or comma_score >= 8
            )

        if spec.get("needs_clarification"):
            questions = spec.get("questions") or self._default_questions()
            spec["questions"] = questions
            if not spec.get("response"):
                spec["response"] = (
                    "Yeu cau rat lon. Hay lam ro pham vi MVP truoc. "
                    "Cau hoi: " + " | ".join(questions)
                )
        else:
            if not spec.get("response"):
                spec["response"] = "Da hieu yeu cau. Bat dau thiet ke va sinh ma."

        return spec

    def _choose_engine(self, request: str, engine: Optional[str]) -> str:
        if self.engine_pref in ("ursina", "pygame"):
            return self.engine_pref
        if isinstance(engine, str) and engine in ("ursina", "pygame"):
            return engine
        lowered = request.lower()
        if any(keyword in lowered for keyword in ("game", "voxel", "minecraft", "pygame", "ursina", "3d")):
            return "ursina"
        return "auto"

    def _engine_dependencies(self, engine: str, defaults: List[str]) -> List[str]:
        deps = list(defaults)
        if engine == "ursina" and "ursina" not in deps:
            deps.append("ursina")
        if engine == "pygame" and "pygame" not in deps:
            deps.append("pygame")
        return deps

    def _extract_features(self, request: str) -> List[str]:
        keywords = {
            "api": "api endpoints",
            "cli": "cli interface",
            "web": "web ui",
            "database": "database storage",
            "auth": "authentication",
            "cache": "caching",
            "test": "tests",
            "deploy": "deployment",
            "voxel": "voxel world",
            "procedural": "procedural generation",
            "mining": "mining",
            "crafting": "crafting",
            "inventory": "inventory",
            "block": "block placement",
            "chunk": "chunk loading",
            "day": "day/night cycle",
            "night": "day/night cycle",
            "mobs": "mobs AI",
            "ai": "mobs AI",
            "save": "save/load",
            "load": "save/load",
            "physics": "basic physics",
            "first-person": "first-person controller",
            "fps": "fps optimization",
        }
        lowered = request.lower()
        tokens = re.findall(r"[a-z0-9]+", lowered)
        token_set = set(tokens)
        token_only = {
            "api",
            "cli",
            "web",
            "auth",
            "cache",
            "test",
            "deploy",
            "ai",
            "save",
            "load",
            "day",
            "night",
            "physics",
        }
        features = []
        for key, label in keywords.items():
            if key in token_only:
                if key in token_set and label not in features:
                    features.append(label)
            else:
                if key in lowered and label not in features:
                    features.append(label)
        return features

    def _filter_dependencies(self, deps: List[str]) -> List[str]:
        cleaned: List[str] = []
        for dep in deps:
            if not isinstance(dep, str):
                continue
            value = dep.strip()
            if not value:
                continue
            lowered = value.lower()
            if "standard library" in lowered:
                continue
            if "(" in value or ")" in value:
                continue
            if " " in value:
                continue
            cleaned.append(value)
        return cleaned

    def _default_questions(self) -> List[str]:
        return [
            "MVP can nhung chuc nang nao?",
            "Rang buoc ve thoi gian/chi phi/tai nguyen?",
            "Uu tien phan nao truoc (features, hieu nang, giao dien)?",
        ]

    def _game_structure(self, base: List[str]) -> List[str]:
        structure = list(base)
        for path in (
            "game/__init__.py",
            "game/app.py",
            "game/world.py",
            "game/player.py",
            "game/chunk.py",
            "game/storage.py",
        ):
            if path not in structure:
                structure.append(path)
        return structure

    def _default_summary(self, request: str) -> str:
        text = request.strip().replace("\n", " ")
        return text[:300]

    def _as_list(self, value: Any) -> List[str]:
        if isinstance(value, list):
            return [str(item) for item in value if str(item).strip()]
        return []

    def _as_text(self, value: Any) -> str:
        if isinstance(value, str):
            return value.strip()
        return ""

    def _as_bool(self, value: Any) -> Optional[bool]:
        if isinstance(value, bool):
            return value
        return None

    def _as_int(self, value: Any) -> Optional[int]:
        if isinstance(value, int):
            return value
        return None
