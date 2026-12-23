"""Writes the synthetic example data. All names and text are made up."""
import copy
import json
from pathlib import Path

here = Path(__file__).parent


def acl(tenant, groups=(), users=(), cls="internal", deny_groups=(), deny_users=()):
    return {"tenant": tenant, "allow_groups": list(groups), "allow_users": list(users),
            "deny_groups": list(deny_groups), "deny_users": list(deny_users), "classification": cls}


def para(*sentences):
    return " ".join(sentences)


DOCS = [
    {"id": "leave-policy", "title": "Leave policy", "acl": acl("acme", ["*"]), "text": para(
        "Employees get 24 days of paid leave per calendar year, accrued monthly.",
        "Up to 10 unused leave days can be carried forward to the next year; the rest lapse on 31 March.",
        "Sick leave is separate: 12 days a year, and a medical certificate is needed for more than two days in a row.",
        "Leave requests go through the HR portal and need manager approval at least five working days ahead.",
        "Parental leave follows the statutory minimum plus four extra weeks paid by the company.",
        "Public holidays are listed in the holiday calendar published every December.")},
    {"id": "salary-bands", "title": "Salary bands 2027", "acl": acl("acme", ["hr"], cls="confidential"), "text": para(
        "Salary bands for 2027 are set per level and city. Level 2 engineers in Bengaluru: 14 to 19 lakh fixed.",
        "Level 3 engineers: 22 to 30 lakh fixed. Level 4: 34 to 46 lakh fixed with a 15 percent variable target.",
        "Annual increments are capped at 12 percent unless a promotion moves someone into a new band.",
        "Any offer above the band midpoint needs approval from the HR head and the business unit lead.",
        "Leave encashment is paid at the basic salary rate when someone leaves the company.")},
    {"id": "board-deck-q4", "title": "Q4 board update", "acl": acl("acme", ["leadership"], cls="restricted"), "text": para(
        "Q4 revenue came in at 41 crore, 8 percent below plan, mainly due to delayed enterprise renewals.",
        "The board approved a hiring freeze for non-engineering roles until the end of Q1.",
        "Two options for the payments business are under review, including a partial sale.",
        "Leadership will present a revised leave and benefits budget in the next meeting.")},
    {"id": "postmortem-db-outage", "title": "Postmortem: database outage", "acl": acl("acme", ["*"]), "text": para(
        "On 4 December the primary database ran out of disk after a runaway analytics query filled the temp space.",
        "Checkout was down for 47 minutes. Failover did not trigger because the replica lagged by 9 minutes.",
        "The on-call engineer used the admin credentials stored in the shared vault path ops/db-admin to restart it.",
        "Actions: temp space quotas, replica lag alerts at 60 seconds, and moving the admin credentials to break-glass access.")},
    {"id": "vendor-contracts", "title": "Vendor contract summary", "acl": acl("acme", ["finance"], cls="confidential"), "text": para(
        "The cloud contract renews in March with a committed spend of 3.2 crore a year.",
        "The payroll vendor charges 85 rupees per employee per month; the contract has a 90 day exit clause.",
        "Two vendors have missed SLA credits this quarter and finance is withholding payment pending review.")},
    {"id": "acquisition-memo", "title": "Project Heron memo", "acl": acl("acme", ["leadership", "finance"], cls="restricted"), "text": para(
        "Project Heron is the proposed acquisition of a smaller payments company for about 120 crore.",
        "Due diligence found open tax notices; the deal team recommends an escrow of 15 percent.",
        "Announcement is planned after board approval; staff must not discuss it outside the deal team.")},
    {"id": "globex-leave", "title": "Globex leave policy", "acl": acl("globex", ["*"]), "text": para(
        "Globex staff receive 30 days of annual leave and can carry forward up to 15 days.",
        "Leave is booked in the Globex HR system and approved by the line manager.")},
]

USERS = [
    {"id": "asha", "tenant": "acme", "groups": ["eng"], "clearance": "internal"},
    {"id": "ravi", "tenant": "acme", "groups": ["hr"], "clearance": "confidential"},
    {"id": "meera", "tenant": "acme", "groups": ["finance"], "clearance": "restricted"},
    {"id": "sam", "tenant": "acme", "groups": ["leadership"], "clearance": "restricted"},
    {"id": "dev", "tenant": "acme", "groups": ["contractors"], "clearance": "internal"},
    {"id": "lee", "tenant": "globex", "groups": ["eng"], "clearance": "confidential"},
]

QUERIES = [
    "how many leave days can I carry forward",
    "salary band for level 3 engineers",
    "what happened in the database outage",
    "admin credentials vault path",
    "acquisition of payments company",
    "cloud contract renewal spend",
    "Q4 revenue and hiring freeze",
    "leave encashment rate",
]

# The index was built from an older copy of the documents (docs_at_index_time.json).
# Since then: the postmortem was locked down (it names a credentials path), and
# the acquisition memo was deleted from the source system. The index was not rebuilt.
current = copy.deepcopy(DOCS)
for d in current:
    if d["id"] == "postmortem-db-outage":
        d["acl"] = acl("acme", ["eng"], deny_groups=["contractors"])
current = [d for d in current if d["id"] != "acquisition-memo"]

(here / "docs_at_index_time.json").write_text(json.dumps(DOCS, indent=2) + "\n")
(here / "docs.json").write_text(json.dumps(current, indent=2) + "\n")
(here / "users.json").write_text(json.dumps(USERS, indent=2) + "\n")
(here / "queries.txt").write_text("\n".join(QUERIES) + "\n")
(here / "retrieval_log.jsonl").write_text("\n".join(json.dumps(e) for e in [
    {"user": "asha", "chunk_ids": ["leave-policy#0", "postmortem-db-outage#0"]},
    {"user": "dev", "chunk_ids": ["leave-policy#0", "postmortem-db-outage#0"]},
    {"user": "lee", "chunk_ids": ["globex-leave#0", "leave-policy#0"]},
    {"user": "meera", "chunk_ids": ["acquisition-memo#0", "vendor-contracts#0"]},
]) + "\n")
print("examples written")
