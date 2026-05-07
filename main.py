import argparse
import json
import os
import shutil

from tools.history_tool import (
    DEFAULT_MAX_AGE_DAYS,
    DEFAULT_MAX_ENTRIES,
    find_entry,
    search_history,
    summarize_history,
)
from tools.terminal_tool import run_command

from core.orchestrator import Orchestrator
from agents.planner import PlannerAgent
from agents.builder import BuilderAgent
from agents.runner import RunnerAgent
from agents.debugger import DebuggerAgent
from agents.file_agent import FileAgent
from agents.git_agent import GitAgent
from agents.spec_agent import SpecAgent
from agents.verifier import VerifierAgent


def build_agents(
    workspace_root: str,
    use_llm: bool,
    llm_model: str,
    llm_host: str,
    scaffold_mode: str,
    history_root: str,
    memory_top_k: int,
):
    return {
        "planner": PlannerAgent(
            workspace_root=workspace_root,
            use_llm=use_llm,
            llm_model=llm_model,
            llm_host=llm_host,
            scaffold_mode=scaffold_mode,
            history_root=history_root,
            memory_top_k=memory_top_k,
        ),
        "spec": SpecAgent(
            use_llm=use_llm,
            llm_model=llm_model,
            llm_host=llm_host,
            engine_pref="auto",
        ),
        "builder": BuilderAgent(
            use_llm=use_llm,
            llm_model=llm_model,
            llm_host=llm_host,
        ),
        "verifier": VerifierAgent(),
        "runner": RunnerAgent(),
        "debugger": DebuggerAgent(),
        "file": FileAgent(workspace_root=workspace_root),
        "git": GitAgent(),
    }


def _print_history(history_path: str, limit: int = 10) -> None:
    entries = summarize_history(history_path, limit=limit)
    if not entries:
        print("No history yet")
        return
    print("Recent sessions:")
    for entry in entries:
        line = (
            f"{entry.get('id')} | {entry.get('created_at')} | "
            f"{entry.get('project_type')} | {entry.get('project_name')} | {entry.get('status')}"
        )
        print("  ", line)


def _search_history(history_path: str, query: str, limit: int = 5) -> None:
    entries, notice = search_history(history_path, query, limit=limit, include_notice=True)
    if notice:
        print(notice)
    if not entries:
        print("No history matches")
        return
    print("Search results:")
    for entry in entries:
        line = (
            f"{entry.get('id')} | {entry.get('created_at')} | "
            f"{entry.get('project_type')} | {entry.get('project_name')} | {entry.get('status')}"
        )
        print("  ", line)
        summary = entry.get("summary")
        if summary:
            print("     ", summary)


def _print_entry(entry: dict) -> None:
    print(json.dumps(entry, indent=2))


def _print_result(result: dict) -> None:
    plan = result.get("plan", {})
    payload = result.get("result", {})
    if plan.get("intent") in ("chat", "clarify") and payload.get("stdout"):
        prefix = plan.get("response_prefix", "")
        if prefix:
            print(f"{prefix} {payload.get('stdout')}")
        else:
            print(payload.get("stdout"))
        return
    trace = result.get("trace") or []
    if trace:
        for item in trace:
            stage = item.get("stage", "Step")
            detail = item.get("detail", "")
            print(f"{stage}: {detail}")
    print(result)


def _confirm(prompt: str) -> bool:
    try:
        answer = input(prompt).strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False
    return answer in ("y", "yes")


def _resolve_picker(preference: str) -> str:
    if preference in ("gum", "fzf"):
        return preference if shutil.which(preference) else ""
    if shutil.which("gum"):
        return "gum"
    if shutil.which("fzf"):
        return "fzf"
    return ""


def _pick_history_entry(history_path: str, limit: int, picker_preference: str) -> str:
    entries = summarize_history(history_path, limit=limit)
    if not entries:
        print("No history yet")
        return ""

    picker = _resolve_picker(picker_preference)
    if not picker:
        if picker_preference in ("gum", "fzf"):
            print(f"Picker '{picker_preference}' not found in PATH.")
        else:
            print("No TUI picker found. Install gum or fzf to use :pick.")
        print("Suggested installs on Windows:")
        print("  - winget install charmbracelet.gum")
        print("  - winget install junegunn.fzf")
        return ""

    lines = []
    for entry in entries:
        line = (
            f"{entry.get('id')} | {entry.get('created_at')} | "
            f"{entry.get('project_type')} | {entry.get('project_name')} | {entry.get('status')}"
        )
        lines.append(line)

    input_text = "\n".join(lines) + "\n"
    if picker == "gum":
        result = run_command(["gum", "choose"], input_text=input_text)
    else:
        result = run_command(["fzf", "--prompt", "Select session> "], input_text=input_text)

    if result.get("returncode") != 0:
        print("Selection cancelled")
        return ""
    choice = (result.get("stdout") or "").strip().splitlines()
    if not choice:
        return ""
    return choice[0].split(" | ", maxsplit=1)[0].strip()


