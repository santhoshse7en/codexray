"""Content-hash cache for incremental analysis."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


class AnalysisCache:
    def __init__(self, root: Path, enabled: bool = True) -> None:
        self.enabled = enabled
        self.dir = root / ".codexray" / "cache"
        if enabled:
            self.dir.mkdir(parents=True, exist_ok=True)
        self._index_path = self.dir / "index.json"
        self._index: dict[str, str] = {}
        if enabled and self._index_path.exists():
            try:
                self._index = json.loads(self._index_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                self._index = {}

    @staticmethod
    def file_hash(path: Path) -> str:
        h = hashlib.sha256()
        try:
            h.update(path.read_bytes())
        except OSError:
            return ""
        return h.hexdigest()

    def is_unchanged(self, path: Path) -> bool:
        if not self.enabled:
            return False
        key = str(path)
        return self._index.get(key) == self.file_hash(path)

    def update(self, path: Path) -> None:
        if not self.enabled:
            return
        self._index[str(path)] = self.file_hash(path)

    def get_json(self, key: str) -> Any | None:
        if not self.enabled:
            return None
        path = self.dir / f"{key}.json"
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def set_json(self, key: str, value: Any) -> None:
        if not self.enabled:
            return
        path = self.dir / f"{key}.json"
        path.write_text(json.dumps(value, indent=2, default=str), encoding="utf-8")

    def save(self) -> None:
        if not self.enabled:
            return
        self._index_path.write_text(json.dumps(self._index, indent=2), encoding="utf-8")
