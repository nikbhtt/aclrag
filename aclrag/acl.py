"""One access decision function, used by the retriever and by the audits."""
from __future__ import annotations

from .model import ACL, LEVELS, User


def check(user: User, acl: ACL) -> tuple[bool, str]:
    """Deny by default. Order: tenant, explicit deny, clearance, then allow rules."""
    if user.tenant != acl.tenant:
        return False, "other tenant"
    if user.id in acl.deny_users:
        return False, "user explicitly denied"
    if set(user.groups) & set(acl.deny_groups):
        return False, "group explicitly denied"
    if LEVELS[user.clearance] < LEVELS[acl.classification]:
        return False, f"needs {acl.classification} clearance"
    if user.id in acl.allow_users:
        return True, "user allowed"
    if "*" in acl.allow_groups:
        return True, "whole tenant allowed"
    if set(user.groups) & set(acl.allow_groups):
        return True, "group allowed"
    return False, "not on any allow list"


def can_read(user: User, acl: ACL) -> bool:
    return check(user, acl)[0]
