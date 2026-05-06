import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_MAX_ENTRIES = 200
DEFAULT_MAX_AGE_DAYS = 90


def append_history(
    history_root: str,
    entry: Dict[str, Any],
    max_entries: int = DEFAULT_MAX_ENTRIES,
    max_age_days: int = DEFAULT_MAX_AGE_DAYS,
) -> str:
    if not history_root:
        return ""

    root = _history_root(history_root)
    root.mkdir(parents=True, exist_ok=True)
    sessions_dir = root / "sessions"
    sessions_dir.mkdir(parents=True, exist_ok=True)

    entry_id = entry.get("id") or uuid.uuid4().hex[:8]
    now = _now_iso()

    entry["id"] = entry_id
    entry.setdefault("created_at", now)
    entry["updated_at"] = now

    session_path = sessions_dir / f"{entry_id}.json"
    session_path.write_text(json.dumps(entry, indent=2), encoding="utf-8")

    index = load_index(history_root)
    index = [item for item in index if item.get("id") != entry_id]
    index_entry = _build_index_entry(entry)
    index.append(index_entry)

    index, removed = _prune_index(index, max_entries, max_age_days)
    save_index(history_root, index)
    _prune_sessions(sessions_dir, set(item.get("id") for item in index))

    _vector_upsert(history_root, entry_id, index_entry)
    for removed_id in removed:
        _vector_delete(history_root, removed_id)

    return entry_id


