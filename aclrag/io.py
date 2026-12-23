from __future__ import annotations

import json
from pathlib import Path

from .model import Document, User


def _load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_docs(path) -> list[Document]:
    return [Document.from_dict(d) for d in _load(path)]


def load_users(path) -> list[User]:
    return [User.from_dict(u) for u in _load(path)]


def load_queries(path) -> list[str]:
    return [ln.strip() for ln in Path(path).read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.startswith("#")]


def load_jsonl(path) -> list[dict]:
    return [json.loads(ln) for ln in Path(path).read_text(encoding="utf-8").splitlines() if ln.strip()]
