"""File storage for uploaded PDFs and atomic JSON helpers shared by the repositories."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from enum import Enum
from pathlib import Path
from typing import Any


def write_json_atomic(path: Path, payload: Any) -> None:
    """Write JSON via a temp file + rename so a crash never leaves a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=_default), encoding="utf-8")
    tmp.replace(path)


def read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _default(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, tuple):
        return list(value)
    raise TypeError(f"Not JSON serialisable: {type(value)}")


class FileStorage:
    """Stores annual-report PDFs under ``<root>/<company_id>/<file name>``."""

    def __init__(self, root: str) -> None:
        self._root = Path(root)

    def store_bytes(self, company_id: str, file_name: str, content: bytes) -> str:
        target = self._target(company_id, file_name)
        target.write_bytes(content)
        return str(target)

    def store_file(self, company_id: str, source_path: str) -> str:
        source = Path(source_path)
        target = self._target(company_id, source.name)
        if source.resolve() != target.resolve():
            shutil.copyfile(source, target)
        return str(target)

    @staticmethod
    def sha256(path: str) -> str:
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
        return digest.hexdigest()

    def _target(self, company_id: str, file_name: str) -> Path:
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(file_name).name)
        folder = self._root / re.sub(r"[^A-Za-z0-9_-]+", "_", company_id)
        folder.mkdir(parents=True, exist_ok=True)
        return folder / safe_name
