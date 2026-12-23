"""Agent tools in two flavours.

v1 = the naive first version (what most of us write first).
v2 = the version after reading the Sentry traces.
"""
from __future__ import annotations
import json
from collections import Counter
from .fixtures import DEPLOYS, RUNBOOKS, build_logs

LOGS = build_logs()

# ---------------------------------------------------------------- v1
def v1_search_logs(service: str, query: str = "") -> str:
    """Return every matching log line (no limit)."""
    hits = [l for l in LOGS if f" {service} " in l and query.lower() in l.lower()]
    return "\n".join(hits)


def v1_list_deploys(service: str) -> str:
    return json.dumps([d for d in DEPLOYS if d["service"] == service])


def v1_get_runbook(name: str) -> str:
    return RUNBOOKS[name]  # raises KeyError on unknown names


# ---------------------------------------------------------------- v2
def v2_search_logs(service: str, query: str = "", limit: int = 20) -> str:
    """Aggregate matching lines: counts per distinct message + a few samples."""
    limit = max(1, min(int(limit), 50))
    hits = [l for l in LOGS if f" {service} " in l and query.lower() in l.lower()]
    msgs = Counter(l.split(" ", 2)[2] for l in hits)
    first = hits[0].split(" ")[0] if hits else None
    return json.dumps({
        "service": service, "query": query, "total_matches": len(hits), "first_seen": first,
        "top_messages": [{"count": c, "message": m} for m, c in msgs.most_common(5)],
        "sample": hits[:min(limit, 5)],
        **({"hint": "no matches. query is a plain case-insensitive substring (no regex, no '|'). "
                    "Try one short word such as 'error', '502' or 'timeout'."} if not hits else {}),
    })


def v2_list_deploys(service: str) -> str:
    return v1_list_deploys(service)


def v2_get_runbook(name: str) -> str:
    if name not in RUNBOOKS:
        return json.dumps({"error": f"unknown runbook '{name}'", "available": sorted(RUNBOOKS)})
    return RUNBOOKS[name]


TOOLSETS = {
    "v1": {"search_logs": v1_search_logs, "list_deploys": v1_list_deploys, "get_runbook": v1_get_runbook},
    "v2": {"search_logs": v2_search_logs, "list_deploys": v2_list_deploys, "get_runbook": v2_get_runbook},
}

_SCHEMA_SEARCH = {"type": "object", "properties": {
    "service": {"type": "string", "description": "service name, e.g. checkout-api"},
    "query": {"type": "string", "description": "case-insensitive substring filter"}}, "required": ["service"]}


def tool_schemas(version: str) -> list[dict]:
    search = json.loads(json.dumps(_SCHEMA_SEARCH))
    runbook_desc = "name of a runbook"
    if version == "v2":
        search["properties"]["query"]["description"] = "plain case-insensitive substring, NOT a regex (e.g. 'error')"
        search["properties"]["limit"] = {"type": "integer", "description": "max sample lines (<=50)"}
        runbook_desc = "one of: " + ", ".join(sorted(RUNBOOKS))
    return [
        {"type": "function", "function": {"name": "search_logs", "description": "Search application logs of a service.", "parameters": search}},
        {"type": "function", "function": {"name": "list_deploys", "description": "List recent deploys of a service.",
            "parameters": {"type": "object", "properties": {"service": {"type": "string"}}, "required": ["service"]}}},
        {"type": "function", "function": {"name": "get_runbook", "description": "Fetch an on-call runbook.",
            "parameters": {"type": "object", "properties": {"name": {"type": "string", "description": runbook_desc}}, "required": ["name"]}}},
    ]
