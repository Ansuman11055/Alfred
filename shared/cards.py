"""Revision cards with FSRS spaced repetition (PRD FR-5). Each review is scheduled by the `fsrs`
package; cards live in vault/fsrs_tutor.db (`cards`, and `revlog` for every review)."""
import sqlite3
from datetime import UTC, datetime

from fsrs import Card, Rating, Scheduler

from shared.vault import vault_dir

RATINGS = {"again": Rating.Again, "hard": Rating.Hard, "good": Rating.Good, "easy": Rating.Easy}
_scheduler = Scheduler()


def db() -> sqlite3.Connection:
    con = sqlite3.connect(vault_dir() / "fsrs_tutor.db", timeout=5)
    con.execute("CREATE TABLE IF NOT EXISTS cards (id INTEGER PRIMARY KEY, topic TEXT NOT NULL, "
                "front TEXT NOT NULL, back TEXT NOT NULL, due TEXT NOT NULL, card TEXT NOT NULL)")
    con.execute("CREATE TABLE IF NOT EXISTS revlog (id INTEGER PRIMARY KEY, card_id INTEGER NOT NULL, "
                "rating TEXT NOT NULL, reviewed TEXT NOT NULL)")
    return con


def add(topic: str, front: str, back: str) -> int:
    card = Card()
    with db() as con:
        return con.execute("INSERT INTO cards (topic, front, back, due, card) VALUES (?, ?, ?, ?, ?)",
                           (topic, front, back, card.due.isoformat(), card.to_json())).lastrowid


def due(now: datetime | None = None, limit: int = 10) -> list[tuple[int, str, str, str]]:
    """(id, topic, front, back) of cards due now, oldest first."""
    now = (now or datetime.now(UTC)).isoformat()
    with db() as con:
        return con.execute("SELECT id, topic, front, back FROM cards WHERE due <= ? ORDER BY due LIMIT ?",
                           (now, limit)).fetchall()


def due_count(now: datetime | None = None) -> int:
    with db() as con:
        return con.execute("SELECT COUNT(*) FROM cards WHERE due <= ?",
                           ((now or datetime.now(UTC)).isoformat(),)).fetchone()[0]


def answer(card_id: int) -> str:
    with db() as con:
        row = con.execute("SELECT back FROM cards WHERE id = ?", (card_id,)).fetchone()
    if row is None:
        raise ValueError(f"no card {card_id}")
    return row[0]


def review(card_id: int, rating: str, now: datetime | None = None) -> datetime:
    """Log a review ("again", "hard", "good", "easy") and return when the card is next due."""
    if rating not in RATINGS:
        raise ValueError(f"rating must be one of {', '.join(RATINGS)}")
    with db() as con:
        row = con.execute("SELECT card FROM cards WHERE id = ?", (card_id,)).fetchone()
        if row is None:
            raise ValueError(f"no card {card_id}")
        card, _ = _scheduler.review_card(Card.from_json(row[0]), RATINGS[rating],
                                         review_datetime=now or datetime.now(UTC))
        con.execute("UPDATE cards SET due = ?, card = ? WHERE id = ?",
                    (card.due.isoformat(), card.to_json(), card_id))
        con.execute("INSERT INTO revlog (card_id, rating, reviewed) VALUES (?, ?, ?)",
                    (card_id, rating, (now or datetime.now(UTC)).isoformat()))
    return card.due
