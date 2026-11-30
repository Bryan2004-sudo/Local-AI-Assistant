"""Strict, recursive argument validation. Approvals apply to one immutable request."""

import json
import unicodedata
from dataclasses import dataclass
from datetime import date
from jarvis_local.plugins.registry import REGISTERED


def validate(value, schema):
    typ = schema["type"]
    if typ == "string":
        if (
            type(value) is not str
            or not value.strip()
            or len(value) > schema["maxLength"]
            or len(value) < schema.get("minLength", 0)
            or any(
                (ord(c) < 32 and c not in "\n\t") or unicodedata.category(c) == "Cf"
                for c in value
            )
        ):
            raise ValueError("Invalid text argument.")
        if (
            schema.get("format") == "date"
            and date.fromisoformat(value).isoformat() != value
        ):
            raise ValueError("Use an ISO date.")
    elif typ == "integer":
        if (
            type(value) is not int
            or not schema["minimum"] <= value <= schema["maximum"]
        ):
            raise ValueError("Value outside range.")
    elif typ == "array":
        if (
            type(value) is not list
            or not schema["minItems"] <= len(value) <= schema["maxItems"]
        ):
            raise ValueError("Invalid list.")
        for entry in value:
            validate(entry, schema["items"])
    elif typ == "object":
        if type(value) is not dict or set(value) != set(schema["properties"]):
            raise ValueError("Unexpected or missing arguments.")
        for k, v in value.items():
            validate(v, schema["properties"][k])
    else:
        raise ValueError("Unknown schema type.")


@dataclass(frozen=True)
class Proposal:
    name: str
    encoded: str


def propose(name, args, enabled):
    if type(name) is not str or name not in REGISTERED or name not in enabled:
        raise ValueError("This action is unavailable.")
    tool = REGISTERED[name]
    validate(args, {"type": "object", "properties": tool.fields})
    if name == "new_goal" and any(m["due"] > args["due"] for m in args["milestones"]):
        raise ValueError("A milestone exceeds the goal deadline.")
    return Proposal(name, json.dumps(args, ensure_ascii=False, sort_keys=True))


def dispatch(proposal, enabled, external, ask, execute):
    args = json.loads(proposal.encoded)
    valid = propose(proposal.name, args, enabled)
    if proposal != valid:
        raise ValueError("The proposal changed.")
    if (external or REGISTERED[valid.name].tier != "Read") and not ask(valid):
        return None
    return execute(valid.name, json.loads(valid.encoded))
