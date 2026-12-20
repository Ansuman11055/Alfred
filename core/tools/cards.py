"""Tools for the tutor's revision cards (PRD FR-5): make a card, list what is due, log a review."""
from typing import Any

from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

from shared import cards
from shared.reminders import spoken_time


def _spec(name: str, description: str, properties: dict, required: list[str]) -> ToolSpec:
    return ToolSpec(name=name, description=description, category="tutor", timeout_seconds=10,
                    parameters={"type": "object", "properties": properties, "required": required})


@ToolRegistry.register("add_card")
class AddCardTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return _spec("add_card", "Save a revision card (one question, one short answer) for spaced repetition.",
                     {"topic": {"type": "string", "description": "e.g. 'Newton's laws'"},
                      "front": {"type": "string", "description": "The question."},
                      "back": {"type": "string", "description": "The answer, with the clause if any."}},
                     ["topic", "front", "back"])

    def execute(self, **p: Any) -> ToolResult:
        front, back = str(p.get("front") or "").strip()[:500], str(p.get("back") or "").strip()[:1000]
        if not front or not back:
            return ToolResult(tool_name="add_card", success=False, content="A card needs a question and an answer.")
        cid = cards.add(str(p.get("topic") or "general").strip()[:80], front, back)
        return ToolResult(tool_name="add_card", content=f"Card {cid} saved; first review is due now.")


@ToolRegistry.register("due_cards")
class DueCardsTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return _spec("due_cards", "List the questions of revision cards due now (no answers, so they "
                     "can't be read out by mistake). Ask one, wait for the user's answer, then "
                     "card_answer to check it, then review_card.", {}, [])

    def execute(self, **p: Any) -> ToolResult:
        rows = cards.due()
        return ToolResult(tool_name="due_cards", content="\n".join(
            f"Card {i} [{t}]: {f}" for i, t, f, _ in rows) or "No cards are due.")


@ToolRegistry.register("card_answer")
class CardAnswerTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return _spec("card_answer", "The saved answer of a card. Use only after the user has answered it.",
                     {"card_id": {"type": "integer"}}, ["card_id"])

    def execute(self, **p: Any) -> ToolResult:
        try:
            back = cards.answer(int(p.get("card_id")))
        except (TypeError, ValueError) as exc:
            return ToolResult(tool_name="card_answer", success=False, content=str(exc))
        return ToolResult(tool_name="card_answer", content=back)


@ToolRegistry.register("review_card")
class ReviewCardTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return _spec("review_card", "Log how the user did on a card: again (forgot), hard, good or easy. "
                     "FSRS schedules the next review.",
                     {"card_id": {"type": "integer"},
                      "rating": {"type": "string", "enum": list(cards.RATINGS)}}, ["card_id", "rating"])

    def execute(self, **p: Any) -> ToolResult:
        try:
            nxt = cards.review(int(p.get("card_id")), str(p.get("rating") or "").lower())
        except (TypeError, ValueError) as exc:
            return ToolResult(tool_name="review_card", success=False, content=str(exc))
        return ToolResult(tool_name="review_card", content=f"Logged. Next review at {spoken_time(nxt)}.")
