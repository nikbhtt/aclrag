import json
import subprocess
import sys
from pathlib import Path

import pytest

from aclrag.acl import check
from aclrag.audit import audit_log, drift, leak_test, source_acls
from aclrag.cli import main
from aclrag.index import Index, chunk_document
from aclrag.io import load_docs, load_queries, load_users
from aclrag.model import ACL, Document, User
from aclrag.retrieve import search

EX = Path(__file__).parent.parent / "examples"


@pytest.fixture(scope="module", autouse=True)
def examples():
    subprocess.run([sys.executable, str(EX / "make_examples.py")], check=True, capture_output=True)


def U(id, groups=(), tenant="acme", clearance="internal"):
    return User(id, tenant, tuple(groups), clearance)


def A(**kw):
    kw.setdefault("tenant", "acme")
    return ACL.from_dict(kw)


def test_access_rule_order():
    hr_conf = A(allow_groups=["hr"], classification="confidential")
    assert check(U("r", ["hr"], clearance="confidential"), hr_conf) == (True, "group allowed")
    assert check(U("r", ["hr"]), hr_conf)[1] == "needs confidential clearance"
    assert check(U("x", ["hr"], tenant="globex", clearance="restricted"), hr_conf)[1] == "other tenant"
    everyone = A(allow_groups=["*"], deny_groups=["contractors"], deny_users=["bob"])
    assert check(U("a", ["eng"]), everyone)[0]
    assert check(U("d", ["contractors"]), everyone)[1] == "group explicitly denied"
    assert check(U("bob", ["eng"]), A(allow_users=["bob"], deny_users=["bob"]))[1] == "user explicitly denied"
    assert check(U("a", ["eng"]), A(allow_groups=["hr"])) == (False, "not on any allow list")


def test_acl_validation():
    with pytest.raises(ValueError):
        A(classification="secret")
    with pytest.raises(ValueError):
        ACL.from_dict({"allow_groups": ["*"]})
    with pytest.raises(ValueError):
        User.from_dict({"id": "a", "tenant": "t", "clearance": "top"})


def test_chunking_overlap_and_acl_inheritance():
    acl = A(allow_groups=["*"])
    doc = Document("d", "T", " ".join(f"w{i}" for i in range(100)), acl)
    chunks = chunk_document(doc, max_words=40, overlap=10)
    assert [c.id for c in chunks] == ["d#0", "d#1", "d#2"]
    assert chunks[1].text.split()[0] == "w30"  # 40 - 10 overlap
    assert all(c.acl == acl for c in chunks)
    assert len(chunk_document(Document("e", "T", "", acl))) == 1
    with pytest.raises(ValueError):
        chunk_document(doc, max_words=10, overlap=10)


def test_prefilter_never_returns_unreadable_and_fills_k():
    docs = load_docs(EX / "docs.json")
    idx = Index.build(docs, 40, 8)
    asha = U("asha", ["eng"])
    hits = search(idx, asha, "salary band leave encashment", k=3, mode="prefilter")
    assert hits and all(check(asha, h.chunk.acl)[0] for h in hits)
    assert not any(h.chunk.doc_id == "salary-bands" for h in hits)
    unfiltered = search(idx, asha, "salary band leave encashment", k=3, mode="none")
    assert unfiltered[0].chunk.doc_id == "salary-bands"  # what would leak
    post = search(idx, asha, "salary band leave encashment", k=3, mode="postfilter")
    assert len(post) < len(hits)  # post-filtering loses results
    with pytest.raises(ValueError):
        search(idx, asha, "x", mode="sometimes")


def test_tenant_isolation_in_search():
    idx = Index.build(load_docs(EX / "docs.json"), 40, 8)
    lee = U("lee", ["eng"], tenant="globex", clearance="confidential")
    hits = search(idx, lee, "how many leave days can I carry forward", k=5)
    assert {h.chunk.doc_id for h in hits} == {"globex-leave"}


