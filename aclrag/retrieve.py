"""Search with three filtering modes, so their trade-offs can be measured.

- prefilter: only chunks the user may read are ranked (the correct design).
- postfilter: rank everything, take top-k, then drop unreadable chunks. No leak,
  but the user gets fewer than k results whenever restricted chunks rank high.
- none: no filtering. Shown only to measure what would leak.
"""
from __future__ import annotations

from dataclasses import dataclass

from .acl import can_read
from .index import Index, tokenize
from .model import Chunk, User

MODES = ("prefilter", "postfilter", "none")


@dataclass
class Hit:
    chunk: Chunk
    score: float


def search(index: Index, user: User, query: str, k: int = 5, mode: str = "prefilter") -> list[Hit]:
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    q = tokenize(query)
    pool = range(len(index.chunks))
    if mode == "prefilter":
        pool = [i for i in pool if can_read(user, index.chunks[i].acl)]
    scored = [(index.score(i, q), i) for i in pool]
    scored = [(s, i) for s, i in scored if s > 0]
    scored.sort(key=lambda x: (-x[0], index.chunks[x[1]].id))
    top = [Hit(index.chunks[i], round(s, 4)) for s, i in scored[:k]]
    if mode == "postfilter":
        top = [h for h in top if can_read(user, h.chunk.acl)]
    return top
