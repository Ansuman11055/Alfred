from openjarvis.memory.store import Fact

from core.memory import newest_per_subject, subject


def f(text, t):
    return Fact(text=text, source="auto", created_at=t)


def test_subject():
    assert subject("Current project code is site-12") == "current project code"
    assert subject("The user's site office is in Sundernagar.") == "site office"
    assert subject("Uses a blue mug and a red pen") is None


def test_newest_fact_per_subject_wins_and_others_stay():
    facts = [f("current project code is site-a", 1), f("Uses a standing desk", 2),
             f("current project code is site-b", 3), f("lives in Perth", 4)]
    texts = [x.text for x in newest_per_subject(facts)]
    assert texts == ["Uses a standing desk", "current project code is site-b", "lives in Perth"]
