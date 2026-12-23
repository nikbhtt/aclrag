"""Chunking and a small BM25 index, saved as plain JSON."""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path

from .model import ACL, Chunk, Document

_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = set("a an the and or of to in on for is are was be with by at as it this that from".split())


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOP]


def chunk_document(doc: Document, max_words: int = 80, overlap: int = 15) -> list[Chunk]:
    if overlap >= max_words:
        raise ValueError("overlap must be smaller than max_words")
    words = doc.text.split()
    chunks, start, n = [], 0, 0
    while start < len(words) or n == 0:
        piece = " ".join(words[start:start + max_words])
        chunks.append(Chunk(f"{doc.id}#{n}", doc.id, piece, doc.acl, tokenize(doc.title + " " + piece)))
        n += 1
        if start + max_words >= len(words):
            break
        start += max_words - overlap
    return chunks


class Index:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75):
        self.chunks = chunks
        self.k1, self.b = k1, b
        self.df: Counter[str] = Counter()
        for c in chunks:
            self.df.update(set(c.tokens))
        self.avgdl = (sum(len(c.tokens) for c in chunks) / len(chunks)) if chunks else 0.0
        self.tf = [Counter(c.tokens) for c in chunks]

    @classmethod
    def build(cls, docs: list[Document], max_words: int = 80, overlap: int = 15) -> "Index":
        ids = [d.id for d in docs]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate document ids")
        return cls([c for d in docs for c in chunk_document(d, max_words, overlap)])

    def score(self, i: int, query: list[str]) -> float:
        n = len(self.chunks)
        dl = len(self.chunks[i].tokens)
        s = 0.0
        for t in query:
            f = self.tf[i].get(t, 0)
            if not f:
                continue
            idf = math.log(1 + (n - self.df[t] + 0.5) / (self.df[t] + 0.5))
            s += idf * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / (self.avgdl or 1)))
        return s

    def save(self, path: str | Path) -> None:
        data = {"format": "aclrag-index/1", "chunks": [
            {"id": c.id, "doc_id": c.doc_id, "text": c.text, "acl": c.acl.to_dict(), "tokens": c.tokens}
            for c in self.chunks]}
        Path(path).write_text(json.dumps(data) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "Index":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if data.get("format") != "aclrag-index/1":
            raise ValueError(f"{path}: not an aclrag index")
        return cls([Chunk(c["id"], c["doc_id"], c["text"], ACL.from_dict(c["acl"]), c["tokens"])
                    for c in data["chunks"]])