def test_leak_test_fresh_vs_stale_index():
    docs, users = load_docs(EX / "docs.json"), load_users(EX / "users.json")
    queries = load_queries(EX / "queries.txt")
    truth = source_acls(docs)
    fresh = leak_test(Index.build(docs, 40, 8), users, queries, truth)
    assert fresh["modes"]["prefilter"]["leaks"] == 0
    assert fresh["modes"]["postfilter"]["leaks"] == 0
    assert fresh["modes"]["none"]["leaks"] > 0
    assert fresh["modes"]["postfilter"]["queries_with_fewer_results_than_prefilter"] > 0
    stale_idx = Index.build(load_docs(EX / "docs_at_index_time.json"), 40, 8)
    stale = leak_test(stale_idx, users, queries, truth)
    reasons = {x["reason"] for x in stale["modes"]["prefilter"]["leak_examples"]}
    assert stale["modes"]["prefilter"]["leaks"] > 0  # correct filter, stale ACLs
    assert "group explicitly denied" in reasons or "not on any allow list" in reasons


def test_drift_classifies_changes():
    users = load_users(EX / "users.json")
    stale_idx = Index.build(load_docs(EX / "docs_at_index_time.json"), 40, 8)
    rows = {r["doc_id"]: r for r in drift(stale_idx, load_docs(EX / "docs.json"), users)}
    assert rows["acquisition-memo"]["kind"] == "deleted-but-indexed"
    assert rows["acquisition-memo"]["index_allows_but_source_denies"] == ["meera", "sam"]
    assert rows["postmortem-db-outage"]["severity"] == "high"
    assert "dev" in rows["postmortem-db-outage"]["index_allows_but_source_denies"]
    # widening access in the source is only an under-permissive (low) drift
    docs = load_docs(EX / "docs.json")
    for d in docs:
        if d.id == "salary-bands":
            d.acl = A(allow_groups=["hr", "finance"], classification="confidential")
    widened = {r["doc_id"]: r for r in drift(Index.build(load_docs(EX / "docs.json"), 40, 8), docs, users)}
    assert widened["salary-bands"]["severity"] == "low"
    assert widened["salary-bands"]["source_allows_but_index_denies"] == ["meera"]


def test_audit_log_flags_each_violation():
    users = {u.id: u for u in load_users(EX / "users.json")}
    truth = source_acls(load_docs(EX / "docs.json"))
    entries = [json.loads(x) for x in (EX / "retrieval_log.jsonl").read_text().splitlines()]
    entries.append({"user": "ghost", "chunk_ids": ["leave-policy#0"]})
    rows = audit_log(entries, users, truth)
    got = {(r["user"], r["reason"]) for r in rows}
    assert got == {("dev", "group explicitly denied"), ("lee", "other tenant"),
                   ("meera", "document no longer exists in the source"), ("ghost", "unknown user")}


def test_index_round_trip_and_duplicate_ids(tmp_path):
    docs = load_docs(EX / "docs.json")
    idx = Index.build(docs, 40, 8)
    p = tmp_path / "i.json"
    idx.save(p)
    again = Index.load(p)
    u = U("asha", ["eng"])
    q = "what happened in the database outage"
    assert [h.chunk.id for h in search(again, u, q)] == [h.chunk.id for h in search(idx, u, q)]
    with pytest.raises(ValueError):
        Index.build(docs + docs[:1])
    (tmp_path / "bad.json").write_text("{}")
    with pytest.raises(ValueError):
        Index.load(tmp_path / "bad.json")


def test_cli_gates(tmp_path, capsys):
    idx = str(tmp_path / "i.json")
    args = [str(EX / "docs.json"), str(EX / "users.json")]
    assert main(["index", str(EX / "docs_at_index_time.json"), "--out", idx, "--max-words", "40", "--overlap", "8"]) == 0
    assert main(["leaktest", idx, *args, str(EX / "queries.txt"), "--json", str(tmp_path / "l.json")]) == 1
    assert main(["drift", idx, *args, "--json", str(tmp_path / "d.json")]) == 1
    assert main(["index", str(EX / "docs.json"), "--out", idx, "--max-words", "40", "--overlap", "8"]) == 0
    assert main(["leaktest", idx, *args, str(EX / "queries.txt"), "--json", str(tmp_path / "l.json")]) == 0
    assert main(["drift", idx, *args, "--json", str(tmp_path / "d.json")]) == 0
    assert main(["auditlog", str(EX / "retrieval_log.jsonl"), *args, "--json", str(tmp_path / "a.json")]) == 1
    capsys.readouterr()
    assert main(["query", idx, str(EX / "users.json"), "--user", "dev", "admin credentials vault path"]) == 0
    assert "postmortem" not in capsys.readouterr().out
    assert main(["query", idx, str(EX / "users.json"), "--user", "nobody", "x"]) == 2
