"""The complete set of actions a model may propose. No runtime code discovery."""

from dataclasses import dataclass
from types import MappingProxyType


@dataclass(frozen=True)
class Tool:
    name: str
    tier: str
    description: str
    fields: dict


TEXT = {"type": "string", "minLength": 1, "maxLength": 500}
DATE = {"type": "string", "format": "date", "maxLength": 10, "minLength": 10}
REGISTERED = MappingProxyType(
    {
        t.name: t
        for t in (
            Tool("briefing", "Read", "Show today's local goals and tasks.", {}),
            Tool("add_note", "Write", "Save a new note.", {"text": TEXT}),
            Tool(
                "remember",
                "Write",
                "Save a personal fact only at the user's request.",
                {"text": TEXT},
            ),
            Tool(
                "new_goal",
                "Write",
                "Save a goal, deadline and milestones.",
                {
                    "title": TEXT,
                    "due": DATE,
                    "milestones": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 8,
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["title", "due"],
                            "properties": {"title": TEXT, "due": DATE},
                        },
                    },
                },
            ),
            Tool(
                "new_task",
                "Write",
                "Add a task with a deadline.",
                {"title": TEXT, "due": DATE},
            ),
            Tool(
                "focus",
                "Write",
                "Start a focus timer.",
                {"minutes": {"type": "integer", "minimum": 1, "maximum": 180}},
            ),
            Tool(
                "clipboard",
                "Write",
                "Copy this exact text to the clipboard.",
                {"text": TEXT},
            ),
        )
    }
)


def definitions(enabled):
    return [
        {
            "type": "function",
            "function": {
                "name": t.name,
                "description": t.description,
                "parameters": {
                    "type": "object",
                    "properties": t.fields,
                    "required": list(t.fields),
                    "additionalProperties": False,
                },
            },
        }
        for t in REGISTERED.values()
        if t.name in enabled
    ]
