from pathlib import Path


def write_file(path: str, content: str) -> None:
    file_path = Path(path)
    if file_path.parent:
        file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(content, encoding="utf-8")


def read_file(path: str) -> str:
    return Path(path).read_text(encoding="utf-8")


def file_exists(path: str) -> bool:
    return Path(path).exists()