from datetime import UTC, datetime, timedelta

import pytest

from shared import cards


@pytest.fixture(autouse=True)
def vault(tmp_path, monkeypatch):
    monkeypatch.setattr(cards, "vault_dir", lambda: tmp_path)


def test_card_is_due_then_scheduled_later():
    now = datetime.now(UTC)  # a new card is due at its creation time
    cid = cards.add("IS 456 shear", "Max shear stress for M25?", "3.1 N/mm2 (Table 20)")
    assert [r[0] for r in cards.due(now + timedelta(seconds=1))] == [cid]
    nxt = cards.review(cid, "good", now + timedelta(seconds=1))
    assert nxt > now + timedelta(minutes=1) and cards.due_count(now + timedelta(seconds=2)) == 0
    cards.review(cid, "again", nxt)
    cards.review(cid, "easy", nxt + timedelta(days=1))
    with cards.db() as con:
        assert con.execute("SELECT COUNT(*) FROM revlog").fetchone()[0] == 3


def test_bad_rating_and_missing_card():
    with pytest.raises(ValueError):
        cards.review(cards.add("t", "q", "a"), "great")
    with pytest.raises(ValueError):
        cards.review(999, "good")
