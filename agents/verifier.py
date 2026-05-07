from pathlib import Path
from typing import Any, Dict, List


class VerifierAgent:
    def run(self, plan: Dict[str, Any], spec: Dict[str, Any], build: Dict[str, Any]) -> Dict[str, Any]:
        issues: List[str] = []
        files = self._extract_files(build)
        required_files = spec.get("file_structure") if isinstance(spec.get("file_structure"), list) else []
        project_root = plan.get("project_root") or ""
        root_path = Path(project_root) if project_root else None

        for path in required_files:
            if path in files:
                continue
            if root_path and (root_path / path).exists():
                continue
            issues.append(f"Missing required file: {path}")

        requirements_text = files.get("requirements.txt", "")
        for dep in spec.get("dependencies", []) if isinstance(spec.get("dependencies"), list) else []:
            if dep and dep not in requirements_text:
                issues.append(f"Missing dependency in requirements.txt: {dep}")

        if "README.md" in required_files and "README.md" not in files:
            issues.append("README.md is required but missing")

        return {
            "ok": len(issues) == 0,
            "issues": issues,
            "summary": "OK" if not issues else f"{len(issues)} issue(s) found",
        }

    def _extract_files(self, build: Dict[str, Any]) -> Dict[str, str]:
        if not isinstance(build, dict):
            return {}
        if "files" in build and isinstance(build.get("files"), dict):
            return build.get("files", {})
        return build