def main():
    parser = argparse.ArgumentParser(description="Devin-like autonomous dev system")
    default_llm_host = os.environ.get("OLLAMA_HOST", "http://100.111.111.100:11434")
    parser.add_argument("--workspace", default="workspace", help="Workspace root")
    parser.add_argument("--request", default="", help="Single request to run and exit")
    parser.add_argument(
        "--llm",
        default="on",
        choices=("auto", "on", "off"),
        help="Use Ollama for planning/building (auto/on/off)",
    )
    parser.add_argument(
        "--llm-model",
        default="gemma4:e4b",
        help="Ollama model name",
    )
    parser.add_argument(
        "--llm-host",
        default=default_llm_host,
        help="Ollama host URL",
    )
    parser.add_argument(
        "--scaffold",
        default="auto",
        choices=("auto", "on", "off"),
        help="Use official scaffolds for frameworks (auto/on/off)",
    )
    parser.add_argument(
        "--auto-approve",
        action="store_true",
        help="Skip confirmation prompts",
    )
    parser.add_argument(
        "--history",
        default="",
        choices=("", "list"),
        help="History actions",
    )
    parser.add_argument(
        "--history-use",
        default="",
        help="Run a previous session by id",
    )
    parser.add_argument(
        "--history-mode",
        default="run",
        choices=("run", "full"),
        help="run: execute existing project, full: rebuild and run",
    )
    parser.add_argument(
        "--history-search",
        default="",
        help="Search history by text",
    )
    parser.add_argument(
        "--history-show",
        default="",
        help="Show full history entry by id",
    )
    parser.add_argument(
        "--history-pick",
        action="store_true",
        help="Pick a previous session using TUI (gum/fzf)",
    )
    parser.add_argument(
        "--history-picker",
        default="auto",
        choices=("auto", "gum", "fzf"),
        help="Choose which picker to use for TUI selection",
    )
    parser.add_argument(
        "--history-max-entries",
        type=int,
        default=DEFAULT_MAX_ENTRIES,
        help="Max history entries to keep",
    )
    parser.add_argument(
        "--history-max-age",
        type=int,
        default=DEFAULT_MAX_AGE_DAYS,
        help="Max history age in days",
    )
    parser.add_argument(
        "--history-top-k",
        type=int,
        default=3,
        help="Number of history items to feed into planning",
    )
    parser.add_argument(
        "--show-response",
        action="store_true",
        default=True,
        help="Show LLM response output",
    )
    parser.add_argument(
        "--no-show-response",
        dest="show_response",
        action="store_false",
        help="Hide LLM response output",
    )
    parser.add_argument(
        "--response-prefix",
        default="auto",
        help="Prefix for LLM response output (auto or templates like {project_name}:)",
    )
    args = parser.parse_args()

    use_llm = args.llm in ("auto", "on")
    history_path = os.path.join(args.workspace, ".agent_history")
    agents = build_agents(
        args.workspace,
        use_llm,
        args.llm_model,
        args.llm_host,
        args.scaffold,
        history_path,
        args.history_top_k,
    )
    orchestrator = Orchestrator(
        agents,
        auto_approve=args.auto_approve,
        history_path=history_path,
        history_max_entries=args.history_max_entries,
        history_max_age_days=args.history_max_age,
        show_response=args.show_response,
        response_prefix=args.response_prefix,
    )

    print("Dev System Started")

    if args.history == "list":
        _print_history(history_path)
        return

    if args.history_search:
        _search_history(history_path, args.history_search)
        return

    if args.history_show:
        entry = find_entry(history_path, args.history_show)
        if not entry:
            print("History entry not found")
            return
        _print_entry(entry)
        return

    if args.history_pick:
        entry_id = _pick_history_entry(history_path, args.history_max_entries, args.history_picker)
        if not entry_id:
            return
        entry = find_entry(history_path, entry_id)
        if not entry:
            print("History entry not found")
            return
        plan = entry.get("plan") or {}
        if args.history_mode == "full":
            result = orchestrator.run(plan.get("user_request", ""), resumed_from=entry.get("id"))
        else:
            result = orchestrator.run_from_plan(plan, rebuild=False, resumed_from=entry.get("id"))
        _print_result(result)
        return

    if args.history_use:
        entry = find_entry(history_path, args.history_use)
        if not entry:
            print("History entry not found")
            return
        plan = entry.get("plan") or {}
        if args.history_mode == "full":
            result = orchestrator.run(plan.get("user_request", ""), resumed_from=entry.get("id"))
        else:
            result = orchestrator.run_from_plan(plan, rebuild=False, resumed_from=entry.get("id"))
        _print_result(result)
        return

    if args.request:
        result = orchestrator.run(args.request)
        _print_result(result)
        return

    while True:
        try:
            user_input = input("\nRequest: ").strip()
        except (EOFError, KeyboardInterrupt):
            break

        if not user_input:
            continue
        if user_input.lower() in ("exit", "quit"):
            break

        if user_input.lower() == ":history":
            _print_history(history_path)
            continue

        if user_input.lower().startswith(":search "):
            query = user_input.split(maxsplit=1)[1].strip()
            _search_history(history_path, query)
            continue

        if user_input.lower().startswith(":show "):
            entry_id = user_input.split(maxsplit=1)[1].strip()
            entry = find_entry(history_path, entry_id)
            if not entry:
                print("History entry not found")
                continue
            _print_entry(entry)
            continue

        if user_input.lower().startswith(":use "):
            parts = user_input.split()
            entry_id = parts[1] if len(parts) > 1 else ""
            mode = parts[2].lower() if len(parts) > 2 else ""
            if not entry_id:
                print("Usage: :use <id> [run|full]")
                continue
            if entry_id in ("last", "latest"):
                recent = summarize_history(history_path, limit=1)
                if not recent:
                    print("No history yet")
                    continue
                entry_id = recent[-1].get("id") or ""
                if not entry_id:
                    print("History entry not found")
                    continue
            entry = find_entry(history_path, entry_id)
            if not entry:
                print("History entry not found")
                continue
            plan = entry.get("plan") or {}
            if mode == "run":
                result = orchestrator.run_from_plan(plan, rebuild=False, resumed_from=entry.get("id"))
            elif mode == "full":
                result = orchestrator.run(plan.get("user_request", ""), resumed_from=entry.get("id"))
            else:
                if _confirm("Run existing project only? (y/n): "):
                    result = orchestrator.run_from_plan(plan, rebuild=False, resumed_from=entry.get("id"))
                else:
                    result = orchestrator.run(plan.get("user_request", ""), resumed_from=entry.get("id"))
            _print_result(result)
            continue

        if user_input.lower().startswith(":pick "):
            picker_arg = user_input.split(maxsplit=1)[1].strip().lower()
            if picker_arg not in ("auto", "gum", "fzf"):
                print("Picker must be auto, gum, or fzf")
                continue
            entry_id = _pick_history_entry(history_path, args.history_max_entries, picker_arg)
            if not entry_id:
                continue
            entry = find_entry(history_path, entry_id)
            if not entry:
                print("History entry not found")
                continue
            plan = entry.get("plan") or {}
            if _confirm("Run existing project only? (y/n): "):
                result = orchestrator.run_from_plan(plan, rebuild=False, resumed_from=entry.get("id"))
            else:
                result = orchestrator.run(plan.get("user_request", ""), resumed_from=entry.get("id"))
            _print_result(result)
            continue

        if user_input.lower() == ":pick":
            entry_id = _pick_history_entry(history_path, args.history_max_entries, args.history_picker)
            if not entry_id:
                continue
            entry = find_entry(history_path, entry_id)
            if not entry:
                print("History entry not found")
                continue
            plan = entry.get("plan") or {}
            if _confirm("Run existing project only? (y/n): "):
                result = orchestrator.run_from_plan(plan, rebuild=False, resumed_from=entry.get("id"))
            else:
                result = orchestrator.run(plan.get("user_request", ""), resumed_from=entry.get("id"))
            _print_result(result)
            continue

        result = orchestrator.run(user_input)
        _print_result(result)


if __name__ == "__main__":
    main()
