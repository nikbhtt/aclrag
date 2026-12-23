from __future__ import annotations

from dataclasses import asdict, dataclass, field

LEVELS = {"public": 0, "internal": 1, "confidential": 2, "restricted": 3}


@dataclass(frozen=True)
class ACL:
    tenant: str
    allow_users: tuple[str, ...] = ()
    allow_groups: tuple[str, ...] = ()  # "*" = everyone in the tenant
    deny_users: tuple[str, ...] = ()
    deny_groups: tuple[str, ...] = ()
    classification: str = "internal"

    @classmethod
    def from_dict(cls, d: dict) -> "ACL":
        cls_ = d.get("classification", "internal")
        if cls_ not in LEVELS:
            raise ValueError(f"unknown classification {cls_!r}; use one of {sorted(LEVELS)}")
        if not d.get("tenant"):
            raise ValueError("every ACL needs a tenant")
        return cls(
            tenant=d["tenant"],
            allow_users=tuple(sorted(d.get("allow_users", []))),
            allow_groups=tuple(sorted(d.get("allow_groups", []))),
            deny_users=tuple(sorted(d.get("deny_users", []))),
            deny_groups=tuple(sorted(d.get("deny_groups", []))),
            classification=cls_,
        )

    def to_dict(self) -> dict:
        return {k: list(v) if isinstance(v, tuple) else v for k, v in asdict(self).items()}


@dataclass(frozen=True)
class User:
    id: str
    tenant: str
    groups: tuple[str, ...] = ()
    clearance: str = "internal"

    @classmethod
    def from_dict(cls, d: dict) -> "User":
        if d.get("clearance", "internal") not in LEVELS:
            raise ValueError(f"user {d.get('id')}: unknown clearance {d.get('clearance')!r}")
        return cls(d["id"], d["tenant"], tuple(d.get("groups", [])), d.get("clearance", "internal"))


@dataclass
class Document:
    id: str
    title: str
    text: str
    acl: ACL

    @classmethod
    def from_dict(cls, d: dict) -> "Document":
        return cls(d["id"], d.get("title", d["id"]), d["text"], ACL.from_dict(d["acl"]))


@dataclass
class Chunk:
    id: str
    doc_id: str
    text: str
    acl: ACL  # snapshot copied from the document when the index was built
    tokens: list[str] = field(default_factory=list)
