import os
import re

from tools.file_tool import read_file, file_exists


class DebuggerAgent:
    def fix(self, plan, error_result):
        error = error_result.get("stderr", "")
        if not error:
            return {}

        fixes = {}
        missing_module = self._extract_missing_module(error)
        if missing_module:
            requirements = self._add_requirement(plan, missing_module)
            if requirements is not None:
                fixes["requirements.txt"] = requirements

        if "FileNotFoundError" in error and "data.json" in error:
            fixes["data.json"] = "[]\n"

        return fixes

    def _extract_missing_module(self, error: str):
        match = re.search(r"No module named ['\"]([a-zA-Z0-9_\.]+)['\"]", error)
        if not match:
            return None
        module = match.group(1).split(".")[0]
        return module

    def _add_requirement(self, plan, module: str):
        project_root = plan.get("project_root")
        if not project_root:
            return None

        req_path = os.path.join(project_root, "requirements.txt")
        lines = []
        if file_exists(req_path):
            content = read_file(req_path)
            lines = [line.strip() for line in content.splitlines() if line.strip()]

        if module not in lines:
            lines.append(module)

        if not lines:
            return ""
        return "\n".join(lines) + "\n"