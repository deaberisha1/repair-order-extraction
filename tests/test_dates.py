from datetime import date

import pytest

from src.dates import resolve_date

RECEIVED = date(2026, 12, 17)

RESOLVED_CASES = [
    ("Monday", date(2026, 12, 21)),
    ("next Monday", date(2026, 12, 21)),
    ("this Friday", date(2026, 12, 18)),
    ("Saturday morning", date(2026, 12, 19)),
    ("on Tuesday afternoon if possible", date(2026, 12, 22)),
    ("thu", date(2026, 12, 24)),
    ("today", date(2026, 12, 17)),
    ("tomorrow", date(2026, 12, 18)),
    ("the day after tomorrow", date(2026, 12, 19)),
    ("in 3 days", date(2026, 12, 20)),
    ("in a week", date(2026, 12, 24)),
    ("2026-12-28", date(2026, 12, 28)),
    ("28/12", date(2026, 12, 28)),
    ("28.12.2026", date(2026, 12, 28)),
    ("5/1", date(2027, 1, 5)),
    ("15 January", date(2027, 1, 15)),
    ("January 15", date(2027, 1, 15)),
    ("3rd of March", date(2027, 3, 3)),
]

UNRESOLVED_CASES = [
    None,
    "",
    "sometime after the holidays",
    "whenever you have a slot",
    "end of the month",
    "next week",
    "asap",
    "as soon as possible",
    "around 5.30 pm",
    "32/13",
]


@pytest.mark.parametrize("phrase, expected", RESOLVED_CASES)
def test_resolves_to_expected_date(phrase, expected):
    assert resolve_date(phrase, RECEIVED) == expected


@pytest.mark.parametrize("phrase", UNRESOLVED_CASES)
def test_stays_unresolved(phrase):
    assert resolve_date(phrase, RECEIVED) is None


def test_bare_weekday_never_returns_the_received_day():
    thursday = date(2026, 12, 17)
    assert resolve_date("Thursday", thursday) == date(2026, 12, 24)


def test_resolved_dates_are_never_in_the_past():
    for phrase, _ in RESOLVED_CASES:
        resolved = resolve_date(phrase, RECEIVED)
        assert resolved >= RECEIVED