def find_entry(history_root: str, entry_id: str) -> Optional[Dict[str, Any]]:
    if not history_root or not entry_id:
        return None
    session_path = _history_root(history_root) / "sessions" / f"{entry_id}.json"
    if not session_path.exists():
        return None
    try:
        return json.loads(session_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def summarize_history(history_root: str, limit: int = 10) -> List[Dict[str, Any]]:
    entries = load_index(history_root)
    if not entries:
        return []
    entries = sorted(entries, key=lambda item: item.get("created_at", ""))
    return entries[-limit:]


def search_history(
    history_root: str,
    query: str,
    limit: int = 5,
    include_notice: bool = False,
) -> Any:
    entries = load_index(history_root)
    if not entries:
        return ([], "") if include_notice else []

    if not query:
        result = entries[-limit:]
        return (result, "") if include_notice else result

    if _vector_available():
        results, notice = _vector_search(history_root, query, limit)
        if results:
            return (results, notice) if include_notice else results
        notice = notice or "Vector search returned no results, using fallback search"
    else:
        notice = "Vector search unavailable. Install chromadb for better recall."

    scored = _fallback_search(entries, query)
    results = [item for _, item in scored[:limit]]
    return (results, notice) if include_notice else results


def load_index(history_root: str) -> List[Dict[str, Any]]:
    if not history_root:
        return []
    index_path = _history_root(history_root) / "index.json"
    if not index_path.exists():
        return []
    try:
        data = json.loads(index_path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return data
    except json.JSONDecodeError:
        return []
    return []


def save_index(history_root: str, entries: List[Dict[str, Any]]) -> None:
    if not history_root:
        return
    index_path = _history_root(history_root) / "index.json"
    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text(json.dumps(entries, indent=2), encoding="utf-8")


def _build_index_entry(entry: Dict[str, Any]) -> Dict[str, Any]:
    plan = entry.get("plan", {})
    result = entry.get("result", {})
    status = entry.get("status")
    if not status:
        status = "error" if result.get("error") else "ok"

    summary = _build_summary_text(plan, result, status)
    tags = _extract_tags(plan.get("user_request", ""), plan.get("project_type", ""))

    return {
        "id": entry.get("id"),
        "created_at": entry.get("created_at"),
        "updated_at": entry.get("updated_at"),
        "project_name": plan.get("project_name"),
        "project_type": plan.get("project_type"),
        "project_root": plan.get("project_root"),
        "status": status,
        "summary": summary,
        "tags": tags,
    }


def _build_summary_text(plan: Dict[str, Any], result: Dict[str, Any], status: str) -> str:
    request = (plan.get("user_request") or "").strip().replace("\n", " ")
    request = _truncate(request, 300)
    error = (result.get("stderr") or "").strip().replace("\n", " ")
    error = _truncate(error, 200)
    summary = (
        f"request: {request} | "
        f"project: {plan.get('project_type')} {plan.get('project_name')} | "
        f"status: {status}"
    )
    if error:
        summary += f" | error: {error}"
    return summary


def _extract_tags(request: str, project_type: str) -> List[str]:
    tokens = _tokenize(request)
    tags = []
    if project_type:
        tags.append(project_type)
    tags.extend(tokens[:8])
    return tags


def _fallback_search(entries: List[Dict[str, Any]], query: str) -> List[Tuple[int, Dict[str, Any]]]:
    query_tokens = set(_tokenize(query))
    scored = []
    for entry in entries:
        tokens = set(_tokenize(entry.get("summary", ""))) | set(entry.get("tags", []))
        score = len(query_tokens & tokens)
        if score > 0:
            scored.append((score, entry))
    scored.sort(key=lambda item: item[0], reverse=True)
    if not scored:
        entries = sorted(entries, key=lambda item: item.get("created_at", ""))
        return [(0, item) for item in entries]
    return scored


def _prune_index(
    entries: List[Dict[str, Any]],
    max_entries: int,
    max_age_days: int,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=max_age_days)
    kept: List[Dict[str, Any]] = []
    removed: List[str] = []

    for entry in entries:
        created = _parse_time(entry.get("created_at"))
        if created and created < cutoff:
            removed.append(entry.get("id"))
            continue
        kept.append(entry)

    kept = sorted(kept, key=lambda item: item.get("created_at", ""))
    if len(kept) > max_entries:
        overflow = kept[:-max_entries]
        removed.extend([item.get("id") for item in overflow])
        kept = kept[-max_entries:]

    return kept, removed


def _prune_sessions(sessions_dir: Path, keep_ids: set) -> None:
    if not sessions_dir.exists():
        return
    for path in sessions_dir.glob("*.json"):
        entry_id = path.stem
        if entry_id not in keep_ids:
            try:
                path.unlink()
            except OSError:
                continue


def _history_root(history_root: str) -> Path:
    return Path(history_root)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_time(value: Any) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def _tokenize(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."


def _vector_available() -> bool:
    try:
        import chromadb  # noqa: F401
    except ImportError:
        return False
    return True


def _vector_collection(history_root: str):
    import chromadb

    root = _history_root(history_root) / "vector_db"
    client = chromadb.PersistentClient(path=str(root))
    return client.get_or_create_collection(
        name="agent_history",
        embedding_function=_HashEmbeddingFunction(),
    )


def _vector_upsert(history_root: str, entry_id: str, index_entry: Dict[str, Any]) -> None:
    if not history_root or not entry_id or not _vector_available():
        return
    try:
        collection = _vector_collection(history_root)
        summary = index_entry.get("summary", "")
        metadata = {
            "project_type": index_entry.get("project_type"),
            "status": index_entry.get("status"),
            "project_name": index_entry.get("project_name"),
        }
        collection.upsert(ids=[entry_id], documents=[summary], metadatas=[metadata])
    except Exception:
        return


def _vector_delete(history_root: str, entry_id: str) -> None:
    if not history_root or not entry_id or not _vector_available():
        return
    try:
        collection = _vector_collection(history_root)
        collection.delete(ids=[entry_id])
    except Exception:
        return


def _vector_search(
    history_root: str,
    query: str,
    limit: int,
) -> Tuple[List[Dict[str, Any]], str]:
    try:
        collection = _vector_collection(history_root)
        response = collection.query(query_texts=[query], n_results=limit)
        ids = response.get("ids", [[]])[0]
        index = load_index(history_root)
        lookup = {item.get("id"): item for item in index}
        results = [lookup[item_id] for item_id in ids if item_id in lookup]
        return results, ""
    except Exception:
        return [], "Vector search failed, using fallback search"


class _HashEmbeddingFunction:
    def __init__(self, dims: int = 128):
        self.dims = dims

    def __call__(self, texts: List[str]) -> List[List[float]]:
        return [self._embed(text) for text in texts]

    def _embed(self, text: str) -> List[float]:
        tokens = _tokenize(text)
        vec = [0.0 for _ in range(self.dims)]
        for token in tokens:
            idx = _stable_hash(token) % self.dims
            vec[idx] += 1.0
        norm = sum(value * value for value in vec) ** 0.5
        if norm:
            vec = [value / norm for value in vec]
        return vec


def _stable_hash(token: str) -> int:
    value = 0
    for char in token:
        value = (value * 33 + ord(char)) % 1000003
    return value
