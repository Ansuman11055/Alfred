from datetime import date

from core.tools.study_plan import MAX_DAYS, make_plan

TODAY = date(2026, 12, 20)


def test_each_topic_gets_a_day_then_a_second_pass_and_a_revision_day():
    plan = make_plan("SA", date(2026, 12, 27), ["Waves", "Optics", "Motion"], TODAY)
    titles = [t for _, t, _ in plan]
    assert [d.day for d, _, _ in plan] == [21, 22, 23, 24, 25, 26]  # tomorrow .. day before the exam
    assert titles == ["SA: Waves", "SA: Optics", "SA: Motion", "SA: revise Waves", "SA: revise Optics",
                      "SA: full revision and a past paper"]


def test_short_of_time_topics_share_days():
    plan = make_plan("SA", date(2026, 12, 24), ["A", "B", "C", "D", "E"], TODAY)
    assert [t for _, t, _ in plan] == ["SA: A, B, C", "SA: D, E", "SA: full revision and a past paper"]


def test_edge_cases():
    assert make_plan("SA", date(2026, 12, 21), ["A"], TODAY) == []  # exam tomorrow: nothing to plan
    one = make_plan("SA", date(2026, 12, 22), ["A", "B"], TODAY)
    assert len(one) == 1 and "full revision" in one[0][1]
    assert len(make_plan("SA", date(2027, 6, 1), ["A"], TODAY)) == MAX_DAYS
