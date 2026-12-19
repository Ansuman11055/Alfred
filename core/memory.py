"""Fact store where the newest fact about a subject wins.

The small local model can't reliably pick between "project code is A" and a later
"project code is B" in its prompt, so older facts about the same subject are hidden on read.
They stay on disk (nothing is deleted). Selected by `[memory] backend = "alfred"`.
"""
import re

from openjarvis.core.registry import FactStoreRegistry
from openjarvis.memory.store import Fact, LocalFactStore

_PREFIX = re.compile(r"^(the user's |user's |the user |user |my )")
_VERB = re.compile(r" (is|are|was|were) ")


def subject(text: str) -> str | None:
    """'Current project code is site-12' -> 'current project code'; None if no 'X is Y' shape."""
    t = _PREFIX.sub("", text.lower().strip().rstrip("."))
    parts = _VERB.split(t, maxsplit=1)
    return parts[0].strip() if len(parts) == 3 and parts[0].strip() else None


def newest_per_subject(facts: list[Fact]) -> list[Fact]:
    seen: set[str] = set()
    keep = []
    for f in reversed(facts):  # newest first
        key = subject(f.text)
        if key is None or key not in seen:
            keep.append(f)
            if key:
                seen.add(key)
    return keep[::-1]  # back to oldest-first, as the store returns them


@FactStoreRegistry.register("alfred")
class AlfredFactStore(LocalFactStore):
    def list(self) -> list[Fact]:
        return newest_per_subject(super().list())
