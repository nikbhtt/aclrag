# aclrag

[![CI](https://github.com/nikbhtt/aclrag/actions/workflows/ci.yml/badge.svg)](https://github.com/nikbhtt/aclrag/actions/workflows/ci.yml)

**Permission-aware retrieval for RAG,** plus the tests that prove it doesn't leak.

An internal chatbot over company documents is only safe if retrieval respects the same permissions as the source system. Otherwise a contractor can ask about "salary bands" and get HR's spreadsheet back as context. aclrag shows the three ways this goes wrong and checks for each one:

1. **No filter.** Every chunk is searchable by everyone.
2. **Post-filtering.** Rank everything, take the top k, then drop what the user can't read. This doesn't leak, but users silently get fewer answers whenever restricted chunks rank high.
3. **Stale ACLs.** The filter is correct, but the index copied permissions when it was built. A document locked down or deleted since then is still served.

## What it does

- **One access decision function** (`aclrag.acl.check`), deny by default. It checks in this order:
  1. tenant;
  2. explicit user or group deny;
  3. classification against the user's clearance (public < internal < confidential < restricted);
  4. allowed users, then allowed groups (`*` means the whole tenant).
- **Chunking with ACL inheritance:** each chunk carries a snapshot of its document's ACL.
- **BM25 search with three modes:** `prefilter` (the correct design), `postfilter` and `none`. You can measure all three on your own data.
- **`leaktest`:** runs every user against every query in every mode and checks each hit against the **source** ACLs, not the index's copy. It reports leaks, and for post-filtering the number of queries that lost results. The exit code fails if the `prefilter` mode leaks.
- **`drift`:** compares the index's ACL snapshots with the source documents. For each user it shows who the index lets in but the source denies (high) and who it wrongly hides (low). It also lists deleted-but-indexed and not-indexed documents.
- **`auditlog`:** replays a retrieval log (`{"user": ..., "chunk_ids": [...]}` per line) against the current ACLs, to find what was already exposed.

There are no runtime dependencies. The index is a plain JSON file.

## Quick start

```bash
pip install -e .
cd examples && python make_examples.py      # synthetic company docs, users, queries

# the index was built before two permission changes
aclrag index docs_at_index_time.json --out index.json --max-words 40 --overlap 8
aclrag drift index.json docs.json users.json            # exit 1: 2 documents drifted
aclrag leaktest index.json docs.json users.json queries.txt --json stale.json   # exit 1

# rebuild from the source of truth
aclrag index docs.json --out index.json --max-words 40 --overlap 8
aclrag leaktest index.json docs.json users.json queries.txt   # exit 0
aclrag query index.json users.json --user dev "admin credentials vault path"   # nothing
aclrag auditlog retrieval_log.jsonl docs.json users.json      # what was served earlier
```

## Example results

The example data is synthetic: 7 documents across two tenants, 6 users and 8 queries, so 48 user and query pairs.

Since the index was built, two things changed in the source:
- the database postmortem was restricted to engineering, with contractors denied, because it names a credentials path;
- the acquisition memo was deleted.

| Index | Mode | Leaks | Results returned | Queries that lost results |
|---|---|---:|---:|---:|
| stale | prefilter | 14 | 69 | |
| stale | postfilter | 14 | 67 | 2 |
| stale | none | 103 | 156 | |
| rebuilt | prefilter | **0** | 55 | |
| rebuilt | postfilter | 0 | 53 | 2 |
| rebuilt | none | 97 | 150 | |

So filtering in the retriever is necessary but not enough. With stale ACLs, the correct pre-filter still leaked 14 chunks. [drift.json](examples/drift.json) names who could still read each changed document, and [auditlog.json](examples/auditlog.json) finds the three past log entries that served something the user can't read now.

These numbers come from the bundled synthetic data and only show how the checks behave.

## Plugging into a real stack

- Use `check(user, acl)` as the filter for your vector store query: a metadata filter, or a pre-computed list of allowed document ids per user. Then re-check the final context with it before it reaches the LLM.
- Run `drift` on a schedule against your source system's ACL export, and re-index when it fails.
- Run `leaktest` in CI with a fixed set of test users, canary queries and canary documents.

## Input formats

- **Documents:** `[{"id", "title", "text", "acl": {"tenant", "allow_groups", "allow_users", "deny_groups", "deny_users", "classification"}}]`
- **Users:** `[{"id", "tenant", "groups", "clearance"}]`
- **Queries:** one per line.

## Tests

```bash
pip install -e ".[dev]" && pytest -q
```

The tests cover:
- rule order and validation;
- chunk overlap and ACL inheritance;
- pre-filter, post-filter and no-filter behaviour, and tenant isolation;
- leak tests on fresh and stale indexes;
- drift classification, including widened access;
- log audits and the index round trip;
- the CLI exit codes.

MIT licensed.
