import argparse
import json
import os

from tools.history_tool import find_entry, search_history, summarize_history

from core.orchestrator import Orchestrator
from agents.planner import PlannerAgent
from agents.builder import BuilderAgent
from agents.runner import RunnerAgent
from agents.debugger import DebuggerAgent
from agents.file_agent import FileAgent
from agents.git_agent import GitAgent


def build_agents(
    workspace_root: str,
    use_llm: bool,
    llm_model: str,
    llm_host: str,
    scaffold_mode: str,
    history_root: str,
):
    return {
        "planner": PlannerAgent(
            workspace_root=workspace_root,
            use_llm=use_llm,
            llm_model=llm_model,
            llm_host=llm_host,
            scaffold_mode=scaffold_mode,
            history_root=history_root,
        ),
        "builder": BuilderAgent(
            use_llm=use_llm,
            llm_model=llm_model,
            llm_host=llm_host,
        ),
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


def _confirm(prompt: str) -> bool:
    try:
        answer = input(prompt).strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False
    return answer in ("y", "yes")


def main():
    parser = argparse.ArgumentParser(description="Devin-like autonomous dev system")
    parser.add_argument("--workspace", default="workspace", help="Workspace root")
    parser.add_argument("--request", default="", help="Single request to run and exit")
    parser.add_argument(
        "--llm",
        default="auto",
        choices=("auto", "on", "off"),
        help="Use Ollama for planning/building (auto/on/off)",
    )
    parser.add_argument(
        "--llm-model",
        default="gemma4:latest",
        help="Ollama model name",
    )
    parser.add_argument(
        "--llm-host",
        default="http://localhost:11434",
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
    )
    orchestrator = Orchestrator(
        agents,
        auto_approve=args.auto_approve,
        history_path=history_path,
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
        print(result)
        return

    if args.request:
        result = orchestrator.run(args.request)
        print(result)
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
            entry_id = user_input.split(maxsplit=1)[1].strip()
            entry = find_entry(history_path, entry_id)
            if not entry:
                print("History entry not found")
                continue
            plan = entry.get("plan") or {}
            if _confirm("Run existing project only? (y/n): "):
                result = orchestrator.run_from_plan(plan, rebuild=False, resumed_from=entry.get("id"))
            else:
                result = orchestrator.run(plan.get("user_request", ""), resumed_from=entry.get("id"))
            print(result)
            continue

        result = orchestrator.run(user_input)
        print(result)


if __name__ == "__main__":
    main()