from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Optional

DEFAULT_CACHE = Path("data/.cache/responses.json")


class ResponseCache:
    def __init__(self, path: Path = DEFAULT_CACHE, enabled: bool = True) -> None:
        self.path = Path(path)
        self.enabled = enabled
        self.entries: dict[str, str] = {}
        if self.enabled and self.path.exists():
            try:
                self.entries = json.loads(self.path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                self.entries = {}

    @staticmethod
    def key(model: str, prompt: str, message: str) -> str:
        digest = hashlib.sha256()
        for part in (model, prompt, message):
            digest.update(part.encode("utf-8"))
            digest.update(b"\x00")
        return digest.hexdigest()

    def get(self, key: str) -> Optional[str]:
        return self.entries.get(key) if self.enabled else None

    def set(self, key: str, value: str) -> None:
        if not self.enabled:
            return
        self.entries[key] = value
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.entries, ensure_ascii=False), encoding="utf-8")

    def __len__(self) -> int:
        return len(self.entries)

    def __bool__(self) -> bool:
        return True
