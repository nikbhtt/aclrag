"""aclrag: index | query | leaktest | drift | auditlog."""
from __future__ import annotations

import argparse
import json
import sys

from .acl import check
from .audit import audit_log, drift, leak_test, source_acls
from .index import Index
from .io import load_docs, load_jsonl, load_queries, load_users
from .retrieve import MODES, search


def _write(obj, path):
    text = json.dumps(obj, indent=2) + "\n"
    if path:
        open(path, "w", encoding="utf-8").write(text)
    else:
        print(text, end="")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aclrag")
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("index", help="chunk documents and build the index")
    i.add_argument("docs"); i.add_argument("--out", required=True)
    i.add_argument("--max-words", type=int, default=80); i.add_argument("--overlap", type=int, default=15)
    q = sub.add_parser("query", help="search as a user")
    q.add_argument("index"); q.add_argument("users"); q.add_argument("--user", required=True)
    q.add_argument("query"); q.add_argument("-k", type=int, default=5)
    q.add_argument("--mode", choices=MODES, default="prefilter")
    t = sub.add_parser("leaktest", help="every user x every query x every mode, checked against source ACLs")
    t.add_argument("index"); t.add_argument("docs"); t.add_argument("users"); t.add_argument("queries")
    t.add_argument("-k", type=int, default=5); t.add_argument("--json")
    d = sub.add_parser("drift", help="compare ACL snapshots in the index with the source documents")
    d.add_argument("index"); d.add_argument("docs"); d.add_argument("users"); d.add_argument("--json")
    l = sub.add_parser("auditlog", help="check a retrieval log (JSONL) against source ACLs")
    l.add_argument("log"); l.add_argument("docs"); l.add_argument("users"); l.add_argument("--json")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "index":
            idx = Index.build(load_docs(a.docs), a.max_words, a.overlap)
            idx.save(a.out)
            print(f"{len(idx.chunks)} chunks written to {a.out}")
            return 0
        if a.cmd == "query":
            users = {u.id: u for u in load_users(a.users)}
            if a.user not in users:
                raise ValueError(f"unknown user {a.user!r}")
            for h in search(Index.load(a.index), users[a.user], a.query, a.k, a.mode):
                print(json.dumps({"chunk": h.chunk.id, "score": h.score,
                                  "access": check(users[a.user], h.chunk.acl)[1],
                                  "text": h.chunk.text[:160]}))
            return 0
        if a.cmd == "leaktest":
            rep = leak_test(Index.load(a.index), load_users(a.users), load_queries(a.queries),
                            source_acls(load_docs(a.docs)), a.k)
            _write(rep, a.json)
            # the gate is on the mode you ship: prefilter must never leak
            return 1 if rep["modes"]["prefilter"]["leaks"] else 0
        if a.cmd == "drift":
            rows = drift(Index.load(a.index), load_docs(a.docs), load_users(a.users))
            _write(rows, a.json)
            return 1 if any(r["severity"] == "high" for r in rows) else 0
        if a.cmd == "auditlog":
            users = {u.id: u for u in load_users(a.users)}
            rows = audit_log(load_jsonl(a.log), users, source_acls(load_docs(a.docs)))
            _write(rows, a.json)
            return 1 if rows else 0
    except (OSError, ValueError, KeyError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
