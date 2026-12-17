"""Small things both `stages/` and `agents/` use. No LLM calls, no imports from either."""

from typing import NamedTuple

VALUE_MAX = 40


def clean(text: str, limit: int) -> str:
    """Cut to `limit`, drop control characters, and swap angle brackets for look-alikes."""
    text = "".join(ch if ch.isprintable() else " " for ch in text)
    text = text.replace("<", "‹").replace(">", "›")
    return text if len(text) <= limit else text[: limit - 1] + "…"


class Unfixed(NamedTuple):
    """A fix that did not reach the cleaned table: undone by its cell check, or not approved."""

    issue_id: str
    column: str  # "" for the whole table
    status: str  # "undone" or "not approved"
    what: str  # code's words, e.g. "trim_whitespace" or the cleaning log's description
    why: str  # what the cell check found, for an undone fix
