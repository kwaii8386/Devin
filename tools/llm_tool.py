import json
import socket
import urllib.request
import urllib.error
from typing import Any, Dict, Optional


def call_ollama(prompt: str, model: str, host: str, timeout: int = 60) -> str:
    url = host.rstrip("/") + "/api/generate"
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
    }
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
            parsed = json.loads(body)
            return parsed.get("response", "")
    except (urllib.error.URLError, json.JSONDecodeError, socket.timeout, TimeoutError):
        return ""


def extract_json(text: str) -> Optional[str]:
    if not text:
        return None
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    return text[start : end + 1]


def load_json_from_text(text: str) -> Optional[Dict[str, Any]]:
    raw = extract_json(text)
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None
