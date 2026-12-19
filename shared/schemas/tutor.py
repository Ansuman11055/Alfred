from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from shared.schemas import now_utc


class TutorCard(BaseModel):
    card_id: int
    front: str
    back: str
    topic: str
    due: datetime
    source_citation: str | None = None  # e.g. "IS 456:2000 cl. 26.5.1.1"


class ReviewLog(BaseModel):
    card_id: int
    rating: Literal["again", "hard", "good", "easy"]
    reviewed_at: datetime = Field(default_factory=now_utc)
    next_due: datetime


class WhiteboardPayload(BaseModel):
    title: str
    katex: list[str] = Field(default_factory=list)  # LaTeX strings
    mermaid: str | None = None  # one Mermaid diagram source
    note: str | None = None
