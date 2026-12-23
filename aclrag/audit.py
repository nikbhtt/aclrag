"""Leak tests, ACL drift between index and source, and audits of retrieval logs."""
from __future__ import annotations

from .acl import can_read, check
from .index import Index
from .model import ACL, Document, User
from .retrieve import MODES, search


def source_acls(docs: list[Document]) -> dict[str, ACL]:
    return {d.id: d.acl for d in docs}


def _violation(user: User, doc_id: str, truth: dict[str, ACL]) -> str | None:
    acl = truth.get(doc_id)
    if acl is None:
        return "document no longer exists in the source"
    ok, why = check(user, acl)
    return None if ok else why


def leak_test(index: Index, users: list[User], queries: list[str], truth: dict[str, ACL],
              k: int = 5, modes: tuple[str, ...] = MODES) -> dict:
    """Run every query as every user in every mode; check each hit against the source ACLs."""
    out: dict = {"k": k, "users": len(users), "queries": len(queries), "modes": {}}
    pre_counts: dict[tuple[str, str], int] = {}
    for mode in modes:
        leaks, returned, short = [], 0, 0
        for u in users:
            for q in queries:
                hits = search(index, u, q, k, mode)
                returned += len(hits)
                if mode == "prefilter":
                    pre_counts[(u.id, q)] = len(hits)
                elif mode == "postfilter" and (u.id, q) in pre_counts and len(hits) < pre_counts[(u.id, q)]:
                    short += 1
                for h in hits:
                    why = _violation(u, h.chunk.doc_id, truth)
                    if why:
                        leaks.append({"user": u.id, "query": q, "chunk": h.chunk.id, "reason": why})
        out["modes"][mode] = {
            "leaks": len(leaks),
            "results_returned": returned,
            "queries_with_fewer_results_than_prefilter": short if mode == "postfilter" else None,
            "leak_examples": leaks[:20],
        }
    return out


def drift(index: Index, docs: list[Document], users: list[User]) -> list[dict]:
    """Chunks whose ACL snapshot no longer matches the source document.

    over-permissive (high): someone can read the chunk via the index but not via
    the source. under-permissive (low): the index hides it from someone allowed.
    """
    truth = source_acls(docs)
    out = []
    seen: set[str] = set()
    for c in index.chunks:
        src = truth.get(c.doc_id)
        if src == c.acl:
            continue
        if src is None:
            readers = sorted(u.id for u in users if can_read(u, c.acl))
            kind = "deleted-but-indexed"
            gained, lost = readers, []
        else:
            gained = sorted(u.id for u in users if can_read(u, c.acl) and not can_read(u, src))
            lost = sorted(u.id for u in users if can_read(u, src) and not can_read(u, c.acl))
            kind = "acl-changed"
        key = c.doc_id
        if key in seen:
            continue
        seen.add(key)
        sev = "high" if gained else ("low" if lost else "info")
        out.append({"doc_id": c.doc_id, "kind": kind, "severity": sev,
                    "chunks": sum(1 for x in index.chunks if x.doc_id == c.doc_id),
                    "index_allows_but_source_denies": gained, "source_allows_but_index_denies": lost})
    indexed = {c.doc_id for c in index.chunks}
    for d in docs:
        if d.id not in indexed:
            out.append({"doc_id": d.id, "kind": "not-indexed", "severity": "info", "chunks": 0,
                        "index_allows_but_source_denies": [], "source_allows_but_index_denies": []})
    order = {"high": 0, "low": 1, "info": 2}
    return sorted(out, key=lambda r: (order[r["severity"]], r["doc_id"]))


def audit_log(entries: list[dict], users: dict[str, User], truth: dict[str, ACL]) -> list[dict]:
    """Check a retrieval log ({user, chunk_ids:[doc#n]}) against current source ACLs."""
    out = []
    for n, e in enumerate(entries, start=1):
        u = users.get(e.get("user", ""))
        if u is None:
            out.append({"entry": n, "user": e.get("user"), "chunk": None, "reason": "unknown user"})
            continue
        for cid in e.get("chunk_ids", []):
            why = _violation(u, cid.split("#", 1)[0], truth)
            if why:
                out.append({"entry": n, "user": u.id, "chunk": cid, "reason": why})
    return out
